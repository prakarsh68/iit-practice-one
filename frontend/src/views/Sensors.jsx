import { useMemo, useState } from 'react';
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useJSON, rows, fmt, ROLE_LABEL } from '../data.js';
import { AXIS, GRID, Tip, diverging } from '../components/ChartBits.jsx';

export default function Sensors({ summary, mdl, ds }) {
  const units = summary.units.map((u) => u.unit);
  const [unit, setUnit] = useState(units[0]);
  const sigs = mdl.signals.filter((s) => summary.signal_stats[s.symbol]);
  const [sym, setSym] = useState('T48');
  const [hover, setHover] = useState(null);
  const unitFile = useJSON(`ds/${ds}/units/${unit}.json`);
  const data = useMemo(() => rows(unitFile.data), [unitFile.data]);
  const meta = mdl.signals.find((s) => s.symbol === sym);
  const uinfo = summary.units.find((u) => u.unit === unit);
  const hasResidual = data.length && data[0][`r_${sym}`] !== undefined;
  const corr = summary.correlation;

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="card">
        <h3>Signal trend over the engine's life</h3>
        <div className="sub">Mean of each flight cycle. Raw means depend on the route flown; the residual removes flight-condition effects and shows degradation.</div>
        <div className="controls">
          <label>Unit
            <select value={unit} onChange={(e) => setUnit(+e.target.value)}>
              {units.map((u) => <option key={u} value={u}>Unit {u}</option>)}
            </select>
          </label>
          <label>Signal
            <select value={sym} onChange={(e) => setSym(e.target.value)}>
              {Object.entries(ROLE_LABEL).map(([role, label]) => {
                const opts = sigs.filter((s) => s.role === role);
                return opts.length ? (
                  <optgroup key={role} label={label}>
                    {opts.map((s) => <option key={s.symbol} value={s.symbol}>{s.symbol} – {s.description}</option>)}
                  </optgroup>
                ) : null;
              })}
            </select>
          </label>
          {meta && <span className="pill">{ROLE_LABEL[meta.role]} · {meta.units}</span>}
        </div>
        <div className="grid g2">
          <div>
            <div className="sub">{sym} cycle mean [{meta?.units}]</div>
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={data} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
                <CartesianGrid {...GRID} />
                <XAxis dataKey="cycle" {...AXIS} />
                <YAxis {...AXIS} domain={['auto', 'auto']} width={64} tickFormatter={(v) => fmt(v, 2)} />
                <Tooltip content={<Tip units={{ [sym]: meta?.units }} />} />
                {uinfo?.t_s && <ReferenceLine x={uinfo.t_s} stroke="#9c9c9c" strokeDasharray="4 4" label={{ value: 't_s', fill: '#9c9c9c', fontSize: 11, position: 'top' }} />}
                <Line dataKey={sym} name={sym} stroke="var(--series-1)" strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
          <div>
            <div className="sub">{hasResidual ? `${sym} residual vs. healthy baseline [σ]` : 'Residual available for physical sensors only'}</div>
            {hasResidual && (
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={data} margin={{ top: 8, right: 16, bottom: 4, left: 0 }}>
                  <CartesianGrid {...GRID} />
                  <XAxis dataKey="cycle" {...AXIS} />
                  <YAxis {...AXIS} width={48} tickFormatter={(v) => fmt(v, 1)} />
                  <Tooltip content={<Tip units={{ [`r_${sym}`]: 'σ', [`e_${sym}`]: 'σ' }} />} />
                  <ReferenceLine y={0} stroke="#474747" />
                  {uinfo?.t_s && <ReferenceLine x={uinfo.t_s} stroke="#9c9c9c" strokeDasharray="4 4" />}
                  <Line dataKey={`r_${sym}`} name="per cycle" stroke="var(--series-1)" strokeOpacity={0.45} strokeWidth={1.5} dot={false} isAnimationActive={false} />
                  <Line dataKey={`e_${sym}`} name="smoothed" stroke="var(--series-2)" strokeWidth={2} dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      <div className="grid g2">
        <div className="card">
          <h3>Signal statistics</h3>
          <div className="sub">All {summary.rows.toLocaleString()} samples, dev + test</div>
          <div className="scroll">
            <table>
              <thead><tr><th>Symbol</th><th>Description</th><th>Role</th><th>Units</th><th className="num">Mean</th><th className="num">Std</th><th className="num">Min</th><th className="num">Median</th><th className="num">Max</th></tr></thead>
              <tbody>
                {sigs.map((s) => {
                  const st = summary.signal_stats[s.symbol];
                  return (
                    <tr key={s.symbol} onClick={() => setSym(s.symbol)} style={{ cursor: 'pointer', background: s.symbol === sym ? 'var(--surface-2)' : undefined }}>
                      <td>{s.symbol}</td><td>{s.description}</td><td>{ROLE_LABEL[s.role]}</td><td>{s.units}</td>
                      <td className="num">{fmt(st.mean)}</td><td className="num">{fmt(st.std)}</td>
                      <td className="num">{fmt(st.min)}</td><td className="num">{fmt(st['50%'])}</td><td className="num">{fmt(st.max)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h3>Correlation matrix</h3>
          <div className="sub">Pearson r, flight conditions + physical sensors (300k random samples). {hover ? `${hover.a} × ${hover.b}: r = ${fmt(hover.v, 3)}` : 'Hover a cell.'}</div>
          <div style={{ overflowX: 'auto' }}>
            <svg viewBox={`0 0 ${40 + corr.cols.length * 22} ${40 + corr.cols.length * 22}`} style={{ width: '100%', maxWidth: 520 }} onMouseLeave={() => setHover(null)}>
              {corr.cols.map((c, i) => (
                <g key={c}>
                  <text x={38} y={44 + i * 22 + 11} fill="#9c9c9c" fontSize="9" textAnchor="end" dominantBaseline="middle">{c}</text>
                  <text x={40 + i * 22 + 11} y={36} fill="#9c9c9c" fontSize="9" textAnchor="start" transform={`rotate(-60 ${40 + i * 22 + 11} 36)`}>{c}</text>
                  {corr.matrix[i].map((v, j) => (
                    <rect key={j} x={40 + j * 22} y={42 + i * 22} width={20} height={20} rx={2} fill={diverging(v)}
                      stroke={hover && hover.i === i && hover.j === j ? '#efefef' : 'none'}
                      onMouseEnter={() => setHover({ i, j, a: c, b: corr.cols[j], v })} />
                  ))}
                </g>
              ))}
            </svg>
          </div>
          <div className="legend-row"><span><span className="dot" style={{ background: diverging(-1) }} /> r = −1</span><span><span className="dot" style={{ background: diverging(0) }} /> 0</span><span><span className="dot" style={{ background: diverging(1) }} /> +1</span></div>
        </div>
      </div>

      <div className="card">
        <h3>Healthy-baseline model and degradation sensitivity</h3>
        <div className="sub">Each sensor is modelled as f(alt, Mach, TRA, T2) on the first {summary.baseline.healthy_cycles} flights of the development engines. The sensitivity columns give the correlation between the smoothed residual and the true degradation parameter.</div>
        <div className="scroll">
          <table>
            <thead><tr><th>Sensor</th><th className="num">Baseline R²</th><th className="num">Residual σ</th>
              {Object.keys(Object.values(summary.sensitivity)[0] ?? {}).map((p) => <th key={p} className="num">corr. {p}</th>)}</tr></thead>
            <tbody>
              {Object.entries(summary.baseline.per_sensor).map(([s, b]) => (
                <tr key={s}>
                  <td>{s}</td><td className="num">{fmt(b.r2, 4)}</td><td className="num">{fmt(b.res_std)}</td>
                  {Object.values(summary.sensitivity[s]).map((v, i) => (
                    <td key={i} className="num"><span className="dot" style={{ background: diverging(v), marginRight: 6 }} />{fmt(v, 2)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
