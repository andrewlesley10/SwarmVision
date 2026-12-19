import React from 'react';
import { decimal, duration, percent, shortHash, STAGE_LABELS } from '../format';

const PHASE_TONE = {
  registered: 'idle',
  waiting: 'idle',
  joined: 'idle',
  'model received': 'idle',
  training: 'running',
  submitted: 'completed',
  finished: 'completed',
};

function Progress({ value, total, label }) {
  const ratio = total ? Math.min(value / total, 1) : 0;
  return (
    <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={total} aria-valuenow={value} aria-label={label}>
      <div className="progress-fill" style={{ width: `${ratio * 100}%` }} />
    </div>
  );
}

function HospitalCard({ hospital }) {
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
    </article>
  );
}

function Overview({ state }) {
  if (!state) return null;
  const { run, hospitals, stage } = state;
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
            <span className="figure-label">Manager</span>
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
              <HospitalCard key={hospital.name} hospital={hospital} />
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
