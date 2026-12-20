import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useLogs } from '../hooks';
import { clockTime } from '../format';

const MANAGER_SOURCES = [
  { id: 'collaborator', label: 'Hospitals' },
  { id: 'manager', label: 'Coordinator' },
  { id: 'setup', label: 'Network setup' },
];

// Swarm mode has one log per hospital node and no coordinator.
const swarmSources = (state) => [
  ...state.hospitals.map((hospital) => ({ id: `node-${hospital.name}`, label: hospital.name })),
  { id: 'setup', label: 'Network setup' },
];

function LogsPanel({ basePath = '/api/logs', state }) {
  const swarm = state?.mode === 'swarm';
  const SOURCES = useMemo(() => (swarm ? swarmSources(state) : MANAGER_SOURCES), [swarm, state?.hospitals.length]); // eslint-disable-line react-hooks/exhaustive-deps
  const [chosen, setSource] = useState(null);
  const source = SOURCES.some((item) => item.id === chosen) ? chosen : SOURCES[0].id;
  const [showChain, setShowChain] = useState(false);
  const [follow, setFollow] = useState(true);
  const [query, setQuery] = useState('');
  const lines = useLogs(source, basePath);
  const windowRef = useRef(null);

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return lines.filter(
      (line) =>
        (showChain || line.kind !== 'chain') && (!needle || line.text.toLowerCase().includes(needle))
    );
  }, [lines, showChain, query]);

  useEffect(() => {
    if (follow && windowRef.current) {
      windowRef.current.scrollTop = windowRef.current.scrollHeight;
    }
  }, [visible, follow]);

  // Scrolling up pauses following; returning to the bottom resumes it.
  const onScroll = () => {
    const element = windowRef.current;
    const atBottom = element.scrollHeight - element.scrollTop - element.clientHeight < 24;
    if (atBottom !== follow) setFollow(atBottom);
  };

  const hidden = lines.length - visible.length;

  return (
    <section className="card">
      <div className="card-head">
        <h2>Logs</h2>
        <div className="segmented" role="tablist" aria-label="Log source">
          {SOURCES.map((item) => (
            <button
              key={item.id}
              role="tab"
              aria-selected={source === item.id}
              className={source === item.id ? 'active' : ''}
              onClick={() => setSource(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
      </div>
      <div className="log-tools">
        <input
          type="search"
          placeholder="Filter lines"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label="Filter log lines"
        />
        <label className="check">
          <input type="checkbox" checked={showChain} onChange={(event) => setShowChain(event.target.checked)} />
          Show transactions
        </label>
        <label className="check">
          <input type="checkbox" checked={follow} onChange={(event) => setFollow(event.target.checked)} />
          Follow
        </label>
        <span className="muted log-count">
          {visible.length} lines{hidden ? `, ${hidden} hidden` : ''}
        </span>
      </div>
      <div className="log-window" ref={windowRef} onScroll={onScroll}>
        {visible.length ? (
          visible.map((line) => (
            <div key={line.index} className={`log-line log-${line.kind}`}>
              <span className="log-time">{clockTime(line.time)}</span>
              <span className="log-text">{line.text}</span>
            </div>
          ))
        ) : (
          <p className="empty">{lines.length ? 'No lines match the filter.' : 'No output yet.'}</p>
        )}
      </div>
    </section>
  );
}

export default LogsPanel;
