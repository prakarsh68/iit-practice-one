import { useEffect, useMemo, useState } from 'react';
import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { useJSON, rows, fmt, MODEL_LABEL } from '../data.js';
import { AXIS, GRID, Tip } from '../components/ChartBits.jsx';

export function statusOf(rul) {
  if (rul === undefined || rul === null) return null;
  if (rul > 30) return { key: 'good', label: 'Healthy', icon: '●' };
  if (rul > 15) return { key: 'warning', label: 'Plan maintenance', icon: '▲' };
  if (rul > 5) return { key: 'serious', label: 'Maintenance due', icon: '▲' };
  return { key: 'critical', label: 'Critical', icon: '■' };
}

export function Status({ rul }) {
  const s = statusOf(rul);
  if (!s) return null;
  return <span className="pill" style={{ borderColor: `var(--${s.key})` }}><span style={{ color: `var(--${s.key})` }}>{s.icon}</span>{s.label}</span>;
}

const THETA_COLORS = ['var(--series-1)', 'var(--series-2)', 'var(--series-3)'];

export default function Prognostics({ summary, ds }) {
  const models = Object.keys(summary.rul_models);
  const [model, setModel] = useState(summary.default_model);
  const [unit, setUnit] = useState(summary.units.find((u) => u.split === 'test')?.unit ?? summary.units[0].unit);
  const f = useJSON(`ds/${ds}/units/${unit}.json`);
  const P = `RUL_${model}`;
  const data = useMemo(() => rows(f.data).map((d) => ({
    ...d, pred: d[P], lo: d[`${P}_lo`], hi: d[`${P}_hi`], band: [d[`${P}_lo`], d[`${P}_hi`]],
    HI_model: d[P] / (d.cycle + d[P]),
  })), [f.data, P]);
  const [cycle, setCycle] = useState(1);
  useEffect(() => { if (data.length) setCycle(data[data.length - 1].cycle); }, [f.data]); // eslint-disable-line
  const cur = data.find((d) => d.cycle === cycle);
  const uinfo = summary.units.find((u) => u.unit === unit);
  const m = summary.rul_models[model];
  const fm = summary.failure_modes.find((x) => x.units.includes(unit));
  const theta = (fm?.health_parameters ?? []).slice(0, 3);
  const training = summary.rul_models.cnn?.training;
  const unitBars = [
    ...(summary.rul_models.gbm.cv_dev_louo ?? []).map((d) => ({ name: `U${d.unit} cv`, rmse: d.rmse })),
    ...m.test.per_unit.map((d) => ({ name: `U${d.unit} test`, rmse: d.rmse })),
  ];

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="controls">
        <label>Model
          <select value={model} onChange={(e) => setModel(e.target.value)}>
            {models.map((k) => <option key={k} value={k}>{MODEL_LABEL[k]}</option>)}
          </select>
        </label>
        <label>Unit
          <select value={unit} onChange={(e) => setUnit(+e.target.value)}>
            {summary.units.map((u) => <option key={u.unit} value={u.unit}>Unit {u.unit} ({u.split})</option>)}
          </select>
        </label>
        <label>Current cycle
          <input type="range" min={1} max={data.length || 1} value={cycle} onChange={(e) => setCycle(+e.target.value)} />
          <span style={{ color: 'var(--text-primary)', fontVariantNumeric: 'tabular-nums' }}>{cycle}</span>
        </label>
        {fm && <span className="pill">{fm.id} · {fm.name}</span>}
      </div>

      <div className="grid g4">
        <div className="card tile"><div className="label">Predicted RUL at cycle {cycle}</div>
          <div className="value">{cur ? `${fmt(cur.pred, 1)} cycles` : '–'}</div>
          <div className="note">80 % interval {cur ? `${fmt(cur.lo, 1)} – ${fmt(cur.hi, 1)}` : '–'}</div></div>
        <div className="card tile"><div className="label">True RUL</div>
          <div className="value">{cur ? `${cur.RUL} cycles` : '–'}</div>
          <div className="note">error {cur ? fmt(cur.RUL - cur.pred, 1) : '–'} (positive = early)</div></div>
        <div className="card tile"><div className="label">Health index (predicted)</div>
          <div className="value">{cur ? fmt(cur.HI_model * 100, 1) + ' %' : '–'}</div>
          <div className="note">true {cur ? fmt(cur.HI_true * 100, 1) + ' %' : '–'} · {cur?.hs === 0 ? 'abnormal' : 'normal'} degradation</div></div>
        <div className="card tile"><div className="label">Status</div>
          <div className="value" style={{ fontSize: 18, marginTop: 10 }}><Status rul={cur?.pred} /></div>
          <div className="note">Thresholds: 30 / 15 / 5 cycles</div></div>
      </div>

      <div className="grid g2">
        <div className="card">
          <h3>Remaining useful life: Unit {unit}, {MODEL_LABEL[model]}</h3>
          <div className="sub">Prediction with conformal 80 % interval; true RUL = EOL − cycle</div>
          <ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
              <CartesianGrid {...GRID} />
              <XAxis dataKey="cycle" {...AXIS} />
              <YAxis {...AXIS} width={40} />
              <Tooltip content={<Tip units={{ RUL: 'cycles', pred: 'cycles' }} />} />
              <Area dataKey="band" name="80 % interval" fill="var(--series-1)" fillOpacity={0.15} stroke="none" isAnimationActive={false} />
              <Line dataKey="RUL" name="True RUL" stroke="#9c9c9c" strokeDasharray="5 4" strokeWidth={2} dot={false} isAnimationActive={false} />
              <Line dataKey="pred" name="Predicted RUL" stroke="var(--series-1)" strokeWidth={2} dot={false} isAnimationActive={false} />
              <ReferenceLine x={cycle} stroke="#efefef" strokeOpacity={0.4} />
              {uinfo?.t_s && <ReferenceLine x={uinfo.t_s} stroke="#9c9c9c" strokeDasharray="2 4" label={{ value: 't_s', fill: '#9c9c9c', fontSize: 11, position: 'top' }} />}
            </ComposedChart>
          </ResponsiveContainer>
          <div className="legend-row">
            <span><span className="dot" style={{ background: 'var(--series-1)' }} /> Predicted</span>
            <span><span className="dot" style={{ background: '#9c9c9c' }} /> True (dashed)</span>
            <span><span className="dot" style={{ background: 'var(--series-1)', opacity: 0.3 }} /> 80 % interval</span>
          </div>
        </div>

        <div className="card">
          <h3>Ground-truth degradation (θ)</h3>
          <div className="sub">Health parameters imposed by the simulator; hidden from all RUL models</div>
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={data} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
              <CartesianGrid {...GRID} />
              <XAxis dataKey="cycle" {...AXIS} />
              <YAxis {...AXIS} width={56} tickFormatter={(v) => fmt(v, 3)} />
              <Tooltip content={<Tip />} />
              <ReferenceLine y={0} stroke="#474747" />
              <ReferenceLine x={cycle} stroke="#efefef" strokeOpacity={0.4} />
              {theta.map((t, i) => <Line key={t} dataKey={t} name={t} stroke={THETA_COLORS[i]} strokeWidth={2} dot={false} isAnimationActive={false} />)}
            </LineChart>
          </ResponsiveContainer>
          <div className="legend-row">
            {theta.map((t, i) => <span key={t}><span className="dot" style={{ background: THETA_COLORS[i] }} /> {t}</span>)}
            {(fm?.health_parameters.length ?? 0) > 3 && <span>+ {fm.health_parameters.length - 3} more (see Overview)</span>}
          </div>
        </div>
      </div>

      <div className="card">
        <h3>Model comparison (unseen test engines)</h3>
        <div className="sub">RMSE per cycle weights every flight equally; per sample weights by flight length (the paper's metric). NASA score penalises late predictions more than early ones.</div>
        <div className="scroll">
          <table>
            <thead><tr><th>Model</th><th>Description</th><th className="num">RMSE / cycle</th><th className="num">RMSE / sample</th>
              <th className="num">MAE</th><th className="num">NASA score / sample</th><th className="num">80 % coverage</th></tr></thead>
            <tbody>
              {models.map((k) => {
                const t = summary.rul_models[k].test;
                return (
                  <tr key={k} className="clickable" onClick={() => setModel(k)} style={{ background: k === model ? 'var(--surface-2)' : undefined }}>
                    <td>{MODEL_LABEL[k]}</td><td style={{ whiteSpace: 'normal', color: 'var(--text-secondary)' }}>{summary.rul_models[k].description}</td>
                    <td className="num">{fmt(t.rmse_cycle, 2)}</td><td className="num">{fmt(t.rmse_sample, 2)}</td>
                    <td className="num">{fmt(t.mae_cycle, 2)}</td><td className="num">{fmt(t.nasa_score_sample_mean, 3)}</td>
                    <td className="num">{fmt(t.interval_coverage_80 * 100, 1)} %</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid g2">
        <div className="card">
          <h3>RMSE per engine, {MODEL_LABEL[model]}</h3>
          <div className="sub">"cv" = GBM leave-one-unit-out on development engines · "test" = selected model on test engines</div>
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={unitBars} margin={{ top: 8, right: 8, bottom: 4, left: 0 }} barCategoryGap={6}>
              <CartesianGrid {...GRID} />
              <XAxis dataKey="name" {...AXIS} interval={0} fontSize={10} angle={-40} textAnchor="end" height={48} />
              <YAxis {...AXIS} width={32} />
              <Tooltip content={<Tip labelPrefix="" units={{ rmse: 'cycles' }} />} cursor={{ fill: 'rgba(255,255,255,0.05)' }} />
              <Bar dataKey="rmse" name="RMSE" fill="var(--series-1)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        {training ? (
          <div className="card">
            <h3>CNN training (hold-out engine {training.holdout_unit})</h3>
            <div className="sub">
              {training.config.channels.length} raw channels, {training.config.window_seconds} s windows at {1 / training.config.downsample} Hz,
              {' '}{training.config.train_windows.toLocaleString()} windows. Best epoch {training.best_epoch}; final model = {training.n_seeds} seeds.
            </div>
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={training.history} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
                <CartesianGrid {...GRID} />
                <XAxis dataKey="epoch" {...AXIS} />
                <YAxis {...AXIS} width={32} />
                <Tooltip content={<Tip labelPrefix="Epoch" units={{ train_rmse: 'cycles', val_rmse: 'cycles' }} />} />
                <ReferenceLine x={training.best_epoch} stroke="#9c9c9c" strokeDasharray="4 4" />
                <Line dataKey="train_rmse" name="Train RMSE" stroke="var(--series-1)" strokeWidth={2} dot={false} isAnimationActive={false} />
                <Line dataKey="val_rmse" name="Hold-out RMSE" stroke="var(--series-2)" strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
            <div className="legend-row">
              <span><span className="dot" style={{ background: 'var(--series-1)' }} /> Train RMSE</span>
              <span><span className="dot" style={{ background: 'var(--series-2)' }} /> Hold-out RMSE</span>
            </div>
          </div>
        ) : <div className="card"><h3>CNN</h3><div className="sub">CNN not trained for this dataset.</div></div>}
      </div>

      <div className="card">
        <h3>What drives the GBM prediction</h3>
        <div className="sub">Permutation importance on test units (increase in RMSE when the feature is shuffled). e_* = smoothed residual, r_* = this cycle's residual.</div>
        <ResponsiveContainer width="100%" height={340}>
          <BarChart layout="vertical" data={summary.feature_importance.slice(0, 12)} margin={{ top: 4, right: 16, bottom: 4, left: 8 }} barCategoryGap={4}>
            <CartesianGrid {...GRID} horizontal={false} vertical />
            <XAxis type="number" {...AXIS} />
            <YAxis type="category" dataKey="feature" {...AXIS} width={90} interval={0} />
            <Tooltip content={<Tip labelPrefix="" units={{ importance: 'cycles' }} />} cursor={{ fill: 'rgba(255,255,255,0.05)' }} />
            <Bar dataKey="importance" name="Δ RMSE" fill="var(--series-1)" radius={[0, 4, 4, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
