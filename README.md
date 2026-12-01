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
2. **Residuals.** `(measured − expected) / σ_healthy`, averaged per flight and smoothed causally. This removes the
   effect of flight conditions and leaves degradation.
3. **RUL models.** Only flight conditions and physical sensors are used; health parameters, virtual sensors and `hs`
   are never inputs.
   * **GBM**: gradient boosting on residual signatures + cycle count + cumulative hours.
   * **CNN**: 1D CNN on raw 10-minute windows (0.1 Hz) of the 18 raw channels. One dev engine is held out to pick
     the number of epochs; the final model averages 3 seeds. A flight's prediction is the median of its windows.
   * **Ensemble**: mean of GBM and CNN (default in the dashboard).
   * 80 % intervals use conformal calibration on held-out engines.

Test RMSE in flight cycles, on test engines never used for training (per cycle / per 1 Hz sample; bold = best per cycle):

| Dataset | Engines | Failure mode(s) (derived from data) | GBM | CNN | Ensemble |
| --- | --- | --- | --- | --- | --- |
| DS01 | 10 | HPT eff degradation | 8.62 / 7.07 | 8.85 / 7.02 | **8.17** / 6.32 |
| DS02 | 9 | HPT eff degradation / HPT eff + LPT eff & flow degradation | 6.56 / 8.11 | 5.69 / 5.88 | **5.47** / 6.53 |
| DS03 | 15 | HPT eff + LPT eff & flow degradation | **7.73** / 7.51 | 10.01 / 8.16 | 8.06 / 6.92 |
| DS04 | 10 | FAN eff & flow degradation | 9.73 / 9.49 | 10.66 / 10.19 | **9.25** / 8.84 |
| DS05 | 10 | HPC eff & flow degradation | 8.94 / 8.83 | 8.16 / 7.95 | **6.75** / 7.21 |
| DS06 | 10 | LPC eff & flow + HPC eff & flow degradation | 7.71 / 7.60 | 8.30 / 7.49 | **7.47** / 7.01 |
| DS07 | 10 | LPT eff & flow degradation | **8.81** / 10.93 | 11.39 / 13.64 | 9.62 / 11.96 |
| DS08a | 15 | All components (fan, LPC, HPC, HPT, LPT) degradation | **8.51** / 7.27 | 14.82 / 13.25 | 10.82 / 9.55 |
| DS08c | 10 | All components (fan, LPC, HPC, HPT, LPT) degradation | **4.06** / 4.03 | 7.84 / 7.78 | 5.32 / 5.29 |

DS08d is not included: the file in NASA's archive is truncated (32 bytes shorter than its HDF5 header states, with a
corrupted symbol table), so no HDF5 reader can open it. The archive's checksum matches, so the damage is in the original file.

Notes:
* No single model wins everywhere. The CNN is strongest when one or two components wear (DS02), the GBM when all
  components wear (DS08a, DS08c) or on LPT-only wear (DS07). The ensemble is usually best or close to best.
* The GBM intervals reach 66–98 % coverage on the test engines. The CNN and ensemble intervals are **conservative**
  (≈ 93–100 % coverage): they are calibrated on one held-out engine using a single network, which is weaker than the
  final 3-seed model. A unit-wise k-fold calibration would tighten them.
* Most informative sensors: the exhaust temperatures **T48 and T50**, then T24, Wf and Nc, matching the expected turbine-wear symptoms.

## 4. Run it

```bash
pip install -r backend/requirements.txt
```

```bash
cd backend && python pipeline.py --h5 /path/to/N-CMAPSS_DS02-006.h5
```

Add `--no-cnn` to skip the CNN. To process every dataset inside NASA's `data_set.zip`, one at a time:

```bash
bash backend/run_all.sh /path/to/data_set.zip
```

The pipeline writes `frontend/public/data/ds/<DSxx>/` and updates `datasets.json`. These results are committed, so the dashboard runs without the raw files:

```bash
cd frontend && npm install && npm run dev
```

Dataset source: NASA PCoE data repository, "Turbofan Engine Degradation Simulation Data Set 2".

## 5. Dashboard

The **Dataset** selector in the top bar switches every page between DS01 … DS08c.

* **Overview**: machine card from the MDL, failure modes derived for the dataset, fleet table, and a comparison of all datasets and models.
* **Sensors & statistics**: per-cycle trend and residual for any signal, statistics for all signals, correlation matrix, baseline quality and sensitivity to degradation.
* **RUL & health**: model selector (GBM / CNN / Ensemble), predicted vs. true RUL with interval, health index, ground-truth θ,
  model comparison table, RMSE per engine, CNN training curve, GBM feature importance.
* **Fleet twin**: every engine of the dataset in one three.js scene, grey when healthy and red in proportion to true wear.
  Play through the fleet's life by flight cycle or by fraction of life; a maintenance-priority table ranks engines
  by predicted RUL, and "Open in engine twin" jumps to the detailed view.
* **Engine twin**: one engine built from the MDL geometry, with all sensors at their stations and labelled.
  Components are tinted by real degradation, rotors spin with Nf/Nc, and you can play back the first or last
  flight of any engine. Click any part for details.

A plain-language explanation of the whole project is in [`docs/Project_Explained.pdf`](docs/Project_Explained.pdf)
(rebuild it with `python docs/build_explainer_pdf.py <screenshot_dir>`).
