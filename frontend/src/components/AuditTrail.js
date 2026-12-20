import React, { useState } from 'react';
import { usePolling } from '../hooks';
import { clockTime, shortHash } from '../format';

function AuditTrail({ path = '/api/audit' }) {
  const { data } = usePolling(path, 4000);
  const all = data?.entries || [];
  const heartbeats = all.filter((entry) => entry.function === 'heartbeat').length;
  const [showHeartbeats, setShowHeartbeats] = useState(false);
  // Swarm nodes send a heartbeat every few seconds while training; hide them unless asked.
  const entries = showHeartbeats ? all : all.filter((entry) => entry.function !== 'heartbeat');

  return (
    <section className="card">
      <div className="card-head">
        <h2>On-chain audit trail</h2>
        <span className="muted">{entries.length ? `${entries.length} transactions` : ''}</span>
      </div>
      <p className="muted">
        Every transaction sent to the contract, read back from the chain. Weights are stored on IPFS; the chain
        holds only their hash.
      </p>
      {heartbeats > 0 && (
        <label className="check">
          <input type="checkbox" checked={showHeartbeats} onChange={(event) => setShowHeartbeats(event.target.checked)} />
          Show {heartbeats} heartbeats (a training hospital telling the contract it is still there)
        </label>
      )}
      {data?.error && <p className="note note-warn">{data.error}</p>}
      {entries.length ? (
        <div className="table-scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Block</th>
                <th>Time</th>
                <th>Sender</th>
                <th>Function</th>
                <th>Detail</th>
                <th>Events</th>
                <th>Transaction</th>
              </tr>
            </thead>
            <tbody>
              {entries.map((entry) => (
                <tr key={entry.tx}>
                  <td>{entry.block}</td>
                  <td>{clockTime(entry.time)}</td>
                  <td>
                    <span className={`actor ${['Manager', 'Deployer'].includes(entry.actor) ? 'actor-manager' : ''}`}>{entry.actor}</span>
                  </td>
                  <td className="mono">{entry.function}</td>
                  <td className="mono detail" title={entry.detail || ''}>
                    {entry.detail || '–'}
                  </td>
                  <td>
                    {entry.events.map((name, index) => (
                      <span key={index} className="event">
                        {name}
                      </span>
                    ))}
                  </td>
                  <td className="mono" title={entry.tx}>
                    {shortHash(entry.tx)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty">Transactions appear here once the network is initialised.</p>
      )}
    </section>
  );
}

export default AuditTrail;
