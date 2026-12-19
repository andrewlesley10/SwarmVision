import React from 'react';
import { usePolling } from '../hooks';
import { clockTime, shortHash } from '../format';

function AuditTrail({ path = '/api/audit' }) {
  const { data } = usePolling(path, 4000);
  const entries = data?.entries || [];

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
                    <span className={`actor ${entry.actor === 'Manager' ? 'actor-manager' : ''}`}>{entry.actor}</span>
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
