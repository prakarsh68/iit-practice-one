import { Fragment, useEffect, useMemo, useState } from 'react';
import { Canvas } from '@react-three/fiber';
import { Html, OrbitControls } from '@react-three/drei';
import EngineModel from '../components/EngineModel.jsx';
import { fetchJSON, rows, fmt, componentSeverity, MODEL_LABEL } from '../data.js';
import { statusOf, Status } from './Prognostics.jsx';

const DX = 7.2;   // spacing between engines along x (engine length ~5.6 m)
const DY = 4.6;   // spacing between rows

/** Row of a unit at the chosen fleet position (cycle or life fraction). */
function rowAt(unitRows, mode, pos) {
  if (!unitRows?.length) return null;
  const n = unitRows.length;
  const c = mode === 'cycle' ? Math.min(pos, n) : Math.max(1, Math.round((pos / 100) * n));
  return { ...unitRows[c - 1], failed: mode === 'cycle' && pos > n };
}

export default function Fleet({ summary, mdl, ds, onOpenTwin }) {
  const [all, setAll] = useState(null);
  const [mode, setMode] = useState('cycle');
  const maxCycle = Math.max(...summary.units.map((u) => u.cycles));
  const [pos, setPos] = useState(Math.round(maxCycle / 2));
  const [playing, setPlaying] = useState(false);
  const [selected, setSelected] = useState(null);
  const [split, setSplit] = useState('all');

  useEffect(() => {
    let alive = true;
    Promise.all(summary.units.map((u) => fetchJSON(`ds/${ds}/units/${u.unit}.json`)))
      .then((files) => alive && setAll(Object.fromEntries(files.map((f) => [f.unit, rows(f)]))));
    return () => { alive = false; };
  }, [ds, summary]);

  const limit = mode === 'cycle' ? maxCycle : 100;
  useEffect(() => { setPos((p) => Math.min(p, limit)); }, [limit]);
  useEffect(() => {
    if (!playing) return undefined;
    const id = setInterval(() => setPos((p) => (p >= limit ? 1 : p + 1)), mode === 'cycle' ? 250 : 120);
    return () => clearInterval(id);
  }, [playing, limit, mode]);

  const units = summary.units.filter((u) => split === 'all' || u.split === split);
  const cols = units.length <= 4 ? 2 : units.length <= 9 ? 3 : 4;
  const nRows = Math.ceil(units.length / cols);

  const state = useMemo(() => {
    if (!all) return [];
    return units.map((u, i) => {
      const row = rowAt(all[u.unit], mode, pos);
      return {
        ...u, row,
        severity: row && !row.failed ? componentSeverity(mdl, summary, row) : Object.fromEntries(mdl.components.map((c) => [c.id, row?.failed ? 1 : 0])),
        x: (i % cols) * DX - ((cols - 1) * DX) / 2 - 2,
        y: -Math.floor(i / cols) * DY + ((nRows - 1) * DY) / 2,
      };
    });
  }, [all, units, mode, pos, mdl, summary, cols, nRows]);

  const ranked = [...state].sort((a, b) => (a.row?.failed ? -1 : b.row?.failed ? 1 : (a.row?.RUL_pred ?? 1e9) - (b.row?.RUL_pred ?? 1e9)));
  const sel = state.find((s) => s.unit === selected);
  const camZ = Math.max(cols * DX, nRows * DY * 1.6) * 0.95 + 4;
  const fmOf = Object.fromEntries(summary.failure_modes.map((f) => [f.id, f]));

  return (
    <div className="fleet">
      <div className="viewport">
        {!all && <div className="card" style={{ margin: 16 }}>Loading fleet…</div>}
        {all && (
          <Canvas camera={{ position: [0, 1.5, camZ], fov: 40 }} onPointerMissed={() => setSelected(null)} dpr={[1, 1.5]}>
            <color attach="background" args={['#191919']} />
            <ambientLight intensity={0.6} />
            <directionalLight position={[6, 8, 10]} intensity={1.2} />
            <directionalLight position={[-6, -4, -6]} intensity={0.4} />
            {state.map((s) => {
              const st = s.row?.failed ? { key: 'critical', label: 'Failed' } : statusOf(s.row?.RUL_pred);
              return (
                <group key={s.unit} position={[s.x, s.y, 0]} rotation={[0, -0.45, 0]}>
                  <EngineModel mdl={mdl} componentSeverity={s.severity} selected={null}
                    onSelect={() => setSelected(s.unit)} showLabels={false} showSensors={false} showStations={false} neutral />
                  <Html position={[2, 2.25, 0]} center zIndexRange={[10, 0]}>
                    <div className={`engine-tag ${selected === s.unit ? 'sel' : ''}`} onClick={() => setSelected(s.unit)}>
                      <span className="u">Unit {s.unit}</span><span className="badge">{s.split}</span><span className="badge">{s.failure_mode}</span><br />
                      {s.row?.failed
                        ? <span style={{ color: 'var(--critical)' }}>■ Failed at cycle {s.cycles}</span>
                        : <>cycle {s.row?.cycle} · RUL <b>{fmt(s.row?.RUL_pred, 1)}</b> <span style={{ color: 'var(--text-secondary)' }}>(true {s.row?.RUL})</span>{' '}
                          <span style={{ color: `var(--${st?.key})` }}>{st?.key === 'good' ? '●' : st?.key === 'critical' ? '■' : '▲'}</span></>}
                    </div>
                  </Html>
                </group>
              );
            })}
            <OrbitControls target={[0, 0, 0]} makeDefault enableDamping />
          </Canvas>
        )}
        <div className="overlay">
          <button className="small" onClick={() => setPlaying((p) => !p)}>{playing ? 'Pause' : 'Play'}</button>
          <select value={mode} onChange={(e) => { setMode(e.target.value); setPos(e.target.value === 'cycle' ? Math.round(maxCycle / 2) : 50); }}>
            <option value="cycle">Same flight cycle</option>
            <option value="life">Same fraction of life</option>
          </select>
          <input type="range" min={1} max={limit} value={pos} onChange={(e) => setPos(+e.target.value)} aria-label="Fleet position" />
          <span style={{ fontVariantNumeric: 'tabular-nums', fontSize: 12, color: 'var(--text-secondary)', minWidth: 110 }}>
            {mode === 'cycle' ? `cycle ${pos} / ${maxCycle}` : `${pos} % of each engine's life`}
          </span>
        </div>
      </div>

      <aside className="side">
        <div className="card">
          <h3>Fleet at a glance: {ds}</h3>
          <div className="sub">
            {summary.units.length} engines, each drawn from the same MDL. Components are grey when healthy and turn red
            in proportion to their true degradation (θ), relative to the worst engine in the dataset. Predictions: {MODEL_LABEL[summary.default_model]}.
          </div>
          <div className="controls" style={{ marginBottom: 0 }}>
            <label>Show
              <select value={split} onChange={(e) => setSplit(e.target.value)}>
                <option value="all">All engines</option>
                <option value="dev">Development</option>
                <option value="test">Test</option>
              </select>
            </label>
          </div>
        </div>

        {sel && (
          <div className="card">
            <h3>Unit {sel.unit} <span className="badge">{sel.split}</span></h3>
            <div className="sub">{fmOf[sel.failure_mode]?.name} · flight class {sel.flight_class} · EOL {sel.cycles} cycles</div>
            <dl className="kv">
              <dt>Cycle</dt><dd>{sel.row?.cycle}</dd>
              <dt>Predicted RUL</dt><dd>{sel.row?.failed ? 'failed' : `${fmt(sel.row?.RUL_pred, 1)} (${fmt(sel.row?.RUL_lo, 1)}–${fmt(sel.row?.RUL_hi, 1)})`}</dd>
              <dt>True RUL</dt><dd>{sel.row?.failed ? 0 : sel.row?.RUL}</dd>
              <dt>Status</dt><dd>{sel.row?.failed ? 'Failed' : <Status rul={sel.row?.RUL_pred} />}</dd>
              {(fmOf[sel.failure_mode]?.health_parameters ?? []).map((p) => <Fragment key={p}><dt>{p}</dt><dd>{fmt(sel.row?.[p], 4)}</dd></Fragment>)}
            </dl>
            <button className="small" style={{ marginTop: 12 }} onClick={() => onOpenTwin(sel.unit)}>Open in engine twin →</button>
          </div>
        )}

        <div className="card">
          <h3>Maintenance priority</h3>
          <div className="sub">Sorted by predicted RUL at the current position. Click a row to select the engine.</div>
          <table>
            <thead><tr><th>Unit</th><th className="num">Cycle</th><th className="num">Pred. RUL</th><th className="num">True</th><th>Status</th></tr></thead>
            <tbody>
              {ranked.map((s) => (
                <tr key={s.unit} className="clickable" onClick={() => setSelected(s.unit)} style={{ background: s.unit === selected ? 'var(--surface-2)' : undefined }}>
                  <td>{s.unit} <span className="badge">{s.split}</span></td>
                  <td className="num">{s.row?.cycle}</td>
                  <td className="num">{s.row?.failed ? '–' : fmt(s.row?.RUL_pred, 1)}</td>
                  <td className="num">{s.row?.failed ? 0 : s.row?.RUL}</td>
                  <td>{s.row?.failed ? <span className="pill" style={{ borderColor: 'var(--critical)' }}><span style={{ color: 'var(--critical)' }}>■</span>Failed</span> : <Status rul={s.row?.RUL_pred} />}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </aside>
    </div>
  );
}
