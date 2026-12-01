import { fmt } from '../data.js';

export const AXIS = { stroke: '#474747', tick: { fill: '#9c9c9c', fontSize: 11 }, tickLine: false };
export const GRID = { stroke: '#303030', strokeDasharray: '0', vertical: false };

export function Tip({ active, payload, label, labelPrefix = 'Cycle', units = {} }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="tooltip">
      <div className="t">{labelPrefix} {label}</div>
      {payload.filter((p) => p.value !== null && !Array.isArray(p.value)).map((p) => (
        <div key={p.dataKey} style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <span className="dot" style={{ background: p.color }} />
          <span style={{ color: '#9c9c9c' }}>{p.name}</span>
          <span style={{ marginLeft: 'auto', fontVariantNumeric: 'tabular-nums' }}>{fmt(p.value)} {units[p.dataKey] ?? ''}</span>
        </div>
      ))}
    </div>
  );
}

/** Diverging blue - gray - red for values in [-1, 1]. */
export function diverging(v) {
  const neg = [0x33, 0x8c, 0xed];
  const mid = [0x38, 0x38, 0x38];
  const pos = [0xeb, 0x62, 0x63];
  const t = Math.max(-1, Math.min(1, v ?? 0));
  const end = t < 0 ? neg : pos;
  const a = Math.abs(t);
  const c = mid.map((m, i) => Math.round(m + (end[i] - m) * a));
  return `rgb(${c.join(',')})`;
}
