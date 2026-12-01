"""Read N-CMAPSS HDF5 files into a single pandas DataFrame, driven by the MDL."""
from __future__ import annotations

from pathlib import Path

import h5py
import numpy as np
import pandas as pd

GROUPS = ["W", "X_s", "X_v", "T", "Y", "A"]


def _var_names(hdf: h5py.File, group: str) -> list[str]:
    if group == "Y":
        return ["RUL"]
    return [v.decode() if isinstance(v, bytes) else str(v) for v in np.array(hdf[f"{group}_var"])]


def load_h5(path: str | Path, dtype=np.float32) -> tuple[pd.DataFrame, dict[str, list[str]]]:
    """Return (df, varnames). df holds dev + test rows with a `split` column."""
    frames = []
    names: dict[str, list[str]] = {}
    with h5py.File(path, "r") as hdf:
        for g in GROUPS:
            names[g] = _var_names(hdf, g)
        for split in ("dev", "test"):
            cols = {}
            for g in GROUPS:
                arr = np.asarray(hdf[f"{g}_{split}"], dtype=dtype)
                if arr.ndim == 1:
                    arr = arr[:, None]
                for i, n in enumerate(names[g]):
                    cols[n] = arr[:, i]
            df = pd.DataFrame(cols)
            df["split"] = split
            frames.append(df)
    df = pd.concat(frames, ignore_index=True)
    for c in ("unit", "cycle", "Fc", "hs"):
        df[c] = df[c].astype(np.int16)
    df["RUL"] = df["RUL"].astype(np.int16)
    return df, names
