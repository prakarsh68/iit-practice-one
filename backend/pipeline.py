"""End-to-end N-CMAPSS pipeline driven by the MDL.

  1. Load HDF5 + MDL, check that every MDL signal exists in the file.
  2. Dataset analysis   -> fleet table, signal statistics, correlations.
  3. Healthy baseline   -> per-sensor model  sensor = f(alt, Mach, TRA, T2)
                           trained on early-life flights of development units.
  4. Residuals          -> (measured - expected) / healthy_std, aggregated per
                           flight cycle. Removes the effect of flight conditions
                           and exposes degradation.
  5. RUL model          -> gradient boosting + conformal 80 % interval on
                           causal per-cycle features; leave-one-unit-out CV on
                           development units, final score on test units.
  6. Export JSON for the React dashboard / three.js twin.

Usage:  python backend/pipeline.py --h5 /path/N-CMAPSS_DS02-006.h5 --out frontend/public/data
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance

from ncmapss.loader import load_h5
from ncmapss.mdl import MDL

RNG = np.random.default_rng(0)
HEALTHY_CYCLES = 10          # early-life flights used to learn the healthy baseline
EWM_SPAN = 5                 # cycles, smoothing of residual signatures
CONF_OFFSET = 5            # cycles, keeps the interval non-zero near end of life
FLIGHT_STRIDE = 10           # seconds between exported points of a single flight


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


# ---------------------------------------------------------------------------
# Metrics (paper eq. 2 and 3)
# ---------------------------------------------------------------------------
def rmse(y, yhat, w=None):
    return float(np.sqrt(np.average((y - yhat) ** 2, weights=w)))


def nasa_score(y, yhat, w=None):
    d = y - yhat                      # >0: under-estimate (early), <0: over-estimate (late)
    a = np.where(d > 0, 1 / 13, 1 / 10)
    s = np.exp(a * np.abs(d))
    return float(np.sum(s if w is None else s * w)), float(np.average(s, weights=w))


# ---------------------------------------------------------------------------
def main(h5: Path, out: Path) -> None:
    mdl = MDL.load()
    log(f"MDL loaded: {mdl.machine['name']}")
    df, names = load_h5(h5)
    log(f"HDF5 loaded: {df.shape[0]:,} rows")

    W, XS, XV, TH = names["W"], names["X_s"], names["X_v"], names["T"]

    # -- 1. MDL <-> data consistency -------------------------------------
    mdl_syms = {s["symbol"]: s for s in mdl.signals}
    file_syms = set(W + XS + XV + TH + names["A"] + ["RUL"])
    coverage = {
        "in_mdl_not_in_file": sorted(set(mdl_syms) - file_syms),
        "in_file_not_in_mdl": sorted(file_syms - set(mdl_syms)),
    }
    log(f"MDL coverage: {coverage}")

    # -- 2. Dataset analysis ---------------------------------------------
    fm_of_unit = {}
    for fm in mdl.raw["failure_modes"]:
        if isinstance(fm, dict) and "id" in fm:
            for u in fm["units"]:
                fm_of_unit[u] = fm["id"]

    units = []
    for u, g in df.groupby("unit"):
        abn = g.loc[g.hs == 0, "cycle"]
        units.append({
            "unit": int(u),
            "split": g.split.iloc[0],
            "samples": int(len(g)),
            "flight_hours": r(len(g) / 3600, 4),
            "cycles": int(g.cycle.max()),
            "t_s": int(abn.min()) if len(abn) else None,
            "flight_class": int(g.Fc.mode().iloc[0]),
            "failure_mode": fm_of_unit.get(int(u)),
            "mean_flight_min": r(len(g) / g.cycle.nunique() / 60, 4),
        })
    log("fleet table done")

    stat_cols = W + XS + XV + TH
    desc = df[stat_cols].describe(percentiles=[0.01, 0.5, 0.99]).T
    signal_stats = {
        c: {k: r(desc.loc[c, k]) for k in ["mean", "std", "min", "1%", "50%", "99%", "max"]}
        for c in stat_cols
    }

    samp = df.sample(n=min(300_000, len(df)), random_state=0)
    corr_cols = W + XS
    corr = samp[corr_cols].corr().values

    # -- 3. Per-cycle aggregation -----------------------------------------
    key = ["unit", "cycle"]
    agg = df.groupby(key, sort=True)
    cyc = agg[W + XS + XV].mean()
    cyc_first = agg[TH + ["hs", "Fc", "RUL"]].first()
    cyc["duration_s"] = agg.size()
    cyc["alt_max"] = agg["alt"].max()
    cyc = cyc.join(cyc_first).reset_index()
    cyc["split"] = cyc.unit.map({u["unit"]: u["split"] for u in units})
    log(f"per-cycle table: {cyc.shape}")

    # -- 4. Healthy baseline model sensor = f(w) --------------------------
    healthy = df[(df.split == "dev") & (df.cycle <= HEALTHY_CYCLES)]
    healthy = healthy.iloc[:: 5]
    log(f"healthy baseline training rows: {len(healthy):,}")
    baseline = {}
    base_metrics = {}
    for s in XS:
        m = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.1, max_leaf_nodes=63, random_state=0)
        m.fit(healthy[W].values, healthy[s].values)
        res = healthy[s].values - m.predict(healthy[W].values)
        baseline[s] = (m, float(res.std()))
        base_metrics[s] = {"r2": r(m.score(healthy[W].values, healthy[s].values)), "res_std": r(res.std())}
    log("baseline models trained")

    Wvals = df[W].values
    res_cols = [f"r_{s}" for s in XS]
    for s in XS:
        m, sd = baseline[s]
        pred = np.empty(len(df), dtype=np.float32)
        for i in range(0, len(df), 1_000_000):
            pred[i:i + 1_000_000] = m.predict(Wvals[i:i + 1_000_000])
        df[f"r_{s}"] = (df[s].values - pred) / sd
    log("residuals computed")

    rcyc = df.groupby(key, sort=True)[res_cols].mean().reset_index()
    cyc = cyc.merge(rcyc, on=key)

    # Causal smoothing (only past cycles of the same unit)
    ewm_cols = [f"e_{s}" for s in XS]
    cyc[ewm_cols] = cyc.groupby("unit")[res_cols].transform(lambda x: x.ewm(span=EWM_SPAN).mean()).values
    cyc["hours_cum"] = cyc.groupby("unit")["duration_s"].cumsum() / 3600

    # Sensor sensitivity: corr(residual, health parameter) over dev cycles
    dev_c = cyc[cyc.split == "dev"]
    deg_params = [p for p in ["HPT_eff_mod", "LPT_eff_mod", "LPT_flow_mod"] if dev_c[p].std() > 0]
    sensitivity = {
        s: {p: r(np.corrcoef(dev_c[f"e_{s}"], dev_c[p])[0, 1], 3) for p in deg_params} for s in XS
    }

    # -- 5. RUL model ------------------------------------------------------
    feats = ewm_cols + res_cols + ["cycle", "hours_cum", "Fc"] + W
    target = "RUL"

    def make(loss="squared_error", q=None):
        kw = dict(max_iter=300, learning_rate=0.05, max_leaf_nodes=15, min_samples_leaf=10,
                  l2_regularization=1.0, random_state=0)
        return HistGradientBoostingRegressor(loss=loss, quantile=q, **kw) if q else HistGradientBoostingRegressor(**kw)

    dev_units = sorted(dev_c.unit.unique())
    cv, oof = [], []
    for u in dev_units:
        tr, va = dev_c[dev_c.unit != u], dev_c[dev_c.unit == u]
        m = make().fit(tr[feats], tr[target])
        p = np.clip(m.predict(va[feats]), 0, None)
        cv.append({"unit": int(u), "rmse": r(rmse(va[target], p), 4)})
        oof.append(np.abs(va[target].values - p) / (p + CONF_OFFSET))
    cv_rmse = float(np.mean([c["rmse"] for c in cv]))
    # Split-conformal style interval: relative error quantile from out-of-fold predictions
    conf_q = float(np.quantile(np.concatenate(oof), 0.8))
    log(f"LOUO CV RMSE (cycle level): {cv_rmse:.2f}; conformal q80 = {conf_q:.3f}")

    model = make().fit(dev_c[feats], dev_c[target])
    cyc["RUL_pred"] = np.clip(model.predict(cyc[feats]), 0, None)
    half = conf_q * (cyc["RUL_pred"] + CONF_OFFSET)
    cyc["RUL_lo"] = np.clip(cyc["RUL_pred"] - half, 0, None)
    cyc["RUL_hi"] = cyc["RUL_pred"] + half

    test_c = cyc[cyc.split == "test"]
    y, yh, w = test_c[target].values, test_c.RUL_pred.values, test_c.duration_s.values
    s_sum_c, s_mean_c = nasa_score(y, yh)
    s_sum_s, s_mean_s = nasa_score(y, yh, w)
    metrics = {
        "model": "HistGradientBoosting on causal residual signatures",
        "cv_dev_louo": cv,
        "cv_dev_rmse_mean": r(cv_rmse, 4),
        "interval": {"method": "conformal (LOUO relative error)", "level": 0.8, "q": r(conf_q, 4), "offset": CONF_OFFSET},
        "test": {
            "rmse_cycle": r(rmse(y, yh), 4),
            "rmse_sample": r(rmse(y, yh, w), 4),
            "mae_cycle": r(float(np.mean(np.abs(y - yh))), 4),
            "nasa_score_cycle_sum": r(s_sum_c, 5),
            "nasa_score_cycle_mean": r(s_mean_c, 4),
            "nasa_score_sample_mean": r(s_mean_s, 4),
            "interval_coverage_80": r(float(np.mean((y >= test_c.RUL_lo) & (y <= test_c.RUL_hi))), 3),
            "per_unit": [
                {"unit": int(u), "rmse": r(rmse(g[target], g.RUL_pred), 4)} for u, g in test_c.groupby("unit")
            ],
        },
    }
    log(f"TEST metrics: {metrics['test']}")

    pi = permutation_importance(model, test_c[feats], test_c[target], n_repeats=5, random_state=0,
                                scoring="neg_root_mean_squared_error")
    importance = sorted(
        [{"feature": f, "importance": r(v, 4)} for f, v in zip(feats, pi.importances_mean)],
        key=lambda d: -d["importance"] if d["importance"] is not None else 0,
    )

    # Health index: 1 at start, 0 at EOL using predicted life fraction
    cyc["HI_pred"] = (cyc.RUL_pred / (cyc.cycle + cyc.RUL_pred)).clip(0, 1)
    cyc["HI_true"] = cyc.RUL / (cyc.cycle + cyc.RUL)

    # -- 6. Export ---------------------------------------------------------
    out.mkdir(parents=True, exist_ok=True)
    mdl_json = dict(mdl.raw)
    dump(mdl_json, out / "mdl.json")

    summary = {
        "generated": time.strftime("%Y-%m-%d %H:%M"),
        "source_file": h5.name,
        "rows": int(len(df)),
        "rows_dev": int((df.split == "dev").sum()),
        "rows_test": int((df.split == "test").sum()),
        "groups": {k: v for k, v in names.items()},
        "mdl_coverage": coverage,
        "units": units,
        "signal_stats": signal_stats,
        "correlation": {"cols": corr_cols, "matrix": [r(row, 3) for row in corr]},
        "baseline": {"healthy_cycles": HEALTHY_CYCLES, "per_sensor": base_metrics},
        "sensitivity": sensitivity,
        "rul_metrics": metrics,
        "feature_importance": importance[:20],
    }
    dump(summary, out / "summary.json")

    per_cycle_cols = (["cycle", "duration_s", "alt_max", "Fc", "hs", "RUL", "RUL_pred", "RUL_lo", "RUL_hi",
                       "HI_true", "HI_pred"] + W + XS + XV + TH + res_cols + ewm_cols)
    for u, g in cyc.groupby("unit"):
        dump({"unit": int(u), "split": g.split.iloc[0], "cols": per_cycle_cols,
              "data": {c: r(g[c].values.tolist(), 6) for c in per_cycle_cols}},
             out / "units" / f"{int(u)}.json")

    # Full-flight traces (first and last flight of each unit) for twin playback
    sig_cols = W + XS + XV
    for u in sorted(df.unit.unique()):
        gu = df[df.unit == u]
        for tag, c in (("first", gu.cycle.min()), ("last", gu.cycle.max())):
            f = gu[gu.cycle == c].iloc[::FLIGHT_STRIDE]
            dump({"unit": int(u), "cycle": int(c), "stride_s": FLIGHT_STRIDE,
                  "data": {s: r(f[s].values.tolist(), 6) for s in sig_cols}},
                 out / "flights" / f"{int(u)}_{tag}.json")
    log(f"exported to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--h5", required=True, type=Path)
    ap.add_argument("--out", default=Path(__file__).resolve().parents[1] / "frontend" / "public" / "data", type=Path)
    a = ap.parse_args()
    main(a.h5, a.out)
