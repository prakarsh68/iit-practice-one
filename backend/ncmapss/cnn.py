"""1D convolutional network for RUL on raw N-CMAPSS sensor windows.

Input  : windows of the raw flight-condition (W) and physical-sensor (X_s)
         channels, downsampled from 1 Hz to 1 / DOWNSAMPLE Hz, standardised
         with development-set statistics. Windows never cross flight cycles.
Output : RUL of the flight the window belongs to (in cycles).

Training: development units only. One development unit is held out to choose
the number of epochs and to calibrate a conformal interval; the final network
is then retrained on all development units for that many epochs.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np
import pandas as pd
import torch
from torch import nn

DOWNSAMPLE = 10      # 1 Hz -> 0.1 Hz
WIN = 60             # 60 steps = 10 min of flight
TRAIN_STRIDE = 5     # steps between training windows
PRED_STRIDE = 15     # steps between inference windows
MAX_EPOCHS = 25
BATCH = 256
RUL_SCALE = 100.0
N_SEEDS = 3
MIN_EPOCHS = 8


class RulCNN(nn.Module):
    def __init__(self, channels: int):
        super().__init__()
        self.net = nn.Sequential(
            nn.Conv1d(channels, 32, 9, padding=4), nn.BatchNorm1d(32), nn.ReLU(),
            nn.Conv1d(32, 64, 9, padding=4), nn.BatchNorm1d(64), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(64, 64, 9, padding=4), nn.BatchNorm1d(64), nn.ReLU(), nn.MaxPool1d(2),
            nn.Conv1d(64, 64, 5, padding=2), nn.ReLU(),
            nn.AdaptiveAvgPool1d(1), nn.Flatten(),
            nn.Linear(64, 64), nn.ReLU(), nn.Dropout(0.3), nn.Linear(64, 1),
        )

    def forward(self, x):            # x: (B, C, T)
        return self.net(x).squeeze(-1)


@dataclass
class Windows:
    starts: np.ndarray   # index into the downsampled array
    unit: np.ndarray
    cycle: np.ndarray
    rul: np.ndarray


def _windows(meta: pd.DataFrame, stride: int) -> Windows:
    """Window starts for every (unit, cycle) segment of the downsampled table."""
    starts, unit, cycle, rul = [], [], [], []
    seg = meta.groupby(["unit", "cycle"], sort=False).indices
    for (u, c), idx in seg.items():
        lo, hi = idx.min(), idx.max() + 1
        if hi - lo < WIN:
            s = np.array([lo])               # short flight: one (padded) window
        else:
            s = np.arange(lo, hi - WIN + 1, stride)
        starts.append(s)
        unit.append(np.full(len(s), u))
        cycle.append(np.full(len(s), c))
        rul.append(np.full(len(s), meta.RUL.values[lo]))
    return Windows(*(np.concatenate(a) for a in (starts, unit, cycle, rul)))


def _batch(X: np.ndarray, starts: np.ndarray) -> torch.Tensor:
    idx = np.minimum(starts[:, None] + np.arange(WIN)[None, :], len(X) - 1)
    return torch.from_numpy(X[idx]).permute(0, 2, 1).contiguous()


def _predict(model: RulCNN, X: np.ndarray, starts: np.ndarray) -> np.ndarray:
    model.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(starts), 2048):
            out.append(model(_batch(X, starts[i:i + 2048])).numpy())
    return np.clip(np.concatenate(out) * RUL_SCALE, 0, None)


def _train(X, win: Windows, epochs: int, seed: int, val=None, log=print):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    model = RulCNN(X.shape[1])
    opt = torch.optim.AdamW(model.parameters(), lr=2e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=2e-3, total_steps=epochs * (len(win.starts) // BATCH + 1))
    y_all = torch.from_numpy((win.rul / RUL_SCALE).astype(np.float32))
    history = []
    best_val, best_pred = np.inf, None
    for ep in range(epochs):
        model.train()
        perm = rng.permutation(len(win.starts))
        tot = 0.0
        t0 = time.time()
        for i in range(0, len(perm), BATCH):
            b = perm[i:i + BATCH]
            xb = _batch(X, win.starts[b])
            loss = nn.functional.mse_loss(model(xb), y_all[b])
            opt.zero_grad()
            loss.backward()
            opt.step()
            sched.step()
            tot += loss.item() * len(b)
        msg = {"epoch": ep + 1, "train_rmse": float(np.sqrt(tot / len(perm)) * RUL_SCALE)}
        if val is not None:
            Xv_starts, yv = val
            pv = _predict(model, X, Xv_starts)
            msg["val_rmse"] = float(np.sqrt(np.mean((pv - yv) ** 2)))
            if msg["val_rmse"] < best_val:
                best_val, best_pred = msg["val_rmse"], pv
        history.append(msg)
        log(f"  cnn epoch {ep + 1}/{epochs} {msg} ({time.time() - t0:.0f}s)")
    return model, history, best_pred


def run_cnn(df: pd.DataFrame, W: list[str], XS: list[str], log=print, seed: int = 0) -> dict:
    """Train on dev units, predict every flight cycle of every unit.

    Returns dict with per-cycle predictions (DataFrame unit, cycle, RUL_cnn),
    window-level test metrics, the conformal q from the hold-out unit, history.
    """
    torch.set_num_threads(max(1, torch.get_num_threads()))
    feats = W + XS
    ds = df.iloc[::DOWNSAMPLE][["unit", "cycle", "RUL", "split"] + feats].reset_index(drop=True)
    dev = ds.split.values == "dev"
    mu, sd = ds.loc[dev, feats].mean(), ds.loc[dev, feats].std() + 1e-6
    X = ((ds[feats] - mu) / sd).values.astype(np.float32)

    meta = ds[["unit", "cycle", "RUL", "split"]]
    train_w = _windows(meta[dev], TRAIN_STRIDE)
    dev_units = sorted(meta[dev].unit.unique())
    hold = dev_units[-1]

    # 1) hold-out run: choose epochs, calibrate interval
    m_tr = train_w.unit != hold
    sub = Windows(train_w.starts[m_tr], train_w.unit[m_tr], train_w.cycle[m_tr], train_w.rul[m_tr])
    hold_w = _windows(meta[meta.unit == hold], PRED_STRIDE)
    log(f"CNN: {len(train_w.starts):,} training windows, hold-out unit {hold}")
    _, hist, hold_pred = _train(X, sub, MAX_EPOCHS, seed, val=(hold_w.starts, hold_w.rul), log=log)
    best_ep = int(np.argmin([h["val_rmse"] for h in hist])) + 1
    # hold-out per-cycle predictions at the best epoch, for interval calibration
    hp = pd.DataFrame({"unit": hold_w.unit, "cycle": hold_w.cycle, "RUL": hold_w.rul, "pred": hold_pred})
    holdout_cycles = hp.groupby(["unit", "cycle"]).agg(RUL=("RUL", "first"), RUL_cnn=("pred", "median")).reset_index()
    log(f"CNN: best epoch on hold-out = {best_ep}")

    # 2) final models on all dev units: average of N_SEEDS networks (reduces variance)
    all_w = _windows(meta, PRED_STRIDE)
    pred = np.zeros(len(all_w.starts))
    for k in range(N_SEEDS):
        model, _, _ = _train(X, train_w, max(best_ep, MIN_EPOCHS), seed + 1 + k, log=log)
        pred += _predict(model, X, all_w.starts) / N_SEEDS
    win_df = pd.DataFrame({"unit": all_w.unit, "cycle": all_w.cycle, "RUL": all_w.rul, "pred": pred})
    per_cycle = win_df.groupby(["unit", "cycle"]).pred.median().rename("RUL_cnn").reset_index()

    test_units = set(meta[~dev].unit.unique())
    tw = win_df[win_df.unit.isin(test_units)]
    window_rmse = float(np.sqrt(np.mean((tw.RUL - tw.pred) ** 2)))
    return {
        "per_cycle": per_cycle,
        "history": hist,
        "best_epoch": best_ep,
        "holdout_unit": int(hold),
        "holdout_cycles": holdout_cycles,
        "test_window_rmse": window_rmse,
        "n_seeds": N_SEEDS,
        "config": {"downsample": DOWNSAMPLE, "window_steps": WIN, "window_seconds": WIN * DOWNSAMPLE,
                   "channels": feats, "train_windows": int(len(train_w.starts))},
    }
