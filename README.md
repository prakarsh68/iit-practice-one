# Turbofan Digital Twin: N-CMAPSS

A Machine Description Language (MDL), RUL prognostics and a 3D digital twin for the
NASA **N-CMAPSS** turbofan run-to-failure dataset (Arias Chao et al., 2021).

```
mdl/turbofan_ncmapss.mdl.yaml   <- the machine, described once (single source of truth)
backend/                        <- Python: HDF5 loader, analysis, GBM + CNN RUL models, JSON export
frontend/                       <- React + three.js dashboard, fleet twin and engine twin
```

## 1. What is in the dataset

| Item | Value (DS02) |
| --- | --- |
| Machine | C-MAPSS 90k-lbf two-spool high-bypass turbofan (simulated) |
| Engines | 9: dev units 2, 5, 10, 16, 18, 20 · test units 11, 14, 15 |
| Samples | 6,517,190 at 1 Hz (5.26 M dev, 1.25 M test) |
| Flights | 648 complete flights (climb, cruise, descent above 10,000 ft) |
| Failure modes | FM1: HPT efficiency (units 2, 5, 10) · FM2: HPT efficiency + LPT efficiency & flow (all others) |

Each HDF5 file has six groups, each split into `_dev` and `_test`:

| Group | Columns | Meaning |
| --- | --- | --- |
| `W` | alt, Mach, TRA, T2 | flight conditions (inputs) |
| `X_s` | T24, T30, T48, T50, P15, P2, P21, P24, Ps30, P40, P50, Nf, Nc, Wf | 14 physical sensors |
| `X_v` | T40, P30, P45, W21, W22, W25, W31, W32, W48, W50, SmFan, SmLPC, SmHPC, phi | 14 virtual sensors (model-only) |
| `T` | fan/LPC/HPC/HPT/LPT `_eff_mod` and `_flow_mod` | 10 hidden health parameters (ground-truth degradation) |
| `Y` | RUL | label, in flight cycles |
| `A` | unit, cycle, Fc, hs | engine id, flight number, flight class (1 = short, 2 = medium, 3 = long), health state (1 = normal, 0 = abnormal degradation) |

The other files (DS01, DS03–DS08d) simulate the same engine with other fleets and failure modes.
All 10 files are processed with the same MDL. Each dataset's failure modes are derived from the data:
the pipeline checks which health parameters degrade in each engine.

## 2. The MDL

`mdl/turbofan_ncmapss.mdl.yaml` describes:

* **machine**: type, thrust class, operating envelope, sampling rate.
* **datasets**: registry of the 10 N-CMAPSS files.
* **shafts**: LP spool (fan + LPC + LPT, speed `Nf`) and HP spool (HPC + HPT, speed `Nc`).
* **stations**: C-MAPSS station numbers 2, 21, 15, 24, 25, 30, 40, 45, 48, 50, 90, with axial positions.
* **components**: inlet, fan, bypass duct, LPC, HPC, combustor, HPT, LPT, nozzle and casings, each with
  geometry, stages, spool and the health parameters that degrade it.
* **signals**: all 47 signals with role, units, HDF5 source, and a 3D **placement**
  (component, station, x/r/θ, probe type) for every physical and virtual sensor.
* **failure_mode_catalog**: what degradation of each component (fan, LPC, HPC, HPT, LPT) looks like in the sensors.
* **flight_classes**, **prognostics** (target, allowed and forbidden inputs, metrics).

The pipeline checks the MDL against every file on load.

## 3. Method and results

1. **Healthy baseline.** For each of the 14 sensors, a gradient-boosting model `sensor = f(alt, Mach, TRA, T2)`
   is fitted on the first 10 flights of the dev engines (R² ≥ 0.999).
2. **Residuals.** `(measured − expected) / σ_healthy` per second, averaged per flight and smoothed causally
   with an exponentially weighted mean. This removes the effect of flight conditions and leaves degradation.
3. **RUL model.** Gradient boosting on residual signatures, cycle count and cumulative hours. Only
   physical sensors and flight data are used; health parameters, virtual sensors and `hs` are excluded.
   The 80 % interval is calibrated with conformal prediction on leave-one-unit-out errors.

| Metric (unseen test units 11, 14, 15) | Value |
| --- | --- |
| RMSE per flight cycle | **6.39 cycles** |
| RMSE per sample (paper metric) | 7.87 cycles |
| MAE | 4.38 cycles |
| NASA score, mean per sample | 2.10 |
| 80 % interval coverage | 90.6 % |
| Dev leave-one-unit-out RMSE | 7.91 cycles |

Most informative sensors: **T50 and T48** (exhaust-gas temperatures), then T24, Wf and Nc. These match
the expected HPT/LPT efficiency-loss symptoms.

## 4. Run it

```bash
pip install -r backend/requirements.txt
```

```bash
cd backend && python pipeline.py --h5 /path/to/N-CMAPSS_DS02-006.h5
```

The pipeline writes `frontend/public/data/` (about 5 MB, committed, so the dashboard runs without the 2.4 GB file):

```bash
cd frontend && npm install && npm run dev
```

Dataset source: NASA PCoE data repository, "Turbofan Engine Degradation Simulation Data Set 2".

## 5. Dashboard

* **Overview**: machine card from the MDL, failure modes, fleet table.
* **Sensors & statistics**: per-cycle trend and residual for any signal, statistics for all signals, correlation matrix, baseline quality and sensitivity to degradation.
* **RUL & health**: predicted vs. true RUL with interval, health index, ground-truth θ, metrics, feature importance.
* **Digital twin**: three.js engine built from the MDL geometry. All sensors appear at their stations with labels.
  Components are tinted by real degradation, rotors spin with Nf/Nc, and you can play back the first or last
  flight of any engine. Click any part for details.
