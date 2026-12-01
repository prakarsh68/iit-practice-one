import { useEffect, useMemo, useState } from 'react';
import {
  Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { useJSON, rows, fmt } from '../data.js';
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

export default function Prognostics({ summary, mdl }) {
  const units = summary.units.map((u) => u.unit);
  const [unit, setUnit] = useState(summary.units.find((u) => u.split === 'test')?.unit ?? units[0]);
  const f = useJSON(`units/${unit}.json`);
  const data = useMemo(() => rows(f.data).map((d) => ({ ...d, band: [d.RUL_lo, d.RUL_hi] })), [f.data]);
  const [cycle, setCycle] = useState(1);
  useEffect(() => { if (data.length) setCycle(data[data.length - 1].cycle); }, [data]);
  const cur = data.find((d) => d.cycle === cycle);
  const uinfo = summary.units.find((u) => u.unit === unit);
  const m = summary.rul_metrics;
  const fm = mdl.failure_modes.find((x) => x.units.includes(unit));
  const theta = fm?.health_parameters ?? ['HPT_eff_mod'];
  const thetaColors = ['var(--series-1)', 'var(--series-2)', 'var(--series-3)'];

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="controls">
        <label>Unit
          <select value={unit} onChange={(e) => setUnit(+e.target.value)}>
            {summary.units.map((u) => <option key={u.unit} value={u.unit}>Unit {u.unit} ({u.split})</option>)}
          </select>
        </label>
        <label>Current cycle
          <input type="range" min={1} max={data.length || 1} value={cycle} onChange={(e) => setCycle(+e.target.value)} />
          <span style={{ color: 'var(--text-primary)', fontVariantNumeric: 'tabular-nums' }}>{cycle}</span>
        </label>
        {uinfo && <span className="pill">{uinfo.failure_mode} · {fm?.name}</span>}
      </div>

      <div className="grid g4">
        <div className="card tile"><div className="label">Predicted RUL at cycle {cycle}</div>
          <div className="value">{cur ? `${fmt(cur.RUL_pred, 1)} cycles` : '–'}</div>
          <div className="note">80 % interval {cur ? `${fmt(cur.RUL_lo, 1)} – ${fmt(cur.RUL_hi, 1)}` : '–'}</div></div>
        <div className="card tile"><div className="label">True RUL</div>
          <div className="value">{cur ? `${cur.RUL} cycles` : '–'}</div>
          <div className="note">error {cur ? fmt(cur.RUL - cur.RUL_pred, 1) : '–'} (positive = early)</div></div>
        <div className="card tile"><div className="label">Health index (predicted)</div>
          <div className="value">{cur ? fmt(cur.HI_pred * 100, 1) + ' %' : '–'}</div>
          <div className="note">true {cur ? fmt(cur.HI_true * 100, 1) + ' %' : '–'} · state {cur?.hs === 0 ? 'abnormal' : 'normal'} degradation</div></div>
        <div className="card tile"><div className="label">Status</div>
          <div className="value" style={{ fontSize: 18, marginTop: 10 }}><Status rul={cur?.RUL_pred} /></div>
          <div className="note">Thresholds: 30 / 15 / 5 cycles</div></div>
      </div>

      <div className="grid g2">
        <div className="card">
          <h3>Remaining useful life: Unit {unit}</h3>
          <div className="sub">Prediction with conformal 80 % interval; true RUL = EOL − cycle</div>
          <ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={data} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
              <CartesianGrid {...GRID} />
              <XAxis dataKey="cycle" {...AXIS} />
              <YAxis {...AXIS} width={40} />
              <Tooltip content={<Tip units={{ RUL: 'cycles', RUL_pred: 'cycles' }} />} />
              <Area dataKey="band" name="80 % interval" fill="var(--series-1)" fillOpacity={0.15} stroke="none" isAnimationActive={false} />
              <Line dataKey="RUL" name="True RUL" stroke="#9c9c9c" strokeDasharray="5 4" strokeWidth={2} dot={false} isAnimationActive={false} />
              <Line dataKey="RUL_pred" name="Predicted RUL" stroke="var(--series-1)" strokeWidth={2} dot={false} isAnimationActive={false} />
              <ReferenceLine x={cycle} stroke="#efefef" strokeOpacity={0.4} />
              {uinfo?.t_s && <ReferenceLine x={uinfo.t_s} stroke="#9c9c9c" strokeDasharray="2 4" label={{ value: 't_s', fill: '#9c9c9c', fontSize: 11, position: 'top' }} />}
            </ComposedChart>
          </ResponsiveContainer>
          <div className="legend-row">
            <span><span className="dot" style={{ background: 'var(--series-1)' }} /> Predicted (median)</span>
            <span><span className="dot" style={{ background: '#9c9c9c' }} /> True (dashed)</span>
            <span><span className="dot" style={{ background: 'var(--series-1)', opacity: 0.3 }} /> 80 % interval</span>
          </div>
        </div>

        <div className="card">
          <h3>Ground-truth degradation (θ)</h3>
          <div className="sub">Health parameters imposed by the simulator; hidden from the RUL model</div>
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={data} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
              <CartesianGrid {...GRID} />
              <XAxis dataKey="cycle" {...AXIS} />
              <YAxis {...AXIS} width={56} tickFormatter={(v) => fmt(v, 3)} />
              <Tooltip content={<Tip />} />
              <ReferenceLine y={0} stroke="#474747" />
              <ReferenceLine x={cycle} stroke="#efefef" strokeOpacity={0.4} />
              {theta.map((t, i) => <Line key={t} dataKey={t} name={t} stroke={thetaColors[i]} strokeWidth={2} dot={false} isAnimationActive={false} />)}
            </LineChart>
          </ResponsiveContainer>
          <div className="legend-row">{theta.map((t, i) => <span key={t}><span className="dot" style={{ background: thetaColors[i] }} /> {t}</span>)}</div>
        </div>
      </div>

      <div className="grid g2">
        <div className="card">
          <h3>Model performance</h3>
          <div className="sub">{m.model}. Trained on dev units only; evaluated on unseen test units 11, 14, 15.</div>
          <dl className="kv">
            <dt>Test RMSE (per cycle)</dt><dd>{fmt(m.test.rmse_cycle, 2)} cycles</dd>
            <dt>Test RMSE (per sample, paper metric)</dt><dd>{fmt(m.test.rmse_sample, 2)} cycles</dd>
            <dt>Test MAE</dt><dd>{fmt(m.test.mae_cycle, 2)} cycles</dd>
            <dt>NASA score (mean per sample)</dt><dd>{fmt(m.test.nasa_score_sample_mean, 3)}</dd>
            <dt>NASA score (sum over cycles)</dt><dd>{fmt(m.test.nasa_score_cycle_sum, 4)}</dd>
            <dt>80 % interval coverage</dt><dd>{fmt(m.test.interval_coverage_80 * 100, 1)} %</dd>
            <dt>Dev leave-one-unit-out RMSE</dt><dd>{fmt(m.cv_dev_rmse_mean, 2)} cycles</dd>
          </dl>
          <div className="sub" style={{ marginTop: 12 }}>RMSE per engine</div>
          <ResponsiveContainer width="100%" height={180}>
            <BarChart data={[...m.cv_dev_louo.map((d) => ({ ...d, name: `U${d.unit} cv` })), ...m.test.per_unit.map((d) => ({ ...d, name: `U${d.unit} test` }))]} margin={{ top: 8, right: 8, bottom: 4, left: 0 }} barCategoryGap={6}>
              <CartesianGrid {...GRID} />
              <XAxis dataKey="name" {...AXIS} interval={0} fontSize={10} />
              <YAxis {...AXIS} width={32} />
              <Tooltip content={<Tip labelPrefix="" units={{ rmse: 'cycles' }} />} cursor={{ fill: 'rgba(255,255,255,0.05)' }} />
              <Bar dataKey="rmse" name="RMSE" fill="var(--series-1)" radius={[4, 4, 0, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="card">
          <h3>What drives the prediction</h3>
          <div className="sub">Permutation importance on test units (increase in RMSE when the feature is shuffled). e_* = smoothed residual, r_* = this cycle's residual.</div>
          <ResponsiveContainer width="100%" height={380}>
            <BarChart layout="vertical" data={summary.feature_importance.slice(0, 14)} margin={{ top: 4, right: 16, bottom: 4, left: 8 }} barCategoryGap={4}>
              <CartesianGrid {...GRID} horizontal={false} vertical />
              <XAxis type="number" {...AXIS} />
              <YAxis type="category" dataKey="feature" {...AXIS} width={90} interval={0} />
              <Tooltip content={<Tip labelPrefix="" units={{ importance: 'cycles' }} />} cursor={{ fill: 'rgba(255,255,255,0.05)' }} />
              <Bar dataKey="importance" name="Δ RMSE" fill="var(--series-1)" radius={[0, 4, 4, 0]} isAnimationActive={false} />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  );
}
