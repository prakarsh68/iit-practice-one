import { useState } from 'react';
import { useJSON } from './data.js';
import Overview from './views/Overview.jsx';
import Sensors from './views/Sensors.jsx';
import Prognostics from './views/Prognostics.jsx';
import Twin from './views/Twin.jsx';

const TABS = [
  ['overview', 'Overview'],
  ['sensors', 'Sensors & statistics'],
  ['rul', 'RUL & health'],
  ['twin', 'Digital twin'],
];

export default function App() {
  const [tab, setTab] = useState('overview');
  const summary = useJSON('summary.json');
  const mdl = useJSON('mdl.json');
  const ready = summary.data && mdl.data;
  const err = summary.error || mdl.error;

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          {mdl.data?.machine.name ?? 'Turbofan digital twin'}
          <small>N-CMAPSS DS02 · MDL v{mdl.data?.mdl_version ?? '–'}</small>
        </div>
        <nav className="tabs">
          {TABS.map(([id, label]) => (
            <button key={id} className={`tab ${tab === id ? 'active' : ''}`} onClick={() => setTab(id)}>{label}</button>
          ))}
        </nav>
      </header>
      <main className="content" style={tab === 'twin' ? { maxWidth: 'none' } : undefined}>
        {err && <div className="card">Could not load data: {String(err.message)}. Run the Python pipeline first.</div>}
        {!ready && !err && <div className="card">Loading…</div>}
        {ready && tab === 'overview' && <Overview summary={summary.data} mdl={mdl.data} />}
        {ready && tab === 'sensors' && <Sensors summary={summary.data} mdl={mdl.data} />}
        {ready && tab === 'rul' && <Prognostics summary={summary.data} mdl={mdl.data} />}
        {ready && tab === 'twin' && <Twin summary={summary.data} mdl={mdl.data} />}
      </main>
    </div>
  );
}
