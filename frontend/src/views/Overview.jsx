import { fmt, MODEL_LABEL } from '../data.js';

function Tile({ label, value, note }) {
  return (
    <div className="card tile">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
      {note && <div className="note">{note}</div>}
    </div>
  );
}

export default function Overview({ summary, mdl, index, ds }) {
  const m = mdl.machine;
  const best = summary.default_model;
  const t = summary.rul_models[best].test;
  const roles = (r) => mdl.signals.filter((s) => s.role === r).length;
  const fms = summary.failure_modes;
  const fc = Object.fromEntries(mdl.flight_classes.map((f) => [f.id, f]));

  return (
    <div className="grid" style={{ gap: 16 }}>
      <div className="grid g4">
        <Tile label="Samples (1 Hz)" value={`${(summary.rows / 1e6).toFixed(2)} M`}
          note={`${(summary.rows_dev / 1e6).toFixed(2)} M dev · ${(summary.rows_test / 1e6).toFixed(2)} M test`} />
        <Tile label="Engines in fleet" value={summary.units.length}
          note={`${summary.units.filter((u) => u.split === 'dev').length} development · ${summary.units.filter((u) => u.split === 'test').length} test`} />
        <Tile label="Signals described in MDL" value={mdl.signals.length}
          note={`${roles('measured')} physical · ${roles('virtual')} virtual · ${roles('operating_condition')} flight · ${roles('health_parameter')} health`} />
        <Tile label={`Test RUL error, ${MODEL_LABEL[best]}`} value={`${fmt(t.rmse_cycle, 2)} cycles`}
          note={`RMSE per cycle · ${fmt(t.rmse_sample, 2)} per sample · MAE ${fmt(t.mae_cycle, 2)}`} />
      </div>

      <div className="grid g2">
        <div className="card">
          <h3>Machine</h3>
          <div className="sub">From the MDL file</div>
          <dl className="kv">
            <dt>Type</dt><dd>{m.type}</dd>
            <dt>Model</dt><dd>{m.manufacturer_model}</dd>
            <dt>Rated thrust</dt><dd>{m.rated_thrust_lbf.toLocaleString()} lbf</dd>
            <dt>Altitude</dt><dd>{m.operating_envelope.altitude_ft.map((v) => v.toLocaleString()).join(' – ')} ft</dd>
            <dt>Mach</dt><dd>{m.operating_envelope.mach.join(' – ')}</dd>
            <dt>Sampling</dt><dd>{m.sampling_rate_hz} Hz</dd>
            <dt>Dataset file</dt><dd>{summary.source_file}</dd>
            <dt>Components</dt><dd>{mdl.components.filter((c) => !['casing', 'fairing'].includes(c.type)).map((c) => c.name).join(', ')}</dd>
            <dt>Spools</dt><dd>{mdl.shafts.map((s) => `${s.name} (${s.speed_signal})`).join(', ')}</dd>
          </dl>
          <p className="sub" style={{ marginTop: 12 }}>{m.description}</p>
        </div>
        <div className="card">
          <h3>Failure modes in {ds}</h3>
          <div className="sub">Derived from the health parameters that degrade in each engine. {mdl.degradation_model}</div>
          {fms.map((f) => (
            <div key={f.id} style={{ marginBottom: 12 }}>
              <div><span className="pill">{f.id}</span> {f.name}</div>
              <div className="sub" style={{ margin: '4px 0 0' }}>
                Units {f.units.join(', ')} · parameters {f.health_parameters.join(', ')} · expected symptoms: {f.expected_symptoms.join('; ')}
              </div>
            </div>
          ))}
        </div>
      </div>

      <div className="card">
        <h3>Fleet</h3>
        <div className="sub">t<sub>s</sub> = first cycle of abnormal degradation · EOL = number of flight cycles to failure</div>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                <th>Unit</th><th>Split</th><th className="num">Samples</th><th className="num">Flight hours</th>
                <th className="num">Cycles (EOL)</th><th className="num">t<sub>s</sub></th><th className="num">Avg flight [min]</th>
                <th>Flight class</th><th>Failure mode</th><th className="num">Test RMSE</th>
              </tr>
            </thead>
            <tbody>
              {summary.units.map((u) => {
                const pu = t.per_unit.find((p) => p.unit === u.unit);
                return (
                  <tr key={u.unit}>
                    <td>{u.unit}</td><td>{u.split}</td>
                    <td className="num">{u.samples.toLocaleString()}</td>
                    <td className="num">{fmt(u.flight_hours, 1)}</td>
                    <td className="num">{u.cycles}</td>
                    <td className="num">{u.t_s ?? '–'}</td>
                    <td className="num">{fmt(u.mean_flight_min, 1)}</td>
                    <td>{u.flight_class} · {fc[u.flight_class]?.name}</td>
                    <td>{u.failure_mode}</td>
                    <td className="num">{pu ? fmt(pu.rmse, 2) : '–'}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="card">
        <h3>All datasets, one MDL</h3>
        <div className="sub">Every N-CMAPSS file is the same engine described by the same MDL. Test RMSE in cycles: per flight cycle / per 1 Hz sample.</div>
        <div className="scroll">
          <table>
            <thead><tr><th>Dataset</th><th className="num">Engines</th><th className="num">Samples</th><th>Failure modes</th>
              {Object.keys(MODEL_LABEL).map((k) => <th key={k} className="num">{MODEL_LABEL[k]}</th>)}</tr></thead>
            <tbody>
              {index.datasets.map((d) => {
                const bestK = Object.entries(d.rmse_cycle).sort((a, b) => a[1] - b[1])[0]?.[0];
                return (
                  <tr key={d.id} style={{ background: d.id === ds ? 'var(--surface-2)' : undefined }}>
                    <td>{d.id}</td><td className="num">{d.units}</td><td className="num">{(d.rows / 1e6).toFixed(2)} M</td>
                    <td>{d.failure_modes.join(' / ')}</td>
                    {Object.keys(MODEL_LABEL).map((k) => (
                      <td key={k} className="num" style={{ fontWeight: k === bestK ? 600 : 400 }}>
                        {d.rmse_cycle[k] !== undefined ? `${fmt(d.rmse_cycle[k], 2)} / ${fmt(d.rmse_sample[k], 2)}` : '–'}
                      </td>
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="sub" style={{ marginTop: 8 }}>Bold = lowest per-cycle RMSE for that dataset.</div>
      </div>

      {(summary.mdl_coverage.in_mdl_not_in_file.length > 0 || summary.mdl_coverage.in_file_not_in_mdl.length > 0) && (
        <div className="card">
          <h3>MDL ↔ data consistency</h3>
          <div className="sub">Signals that appear in only one of the two</div>
          <div>In MDL, missing in file: {summary.mdl_coverage.in_mdl_not_in_file.join(', ') || 'none'}</div>
          <div>In file, missing in MDL: {summary.mdl_coverage.in_file_not_in_mdl.join(', ') || 'none'}</div>
        </div>
      )}
    </div>
  );
}
