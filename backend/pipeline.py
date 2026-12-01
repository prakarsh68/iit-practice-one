"""End-to-end N-CMAPSS pipeline driven by the MDL. Works for every DS file.

  1. Load HDF5 + MDL, check that every MDL signal exists in the file.
  2. Dataset analysis   -> fleet table, signal statistics, correlations and the
                           dataset's failure modes, derived from which health
                           parameters (theta) actually degrade in each unit.
  3. Healthy baseline   -> per-sensor model  sensor = f(alt, Mach, TRA, T2)
                           trained on early-life flights of development units.
  4. Residuals          -> (measured - expected) / healthy_std, aggregated per
                           flight cycle and smoothed causally.
  5. RUL models         -> (a) GBM  : gradient boosting on residual signatures
                           (b) CNN  : 1D CNN on raw 0.1 Hz sensor windows
                           (c) ENS  : mean of GBM and CNN
                           each with a conformal 80 % interval.
  6. Export JSON for the React dashboard / three.js twin to
     <out>/ds/<DSxx>/ and update <out>/datasets.json.

Usage:  python backend/pipeline.py --h5 /path/N-CMAPSS_DS02-006.h5 [--no-cnn]
"""
from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

from ncmapss.loader import load_h5
from ncmapss.mdl import MDL

HEALTHY_CYCLES = 10          # early-life flights used to learn the healthy baseline
EWM_SPAN = 5                 # cycles, smoothing of residual signatures
CONF_OFFSET = 5              # cycles, keeps the interval non-zero near end of life
RES_STRIDE = 5               # seconds between samples used for residual cycle means
FLIGHT_STRIDE = 10           # seconds between exported points of a single flight
DEGRADE_EPS = 1e-4           # |theta_end - theta_start| above which a parameter "degrades"
DEFAULT_OUT = Path(__file__).resolve().parents[1] / "frontend" / "public" / "data"


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def r(x, n=5):
    """Round floats for compact JSON."""
    if isinstance(x, (list, tuple, np.ndarray)):
        return [r(v, n) for v in x]
    if x is None or (isinstance(x, float) and not np.isfinite(x)):
        return None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(f"{float(x):.{n}g}")
    return x


def dump(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as fh:
        json.dump(obj, fh, separators=(",", ":"))


def rmse(y, yhat, w=None):
    return float(np.sqrt(np.average((np.asarray(y) - np.asarray(yhat)) ** 2, weights=w)))


def nasa_score(y, yhat, w=None):
    d = np.asarray(y) - np.asarray(yhat)  # >0: under-estimate (early), <0: over-estimate (late)
    a = np.where(d > 0, 1 / 13, 1 / 10)
    s = np.exp(a * np.abs(d))
    return float(np.sum(s if w is None else s * w)), float(np.average(s, weights=w))


def dataset_id(h5: Path) -> str:
    m = re.search(r"(DS\d+[a-z]?)", h5.name)
    return m.group(1) if m else h5.stem


# ---------------------------------------------------------------------------
def derive_failure_modes(cyc: pd.DataFrame, TH: list[str], mdl: MDL):
    """Which health parameters degrade in each unit -> grouped failure modes."""
    per_unit = {}
    for u, g in cyc.groupby("unit"):
        g = g.sort_values("cycle")
        params = [p for p in TH if abs(g[p].iloc[-1] - g[p].iloc[0]) > DEGRADE_EPS]
        per_unit[int(u)] = params
    modes, unit_mode = [], {}
    for u, params in per_unit.items():
        key = tuple(params)
        mode = next((m for m in modes if tuple(m["health_parameters"]) == key), None)
        if mode is None:
            comps = []
            for p in params:
                c = mdl.component_of_parameter(p)
                if c not in comps:
                    comps.append(c)
            parts = []
            for c in comps:
                ps = [p.split("_")[1] for p in params if mdl.component_of_parameter(p) == c]
                parts.append(f"{c.upper()} {' & '.join(ps)}")
            symptoms = []
            for c in comps:
                cat = mdl.catalog(c)
                if cat:
                    symptoms += [s for s in cat["expected_symptoms"] if s not in symptoms]
            if len(comps) >= len(mdl.raw.get("failure_mode_catalog", [])) >= 1:
                label = "All components (fan, LPC, HPC, HPT, LPT) degradation"
            else:
                label = " + ".join(parts) + " degradation" if parts else "No degradation"
            mode = {"id": f"FM{len(modes) + 1}", "name": label,
                    "affected_components": comps, "health_parameters": list(params), "units": [],
                    "expected_symptoms": symptoms}
            modes.append(mode)
        mode["units"].append(u)
        unit_mode[u] = mode["id"]
    return modes, unit_mode


def conformal_q(y, p):
    return float(np.quantile(np.abs(np.asarray(y) - np.asarray(p)) / (np.asarray(p) + CONF_OFFSET), 0.8))


def model_metrics(test_c: pd.DataFrame, col: str) -> dict:
    y, yh, w = test_c.RUL.values, test_c[col].values, test_c.duration_s.values
    s_sum_c, s_mean_c = nasa_score(y, yh)
    _, s_mean_s = nasa_score(y, yh, w)
    lo, hi = test_c[f"{col}_lo"].values, test_c[f"{col}_hi"].values
    return {
        "rmse_cycle": r(rmse(y, yh), 4),
        "rmse_sample": r(rmse(y, yh, w), 4),
        "mae_cycle": r(float(np.mean(np.abs(y - yh))), 4),
        "nasa_score_cycle_sum": r(s_sum_c, 5),
        "nasa_score_cycle_mean": r(s_mean_c, 4),
        "nasa_score_sample_mean": r(s_mean_s, 4),
        "interval_coverage_80": r(float(np.mean((y >= lo) & (y <= hi))), 3),
        "per_unit": [{"unit": int(u), "rmse": r(rmse(g.RUL, g[col]), 4)} for u, g in test_c.groupby("unit")],
    }


# ---------------------------------------------------------------------------
def main(h5: Path, out: Path, use_cnn: bool = True) -> None:
    t_start = time.time()
    ds_id = dataset_id(h5)
    out_ds = out / "ds" / ds_id
    mdl = MDL.load()
    log(f"[{ds_id}] MDL loaded: {mdl.machine['name']}")
    df, names = load_h5(h5)
    log(f"[{ds_id}] HDF5 loaded: {df.shape[0]:,} rows")
    W, XS, XV, TH = names["W"], names["X_s"], names["X_v"], names["T"]

    # -- 1. MDL <-> data consistency -------------------------------------
    mdl_syms = {s["symbol"] for s in mdl.signals}
    file_syms = set(W + XS + XV + TH + names["A"] + ["RUL"])
    coverage = {"in_mdl_not_in_file": sorted(mdl_syms - file_syms), "in_file_not_in_mdl": sorted(file_syms - mdl_syms)}
    log(f"MDL coverage: {coverage}")

    # -- 2. Per-cycle table + dataset analysis ---------------------------
    key = ["unit", "cycle"]
    agg = df.groupby(key, sort=True)
    cyc = agg[W + XS + XV].mean()
    cyc = cyc.join(agg[TH + ["hs", "Fc", "RUL", "split"]].first())
    cyc["duration_s"] = agg.size()
    cyc["alt_max"] = agg["alt"].max()
    cyc = cyc.reset_index()
    failure_modes, unit_mode = derive_failure_modes(cyc, TH, mdl)
    log(f"failure modes: {[(m['id'], m['name'], m['units']) for m in failure_modes]}")

    units = []
    for u, g in cyc.groupby("unit"):
        abn = g.loc[g.hs == 0, "cycle"]
        units.append({
            "unit": int(u), "split": g.split.iloc[0], "samples": int(g.duration_s.sum()),
            "flight_hours": r(g.duration_s.sum() / 3600, 4), "cycles": int(g.cycle.max()),
            "t_s": int(abn.min()) if len(abn) else None, "flight_class": int(g.Fc.mode().iloc[0]),
            "failure_mode": unit_mode[int(u)], "mean_flight_min": r(g.duration_s.mean() / 60, 4),
        })

    stat_cols = W + XS + XV + TH
    desc = df[stat_cols].describe(percentiles=[0.01, 0.5, 0.99]).T
    signal_stats = {c: {k: r(desc.loc[c, k]) for k in ["mean", "std", "min", "1%", "50%", "99%", "max"]}
                    for c in stat_cols}
    samp = df.sample(n=min(300_000, len(df)), random_state=0)
    corr_cols = W + XS
    corr = samp[corr_cols].corr().values

    # -- 3. Healthy baseline ---------------------------------------------
    healthy = df[(df.split == "dev") & (df.cycle <= HEALTHY_CYCLES)].iloc[::5]
    baseline, base_metrics = {}, {}
    for s in XS:
        m = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.1, max_leaf_nodes=63, random_state=0)
        m.fit(healthy[W].values, healthy[s].values)
        res = healthy[s].values - m.predict(healthy[W].values)
        baseline[s] = (m, float(res.std()))
        base_metrics[s] = {"r2": r(m.score(healthy[W].values, healthy[s].values)), "res_std": r(res.std())}
    log(f"baseline models trained on {len(healthy):,} rows")

    # -- 4. Residuals (on a 1/RES_STRIDE subsample; cycle means are unchanged) --
    sub = df.iloc[::RES_STRIDE][key + W + XS].copy()
    res_cols = [f"r_{s}" for s in XS]
    for s in XS:
        m, sd = baseline[s]
        sub[f"r_{s}"] = (sub[s].values - m.predict(sub[W].values)) / sd
    cyc = cyc.merge(sub.groupby(key)[res_cols].mean().reset_index(), on=key)
    ewm_cols = [f"e_{s}" for s in XS]
    cyc[ewm_cols] = cyc.groupby("unit")[res_cols].transform(lambda x: x.ewm(span=EWM_SPAN).mean()).values
    cyc["hours_cum"] = cyc.groupby("unit")["duration_s"].cumsum() / 3600
    log("residuals computed")

    dev_c = cyc[cyc.split == "dev"]
    deg_params = sorted({p for m in failure_modes for p in m["health_parameters"]}, key=TH.index)
    sensitivity = {s: {p: r(np.corrcoef(dev_c[f"e_{s}"], dev_c[p])[0, 1], 3) for p in deg_params
                       if dev_c[p].std() > 0} for s in XS}

    # -- 5a. GBM -----------------------------------------------------------
    feats = ewm_cols + res_cols + ["cycle", "hours_cum", "Fc"] + W

    def make():
        return HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=15,
                                             min_samples_leaf=10, l2_regularization=1.0, random_state=0)

    dev_units = sorted(dev_c.unit.unique())
    cv, oof = [], []
    for u in dev_units:
        tr, va = dev_c[dev_c.unit != u], dev_c[dev_c.unit == u]
        p = np.clip(make().fit(tr[feats], tr.RUL).predict(va[feats]), 0, None)
        cv.append({"unit": int(u), "rmse": r(rmse(va.RUL, p), 4)})
        oof.append(pd.DataFrame({"unit": u, "cycle": va.cycle.values, "RUL": va.RUL.values, "RUL_gbm": p}))
    oof = pd.concat(oof)
    q = {"gbm": conformal_q(oof.RUL, oof.RUL_gbm)}
    gbm = make().fit(dev_c[feats], dev_c.RUL)
    cyc["RUL_gbm"] = np.clip(gbm.predict(cyc[feats]), 0, None)
    log(f"GBM LOUO RMSE {np.mean([c['rmse'] for c in cv]):.2f}")

    # -- 5b. CNN on raw windows ---------------------------------------------
    models = ["gbm"]
    cnn_info = None
    if use_cnn:
        from ncmapss.cnn import run_cnn
        res = run_cnn(df, W, XS, log=log)
        cyc = cyc.merge(res["per_cycle"], on=key, how="left")
        hc = res["holdout_cycles"]
        q["cnn"] = conformal_q(hc.RUL, hc.RUL_cnn)
        hc = hc.merge(oof[["unit", "cycle", "RUL_gbm"]], on=key)
        hc["RUL_ens"] = (hc.RUL_cnn + hc.RUL_gbm) / 2
        q["ens"] = conformal_q(hc.RUL, hc.RUL_ens)
        cyc["RUL_ens"] = (cyc.RUL_cnn + cyc.RUL_gbm) / 2
        models += ["cnn", "ens"]
        cnn_info = {k: v for k, v in res.items() if k not in ("per_cycle", "holdout_cycles")}
        cnn_info["test_window_rmse"] = r(cnn_info["test_window_rmse"], 4)
        cnn_info["history"] = [{k: r(v, 4) for k, v in h.items()} for h in cnn_info["history"]]

    for mname in models:
        col = f"RUL_{mname}"
        half = q[mname] * (cyc[col] + CONF_OFFSET)
        cyc[f"{col}_lo"] = np.clip(cyc[col] - half, 0, None)
        cyc[f"{col}_hi"] = cyc[col] + half

    default = "ens" if use_cnn else "gbm"
    cyc["RUL_pred"], cyc["RUL_lo"], cyc["RUL_hi"] = cyc[f"RUL_{default}"], cyc[f"RUL_{default}_lo"], cyc[f"RUL_{default}_hi"]
    cyc["HI_pred"] = (cyc.RUL_pred / (cyc.cycle + cyc.RUL_pred)).clip(0, 1)
    cyc["HI_true"] = cyc.RUL / (cyc.cycle + cyc.RUL)

    test_c = cyc[cyc.split == "test"]
    model_desc = {
        "gbm": "Gradient boosting on causal healthy-baseline residual signatures",
        "cnn": "1D CNN on raw 0.1 Hz windows of flight conditions + physical sensors (3-seed average)",
        "ens": "Ensemble: mean of GBM and CNN",
    }
    rul_models = {}
    for mname in models:
        rul_models[mname] = {"name": mname.upper(), "description": model_desc[mname],
                             "interval": {"method": "conformal (hold-out relative error)", "level": 0.8,
                                          "q": r(q[mname], 4), "offset": CONF_OFFSET},
                             "test": model_metrics(test_c, f"RUL_{mname}")}
        log(f"TEST {mname}: rmse_cycle={rul_models[mname]['test']['rmse_cycle']} "
            f"rmse_sample={rul_models[mname]['test']['rmse_sample']}")
    rul_models["gbm"]["cv_dev_louo"] = cv
    rul_models["gbm"]["cv_dev_rmse_mean"] = r(float(np.mean([c["rmse"] for c in cv])), 4)
    if cnn_info:
        rul_models["cnn"]["training"] = cnn_info

    pi = permutation_importance(gbm, test_c[feats], test_c.RUL, n_repeats=5, random_state=0,
                                scoring="neg_root_mean_squared_error")
    importance = sorted([{"feature": f, "importance": r(v, 4)} for f, v in zip(feats, pi.importances_mean)],
                        key=lambda d: -(d["importance"] or 0))

    # -- 6. Export -----------------------------------------------------------
    dump(mdl.raw, out / "mdl.json")
    summary = {
        "dataset": ds_id, "generated": time.strftime("%Y-%m-%d %H:%M"), "source_file": h5.name,
        "rows": int(len(df)), "rows_dev": int((df.split == "dev").sum()), "rows_test": int((df.split == "test").sum()),
        "groups": names, "mdl_coverage": coverage, "units": units, "failure_modes": failure_modes,
        "signal_stats": signal_stats,
        "correlation": {"cols": corr_cols, "matrix": [r(row, 3) for row in corr]},
        "baseline": {"healthy_cycles": HEALTHY_CYCLES, "per_sensor": base_metrics},
        "sensitivity": sensitivity, "default_model": default, "rul_models": rul_models,
        "feature_importance": importance[:20],
    }
    dump(summary, out_ds / "summary.json")

    pred_cols = [c for mname in models for c in (f"RUL_{mname}", f"RUL_{mname}_lo", f"RUL_{mname}_hi")]
    per_cycle_cols = (["cycle", "duration_s", "alt_max", "Fc", "hs", "RUL", "RUL_pred", "RUL_lo", "RUL_hi",
                       "HI_true", "HI_pred"] + pred_cols + W + XS + XV + TH + res_cols + ewm_cols)
    for u, g in cyc.groupby("unit"):
        dump({"unit": int(u), "split": g.split.iloc[0], "cols": per_cycle_cols,
              "data": {c: r(g[c].values.tolist(), 6) for c in per_cycle_cols}}, out_ds / "units" / f"{int(u)}.json")

    sig_cols = W + XS + XV
    for u in sorted(df.unit.unique()):
        gu = df[df.unit == u]
        for tag, c in (("first", gu.cycle.min()), ("last", gu.cycle.max())):
            f = gu[gu.cycle == c].iloc[::FLIGHT_STRIDE]
            dump({"unit": int(u), "cycle": int(c), "stride_s": FLIGHT_STRIDE,
                  "data": {s: r(f[s].values.tolist(), 6) for s in sig_cols}}, out_ds / "flights" / f"{int(u)}_{tag}.json")

    # dataset index
    idx_path = out / "datasets.json"
    index = json.loads(idx_path.read_text()) if idx_path.exists() else {"datasets": []}
    entry = {
        "id": ds_id, "file": h5.name, "rows": int(len(df)), "units": len(units),
        "dev_units": [u["unit"] for u in units if u["split"] == "dev"],
        "test_units": [u["unit"] for u in units if u["split"] == "test"],
        "failure_modes": [m["name"] for m in failure_modes], "default_model": default,
        "rmse_cycle": {m: rul_models[m]["test"]["rmse_cycle"] for m in models},
        "rmse_sample": {m: rul_models[m]["test"]["rmse_sample"] for m in models},
    }
    index["datasets"] = sorted([d for d in index["datasets"] if d["id"] != ds_id] + [entry],
                               key=lambda d: (int(re.sub(r"\D", "", d["id"]) or 0), d["id"]))
    dump(index, idx_path)
    log(f"[{ds_id}] exported to {out_ds} in {time.time() - t_start:.0f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--h5", required=True, type=Path)
    ap.add_argument("--out", default=DEFAULT_OUT, type=Path)
    ap.add_argument("--no-cnn", action="store_true")
    a = ap.parse_args()
    main(a.h5, a.out, use_cnn=not a.no_cnn)
