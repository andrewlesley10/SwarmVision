import React, { useState } from 'react';
import { post } from '../api';
import { decimal, duration, percent, shortHash, STAGE_LABELS } from '../format';

const PHASE_TONE = {
  registered: 'idle',
  waiting: 'idle',
  joined: 'idle',
  'model received': 'idle',
  training: 'running',
  submitted: 'completed',
  finished: 'completed',
  // swarm mode
  ready: 'idle',
  merging: 'running',
  voted: 'completed',
  synced: 'completed',
  rejoining: 'stopped',
  offline: 'failed',
};

function Progress({ value, total, label }) {
  const ratio = total ? Math.min(value / total, 1) : 0;
  return (
    <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={value} aria-label={label}>
      <div className="progress-fill" style={{ width: `${ratio * 100}%` }} />
    </div>
  );
}

// Swarm mode: stop one hospital's node, or start it again so that it rejoins.
function NodeControl({ hospital, stage }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const running = hospital.process === 'running';
  if (!running && !['training', 'stopped', 'failed'].includes(stage)) return null;
  if (!running && hospital.process === 'idle') return null;

  const send = async () => {
    setBusy(true);
    try {
      await post(`/api/nodes/${hospital.name}/${running ? 'stop' : 'start'}`);
      setError(null);
    } catch (problem) {
      setError(problem.message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="node-control">
      <button className={`button ${running ? 'button-danger' : ''}`} disabled={busy} onClick={send}>
        {running ? 'Stop node' : 'Start node again'}
      </button>
      {error && <p className="note note-warn">{error}</p>}
    </div>
  );
}

function HospitalCard({ hospital, stage, live }) {
  const { samples, metrics } = hospital;
  return (
    <article className="hospital">
      <div className="hospital-head">
        <h3>{hospital.name}</h3>
        <span className={`badge badge-${PHASE_TONE[hospital.phase] || 'idle'}`}>{hospital.phase}</span>
      </div>
      <p className="mono muted" title={hospital.address}>
        {shortHash(hospital.address)}
      </p>
      <dl className="facts">
        <div>
          <dt>Train</dt>
          <dd>{samples.train}</dd>
        </div>
        <div>
          <dt>Validation</dt>
          <dd>{samples.val}</dd>
        </div>
        <div>
          <dt>Test</dt>
          <dd>{samples.test}</dd>
        </div>
      </dl>
      <div className="hospital-progress">
        <span>
          {hospital.round ? `Round ${hospital.round}` : 'Not started'}
          {hospital.epochs ? ` · epoch ${hospital.epoch} of up to ${hospital.epochs}` : ''}
        </span>
        <Progress value={hospital.epoch} total={hospital.epochs} label={`${hospital.name} epoch progress`} />
      </div>
      <dl className="facts">
        <div>
          <dt>Loss</dt>
          <dd>{decimal(metrics?.loss)}</dd>
        </div>
        <div>
          <dt>Accuracy</dt>
          <dd>{percent(metrics?.accuracy)}</dd>
        </div>
        <div>
          <dt>Val. accuracy</dt>
          <dd>{percent(metrics?.val_accuracy)}</dd>
        </div>
      </dl>
      {live && hospital.process && <NodeControl hospital={hospital} stage={stage} />}
    </article>
  );
}

function Overview({ state, live = false }) {
  if (!state) return null;
  const { run, hospitals, stage } = state;
  const swarm = state.mode === 'swarm';
  return (
    <div className="stack">
      <section className="card">
        <div className="card-head">
          <h2>Run status</h2>
          <span className="muted">{STAGE_LABELS[stage]}</span>
        </div>
        <div className="run-figures">
          <div>
            <span className="figure">
              {run.completed_rounds}
              <small> / {run.total_rounds}</small>
            </span>
            <span className="figure-label">Rounds completed</span>
          </div>
          <div>
            <span className="figure">{run.current_round || '–'}</span>
            <span className="figure-label">Current round</span>
          </div>
          <div>
            <span className="figure figure-text">{run.manager_phase}</span>
            <span className="figure-label">{swarm ? 'Contract (no manager)' : 'Manager'}</span>
          </div>
          <div>
            <span className="figure">{duration(run.elapsed_seconds)}</span>
            <span className="figure-label">Elapsed</span>
          </div>
        </div>
        <Progress value={run.completed_rounds} total={run.total_rounds} label="Rounds completed" />
      </section>

      <section className="card">
        <div className="card-head">
          <h2>Hospitals</h2>
          <span className="muted">{hospitals.length ? `${hospitals.length} registered` : ''}</span>
        </div>
        {hospitals.length ? (
          <div className="hospitals">
            {hospitals.map((hospital) => (
              <HospitalCard key={hospital.name} hospital={hospital} stage={stage} live={live} />
            ))}
          </div>
        ) : (
          <p className="empty">Hospitals appear here once the network is initialised.</p>
        )}
      </section>
    </div>
  );
}

export default Overview;
