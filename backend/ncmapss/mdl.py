"""Load and query the Machine Description Language (MDL) file."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DEFAULT_MDL = Path(__file__).resolve().parents[2] / "mdl" / "turbofan_ncmapss.mdl.yaml"


@dataclass
class MDL:
    raw: dict[str, Any]

    @classmethod
    def load(cls, path: str | Path = DEFAULT_MDL) -> "MDL":
        with open(path, "r", encoding="utf-8") as fh:
            raw = yaml.safe_load(fh)
        mdl = cls(raw)
        mdl.validate()
        return mdl

    # ---- accessors -------------------------------------------------------
    @property
    def machine(self) -> dict:
        return self.raw["machine"]

    @property
    def signals(self) -> list[dict]:
        return self.raw["signals"]

    @property
    def components(self) -> list[dict]:
        return self.raw["components"]

    def signals_by_role(self, role: str) -> list[dict]:
        return [s for s in self.signals if s["role"] == role]

    def symbols(self, role: str) -> list[str]:
        return [s["symbol"] for s in self.signals_by_role(role)]

    def component_of_parameter(self, param: str) -> str:
        return self.signal(param)["component"]

    def catalog(self, component: str) -> dict | None:
        return next((c for c in self.raw.get("failure_mode_catalog", []) if c["component"] == component), None)

    def signal(self, symbol: str) -> dict:
        for s in self.signals:
            if s["symbol"] == symbol:
                return s
        raise KeyError(symbol)

    # ---- validation ------------------------------------------------------
    def validate(self) -> None:
        comp_ids = {c["id"] for c in self.components} | {s["id"] for s in self.raw["shafts"]}
        station_ids = {s["id"] for s in self.raw["stations"]}
        seen: set[str] = set()
        errors: list[str] = []
        for s in self.signals:
            sym = s["symbol"]
            if sym in seen:
                errors.append(f"duplicate signal {sym}")
            seen.add(sym)
            pl = s.get("placement")
            if pl:
                if pl.get("component") not in comp_ids:
                    errors.append(f"{sym}: unknown component {pl.get('component')}")
                if "station" in pl and pl["station"] not in station_ids:
                    errors.append(f"{sym}: unknown station {pl['station']}")
            if s["role"] == "health_parameter" and s.get("component") not in comp_ids:
                errors.append(f"{sym}: unknown component {s.get('component')}")
        for fm in self.raw.get("failure_mode_catalog", []):
            if fm["component"] not in comp_ids:
                errors.append(f"catalog: unknown component {fm['component']}")
            for hp in fm["health_parameters"]:
                if hp not in seen:
                    errors.append(f"catalog {fm['component']}: unknown health parameter {hp}")
        if errors:
            raise ValueError("MDL validation failed:\n  " + "\n  ".join(errors))
