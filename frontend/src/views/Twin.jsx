import { Fragment, Suspense, useEffect, useMemo, useState } from 'react';
import { Canvas } from '@react-three/fiber';
import { OrbitControls, GizmoHelper, GizmoViewport } from '@react-three/drei';
import { Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import EngineModel from '../components/EngineModel.jsx';
import { useJSON, rows, fmt, ROLE_LABEL } from '../data.js';
import { AXIS, Tip } from '../components/ChartBits.jsx';
import { Status } from './Prognostics.jsx';

const SEV_SCALE = 0.02; // |theta| at which a component is drawn fully "critical"

export default function Twin({ summary, mdl }) {
  const [unit, setUnit] = useState(summary.units[0].unit);
  const [which, setWhich] = useState('last');
  const [t, setT] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [selected, setSelected] = useState({ kind: 'component', id: 'hpt' });
  const [showLabels, setShowLabels] = useState(true);
  const [showVirtual, setShowVirtual] = useState(false);
  const [showStations, setShowStations] = useState(false);

  const flight = useJSON(`flights/${unit}_${which}.json`);
  const unitFile = useJSON(`units/${unit}.json`);
  const cycles = useMemo(() => rows(unitFile.data), [unitFile.data]);
  const n = flight.data ? flight.data.data.alt.length : 0;

  useEffect(() => { setT(0); }, [unit, which]);
  useEffect(() => {
    if (!playing || !n) return undefined;
    const id = setInterval(() => setT((v) => (v + 1) % n), 60);
    return () => clearInterval(id);
  }, [playing, n]);

  const values = useMemo(() => {
    if (!flight.data) return {};
    return Object.fromEntries(Object.entries(flight.data.data).map(([k, arr]) => [k, arr[Math.min(t, arr.length - 1)]]));
  }, [flight.data, t]);

  const ranges = useMemo(() => Object.fromEntries(
    Object.entries(summary.signal_stats).map(([k, s]) => [k, [s['1%'], s['99%']]]),
  ), [summary]);

  const cycleRow = cycles.find((c) => c.cycle === flight.data?.cycle);

  const severity = useMemo(() => {
    if (!cycleRow) return {};
    const out = {};
    mdl.components.forEach((c) => {
      const hp = c.health_parameters ?? [];
      const worst = Math.min(0, ...hp.map((p) => cycleRow[p] ?? 0));
      out[c.id] = Math.min(1, -worst / SEV_SCALE);
    });
    return out;
  }, [cycleRow, mdl]);

  const durationMin = n ? ((n * (flight.data?.stride_s ?? 1)) / 60).toFixed(0) : 0;

  return (
    <div className="twin">
      <div className="viewport">
        <Canvas camera={{ position: [2.4, 2.2, 6.2], fov: 42 }} onPointerMissed={() => setSelected(null)} dpr={[1, 2]}>
          <color attach="background" args={['#191919']} />
          <ambientLight intensity={0.55} />
          <directionalLight position={[4, 6, 5]} intensity={1.2} />
          <directionalLight position={[-4, -2, -5]} intensity={0.4} />
          <Suspense fallback={null}>
            <EngineModel mdl={mdl} values={values} ranges={ranges} componentSeverity={severity}
              selected={selected} onSelect={setSelected} showLabels={showLabels}
              showVirtual={showVirtual} showStations={showStations} speeds={playing ? values : { Nf: 0, Nc: 0 }} />
          </Suspense>
          <gridHelper args={[12, 24, '#303030', '#262626']} position={[2, -1.9, 0]} />
          <OrbitControls target={[2, 0, 0]} makeDefault enableDamping />
          <GizmoHelper alignment="top-right" margin={[60, 60]}>
            <GizmoViewport axisColors={['#ec4647', '#0aac23', '#338ced']} labelColor="#191919" />
          </GizmoHelper>
        </Canvas>
        <div className="overlay">
          <button className="small" onClick={() => setPlaying((p) => !p)} disabled={!n}>{playing ? 'Pause' : 'Play'}</button>
          <input type="range" min={0} max={Math.max(0, n - 1)} value={t} onChange={(e) => setT(+e.target.value)} aria-label="Flight time" />
          <span style={{ fontVariantNumeric: 'tabular-nums', fontSize: 12, color: 'var(--text-secondary)' }}>
            t = {Math.round((t * (flight.data?.stride_s ?? 1)) / 60)} / {durationMin} min · alt {fmt(values.alt, 0)} ft · M {fmt(values.Mach, 2)} · TRA {fmt(values.TRA, 1)} %
          </span>
        </div>
      </div>

      <aside className="side">
        <div className="card">
          <div className="controls" style={{ marginBottom: 8 }}>
            <label>Unit
              <select value={unit} onChange={(e) => setUnit(+e.target.value)}>
                {summary.units.map((u) => <option key={u.unit} value={u.unit}>Unit {u.unit} ({u.split})</option>)}
              </select>
            </label>
            <label>Flight
              <select value={which} onChange={(e) => setWhich(e.target.value)}>
                <option value="first">First (healthy)</option>
                <option value="last">Last (end of life)</option>
              </select>
            </label>
          </div>
          <div className="controls" style={{ marginBottom: 0 }}>
            <label><input type="checkbox" checked={showLabels} onChange={(e) => setShowLabels(e.target.checked)} /> Labels</label>
            <label><input type="checkbox" checked={showStations} onChange={(e) => setShowStations(e.target.checked)} /> Stations</label>
            <label><input type="checkbox" checked={showVirtual} onChange={(e) => setShowVirtual(e.target.checked)} /> Virtual sensors</label>
          </div>
          {cycleRow && (
            <dl className="kv" style={{ marginTop: 8 }}>
              <dt>Cycle</dt><dd>{cycleRow.cycle} of {cycles.length}</dd>
              <dt>Predicted RUL</dt><dd>{fmt(cycleRow.RUL_pred, 1)} cycles <Status rul={cycleRow.RUL_pred} /></dd>
              <dt>True RUL</dt><dd>{cycleRow.RUL} cycles</dd>
            </dl>
          )}
        </div>

        <Inspector selected={selected} mdl={mdl} values={values} summary={summary} cycleRow={cycleRow}
          flight={flight.data} t={t} />

        <div className="card">
          <h3>Legend</h3>
          <div className="legend-row" style={{ flexDirection: 'column', gap: 6 }}>
            <span>● Sphere = physical sensor · ◇ wireframe = virtual sensor</span>
            <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              Sensor value (fleet 1–99 % range):
              <span style={{ width: 80, height: 8, borderRadius: 4, background: 'linear-gradient(90deg,#1757ac,#fbb315)' }} /> low → high
            </span>
            <span style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
              Component tint: type colour → <span className="dot" style={{ background: 'var(--critical)' }} /> degraded (θ ≤ −{SEV_SCALE})
            </span>
            <span>Rotors spin in proportion to Nf / Nc while playing.</span>
          </div>
        </div>

        <div className="card">
          <h3>All sensors at t</h3>
          <table>
            <tbody>
              {mdl.signals.filter((s) => s.placement && (showVirtual || s.role !== 'virtual')).map((s) => (
                <tr key={s.symbol} onClick={() => setSelected({ kind: 'sensor', id: s.symbol })} style={{ cursor: 'pointer', background: selected?.id === s.symbol ? 'var(--surface-2)' : undefined }}>
                  <td>{s.symbol}</td><td style={{ color: 'var(--text-secondary)' }}>{s.description}</td>
                  <td className="num">{fmt(values[s.symbol])}</td><td>{s.units}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </aside>
    </div>
  );
}

function Inspector({ selected, mdl, values, summary, cycleRow, flight, t }) {
  if (!selected) return <div className="card"><h3>Inspector</h3><div className="sub">Click a component, shaft or sensor in the 3D view.</div></div>;

  if (selected.kind === 'sensor') {
    const s = mdl.signals.find((x) => x.symbol === selected.id);
    const st = summary.signal_stats[s.symbol];
    const comp = mdl.components.find((c) => c.id === s.placement.component) ?? mdl.shafts.find((c) => c.id === s.placement.component);
    const station = mdl.stations.find((x) => x.id === s.placement.station);
    const series = flight?.data[s.symbol]?.map((v, i) => ({ i, v })) ?? [];
    const base = summary.baseline.per_sensor[s.symbol];
    const sens = summary.sensitivity[s.symbol];
    return (
      <div className="card">
        <h3>{s.symbol}: {s.description}</h3>
        <div className="sub">{ROLE_LABEL[s.role]}{s.placement.kind ? ` · ${s.placement.kind}` : ''}</div>
        <dl className="kv">
          <dt>Value now</dt><dd style={{ fontSize: 18, fontWeight: 600 }}>{fmt(values[s.symbol])} {s.units}</dd>
          <dt>Component</dt><dd>{comp?.name}</dd>
          {station && <><dt>Station</dt><dd>{station.id}: {station.name}</dd></>}
          <dt>Position</dt><dd>x {s.placement.x} m · r {s.placement.r} m · θ {s.placement.theta}°</dd>
          <dt>Fleet range</dt><dd>{fmt(st?.['1%'])} – {fmt(st?.['99%'])} (1–99 %)</dd>
          <dt>Fleet mean ± σ</dt><dd>{fmt(st?.mean)} ± {fmt(st?.std)}</dd>
          {base && <><dt>Baseline R²</dt><dd>{fmt(base.r2, 4)}</dd></>}
          {sens && Object.entries(sens).map(([k, v]) => <Fragment key={k}><dt>corr. {k}</dt><dd>{fmt(v, 2)}</dd></Fragment>)}
        </dl>
        {series.length > 0 && (
          <>
            <div className="sub" style={{ marginTop: 12, marginBottom: 4 }}>This flight</div>
            <ResponsiveContainer width="100%" height={120}>
              <LineChart data={series} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                <XAxis dataKey="i" hide />
                <YAxis {...AXIS} width={48} domain={['auto', 'auto']} tickFormatter={(v) => fmt(v, 1)} />
                <Tooltip content={<Tip labelPrefix="Sample" />} />
                <ReferenceLine x={t} stroke="#efefef" strokeOpacity={0.5} />
                <Line dataKey="v" name={s.symbol} stroke="var(--series-1)" strokeWidth={1.5} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </>
        )}
      </div>
    );
  }

  if (selected.kind === 'shaft') {
    const sh = mdl.shafts.find((x) => x.id === selected.id);
    return (
      <div className="card">
        <h3>{sh.name}</h3>
        <dl className="kv">
          <dt>Connects</dt><dd>{sh.connects.map((c) => mdl.components.find((x) => x.id === c)?.name).join(' · ')}</dd>
          <dt>Speed signal</dt><dd>{sh.speed_signal}</dd>
          <dt>Speed now</dt><dd>{fmt(values[sh.speed_signal], 0)} rpm</dd>
        </dl>
      </div>
    );
  }

  const c = mdl.components.find((x) => x.id === selected.id);
  if (!c) return null;
  const sensors = mdl.signals.filter((s) => s.placement?.component === c.id);
  const fms = mdl.failure_modes.filter((f) => f.affected_components.includes(c.id));
  return (
    <div className="card">
      <h3>{c.name}</h3>
      <div className="sub">{c.type}{c.spool ? ` · ${mdl.shafts.find((s) => s.id === c.spool)?.name}` : ''}</div>
      <dl className="kv">
        {c.stations && <><dt>Stations</dt><dd>{c.stations.in} → {c.stations.out}</dd></>}
        {c.geometry.stages && <><dt>Stages</dt><dd>{c.geometry.stages}</dd></>}
        {c.geometry.blades && <><dt>Blades</dt><dd>{c.geometry.blades}</dd></>}
        <dt>Axial extent</dt><dd>{c.geometry.x_start} → {c.geometry.x_end} m</dd>
        {c.features && <><dt>Features</dt><dd>{c.features.join(', ')}</dd></>}
        {(c.health_parameters ?? []).map((p) => (
          <Fragment key={p}><dt>{p}</dt><dd>{cycleRow ? fmt(cycleRow[p], 4) : '–'}</dd></Fragment>
        ))}
        <dt>Sensors</dt><dd>{sensors.map((s) => s.symbol).join(', ') || '–'}</dd>
        {fms.length > 0 && <><dt>Failure modes</dt><dd>{fms.map((f) => `${f.id}: ${f.name}`).join('; ')}</dd></>}
      </dl>
    </div>
  );
}
