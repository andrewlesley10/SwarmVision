import React, { useEffect, useState } from 'react';
import RunView from './RunView';
import { get } from '../api';
import { dateTime, decimal, duration, percent, STAGE_LABELS } from '../format';

const STATUS_TONE = { completed: 'completed', failed: 'failed', stopped: 'stopped' };

function StatusBadge({ status }) {
  return <span className={`badge badge-${STATUS_TONE[status] || 'idle'}`}>{STAGE_LABELS[status] || status}</span>;
}

function RunList() {
  const [query, setQuery] = useState('');
  const [runs, setRuns] = useState(null);
  const [error, setError] = useState(null);

  // Search on the server, a moment after the user stops typing.
  useEffect(() => {
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const data = await get(`/api/runs?q=${encodeURIComponent(query)}`);
        if (active) {
          setRuns(data.runs);
          setError(null);
        }
      } catch (problem) {
        if (active) setError(problem.message);
      }
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query]);

  return (
    <section className="card">
      <div className="card-head">
        <h2>Run history</h2>
        <input
          className="history-search"
          type="search"
          placeholder="Search by date, status or aggregation"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          aria-label="Search runs"
        />
      </div>
      <p className="muted">Every run is saved when it ends or is stopped. Select one to open it.</p>
      {error && <p className="note note-warn">{error}</p>}
      {runs && runs.length > 0 && (
        <div className="table-scroll">
          <table className="table table-clickable">
            <thead>
              <tr>
                <th>Started</th>
                <th>Status</th>
                <th>Rounds</th>
                <th>Epochs</th>
                <th>Mode</th>
                <th>Aggregation</th>
                <th>Accuracy</th>
                <th>AUC</th>
                <th>Duration</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((run) => (
                <tr
                  key={run.id}
                  tabIndex={0}
                  onClick={() => (window.location.hash = `#/history/${run.id}`)}
                  onKeyDown={(event) => event.key === 'Enter' && (window.location.hash = `#/history/${run.id}`)}
                >
                  <td>
                    <a href={`#/history/${run.id}`}>{dateTime(run.started_at)}</a>
                    {run.dataset_limit ? <span className="event sample">sample</span> : null}
                  </td>
                  <td>
                    <StatusBadge status={run.status} />
                  </td>
                  <td>
                    {run.rounds_completed} / {run.total_rounds}
                  </td>
                  <td>{run.config.epochs}</td>
                  <td>{run.mode === 'swarm' ? 'Swarm' : 'Manager'}</td>
                  <td>{run.config.aggregation}</td>
                  <td>{percent(run.accuracy)}</td>
                  <td>{decimal(run.auc)}</td>
                  <td>
                    {run.started_at && run.finished_at ? duration(run.finished_at - run.started_at) : '–'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {runs && runs.length === 0 && (
        <p className="empty">{query ? 'No runs match the search.' : 'No runs saved yet.'}</p>
      )}
    </section>
  );
}

function RunDetail({ runId }) {
  const [run, setRun] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    setRun(null);
    get(`/api/runs/${runId}`)
      .then((data) => active && setRun(data))
      .catch((problem) => active && setError(problem.message));
    return () => {
      active = false;
    };
  }, [runId]);

  if (error) return <div className="banner banner-bad">{error}</div>;
  if (!run) return <p className="empty">Loading run…</p>;

  const { summary } = run;
  return (
    <div className="stack">
      <section className="card run-summary">
        <a className="back" href="#/history">
          ← All runs
        </a>
        <div className="card-head">
          <h2>Run of {dateTime(summary.started_at)}</h2>
          <StatusBadge status={summary.status} />
        </div>
        <dl className="facts facts-wide">
          <div>
            <dt>Run id</dt>
            <dd className="mono">{summary.id}</dd>
          </div>
          <div>
            <dt>Rounds</dt>
            <dd>
              {summary.rounds_completed} / {summary.total_rounds}
            </dd>
          </div>
          <div>
            <dt>Epochs per round</dt>
            <dd>{summary.config.epochs}</dd>
          </div>
          <div>
            <dt>Aggregation</dt>
            <dd>{summary.config.aggregation}</dd>
          </div>
          <div>
            <dt>Training images</dt>
            <dd>{summary.dataset_limit ? `Capped at ${summary.dataset_limit}` : 'All'}</dd>
          </div>
        </dl>
      </section>
      <RunView
        state={run.state}
        reports={run.reports}
        logsPath={`/api/runs/${runId}/logs`}
        auditPath={`/api/runs/${runId}/audit`}
      />
    </div>
  );
}

function History({ runId }) {
  return <div className="history">{runId ? <RunDetail runId={runId} /> : <RunList />}</div>;
}

export default History;
