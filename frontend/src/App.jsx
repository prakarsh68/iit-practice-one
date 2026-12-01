import { useEffect, useState } from 'react';
import { useJSON } from './data.js';
import Overview from './views/Overview.jsx';
import Sensors from './views/Sensors.jsx';
import Prognostics from './views/Prognostics.jsx';
import Twin from './views/Twin.jsx';
import Fleet from './views/Fleet.jsx';

const TABS = [
  ['overview', 'Overview'],
  ['sensors', 'Sensors & statistics'],
  ['rul', 'RUL & health'],
  ['fleet', 'Fleet twin'],
  ['twin', 'Engine twin'],
];

export default function App() {
  const [tab, setTab] = useState('overview');
  const index = useJSON('datasets.json');
  const mdl = useJSON('mdl.json');
  const [ds, setDs] = useState(null);
  const [focusUnit, setFocusUnit] = useState(null);
  useEffect(() => {
    if (!ds && index.data?.datasets.length) {
      const ids = index.data.datasets.map((d) => d.id);
      setDs(ids.includes('DS02') ? 'DS02' : ids[0]);
    }
  }, [index.data, ds]);
  useEffect(() => { setFocusUnit(null); }, [ds]);
  const summary = useJSON(ds ? `ds/${ds}/summary.json` : null);
  const ready = summary.data && mdl.data && index.data && summary.data.dataset === ds;
  const err = summary.error || mdl.error || index.error;
  const props = { summary: summary.data, mdl: mdl.data, index: index.data, ds };
  const openTwin = (u) => { setFocusUnit(u); setTab('twin'); };

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          {mdl.data?.machine.name ?? 'Turbofan digital twin'}
          <small>N-CMAPSS · MDL v{mdl.data?.mdl_version ?? '–'}</small>
        </div>
        <label className="ds-select">Dataset
          <select value={ds ?? ''} onChange={(e) => setDs(e.target.value)}>
            {index.data?.datasets.map((d) => (
              <option key={d.id} value={d.id}>{d.id} · {d.units} engines · {d.failure_modes.join(' / ')}</option>
            ))}
          </select>
        </label>
        <nav className="tabs">
          {TABS.map(([id, label]) => (
            <button key={id} className={`tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>{label}</button>
          ))}
        </nav>
      </header>
      <main className="content" style={['twin', 'fleet'].includes(tab) ? { maxWidth: 'none' } : undefined}>
        {err && <div className="card">Could not load data: {String(err.message)}. Run the Python pipeline first.</div>}
        {!ready && !err && <div className="card">Loading…</div>}
        {ready && tab === 'overview' && <Overview {...props} />}
        {ready && tab === 'sensors' && <Sensors key={ds} {...props} />}
        {ready && tab === 'rul' && <Prognostics key={ds} {...props} />}
        {ready && tab === 'fleet' && <Fleet key={ds} {...props} onOpenTwin={openTwin} />}
        {ready && tab === 'twin' && <Twin key={`${ds}-${focusUnit}`} {...props} initialUnit={focusUnit} />}
      </main>
    </div>
  );
}
