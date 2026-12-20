import React, { useEffect, useState } from 'react';
import { post } from '../api';

const ACTIVE_STAGES = ['initialising', 'hospitals_joined', 'training'];
const FINISHED_STAGES = ['completed', 'failed', 'stopped'];

const STATUS_TEXT = {
  idle: 'Waiting',
  running: 'In progress',
  completed: 'Done',
  failed: 'Failed',
  stopped: 'Stopped',
};

function Step({ number, title, description, status, children }) {
  return (
    <li className={`step step-${status}`}>
      <div className="step-marker" aria-hidden="true">
        {status === 'completed' ? '✓' : number}
      </div>
      <div className="step-body">
        <div className="step-head">
          <h3>{title}</h3>
          <span className={`badge badge-${status}`}>{STATUS_TEXT[status]}</span>
        </div>
        <p>{description}</p>
        {children}
      </div>
    </li>
  );
}

function Pipeline({ state, onError }) {
  const [form, setForm] = useState(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(null);

  // Load the stored configuration into the form once.
  useEffect(() => {
    if (state && !form) setForm({ dataset_limit: 0, ...state.config });
  }, [state, form]);

  if (!state || !form) {
    return (
      <section className="card">
        <h2>Run pipeline</h2>
        <p className="muted">Waiting for the dashboard API…</p>
      </section>
    );
  }

  const { stage, processes } = state;
  const running = ACTIVE_STAGES.includes(stage);
  const finished = FINISHED_STAGES.includes(stage);
  const servicesUp = state.services.chain.ok && state.services.ipfs.ok;
  // The hospitals' process stays alive for the whole run, so "running" alone does not
  // mean the join is still in progress: once they wait for the contract they have joined.
  const joined =
    processes.collaborator.status === 'running' &&
    state.hospitals.length > 0 &&
    state.hospitals.every((hospital) => hospital.phase !== 'registered');
  const dirty =
    Number(form.rounds) !== state.config.rounds ||
    Number(form.epochs) !== state.config.epochs ||
    form.aggregation !== state.config.aggregation ||
    form.mode !== state.config.mode ||
    form.split !== state.config.split ||
    Number(form.proximal_mu) !== state.config.proximal_mu ||
    Number(form.dataset_limit) !== (state.config.dataset_limit ?? 0) ||
    Number(form.round_seconds) !== state.config.round_seconds ||
    Number(form.grace_seconds) !== state.config.grace_seconds;
  // While a run is live its own mode decides the steps; otherwise the saved configuration does.
  const swarm = (stage === 'idle' ? state.config.mode : state.mode) === 'swarm';
  const nodes = state.hospitals.filter((hospital) => hospital.process);
  const nodesRunning = nodes.filter((hospital) => hospital.process === 'running').length;
  const nodesStatus = nodesRunning
    ? 'running'
    : nodes.some((hospital) => hospital.process !== 'idle')
    ? stage
    : 'idle';

  const act = async (name, path, body) => {
    setBusy(name);
    try {
      await post(path, body);
      onError(null);
      return true;
    } catch (error) {
      onError(error.message);
      return false;
    } finally {
      setBusy(null);
    }
  };

  const saveConfig = async (event) => {
    event.preventDefault();
    const ok = await act('configure', '/api/configure', {
      rounds: Number(form.rounds),
      epochs: Number(form.epochs),
      aggregation: form.aggregation,
      mode: form.mode,
      grace_seconds: Number(form.grace_seconds),
      round_seconds: Number(form.round_seconds),
      split: form.split,
      proximal_mu: Number(form.proximal_mu),
      dataset_limit: Number(form.dataset_limit),
    });
    setSaved(ok);
  };

  const field = (key) => ({
    value: form[key],
    disabled: running,
    onChange: (event) => {
      setSaved(false);
      setForm({ ...form, [key]: event.target.value });
    },
  });

  return (
    <section className="card pipeline">
      <div className="card-head">
        <h2>Run pipeline</h2>
        {running && (
          <button className="button button-danger" disabled={busy === 'stop'} onClick={() => act('stop', '/api/stop')}>
            Stop run
          </button>
        )}
      </div>

      <ol className="steps">
        <Step
          number={1}
          title="Configure"
          description="Choose how long to train and how the weights are combined."
          status={dirty ? 'idle' : 'completed'}
        >
          <form className="config" onSubmit={saveConfig}>
            <label className="wide">
              Mode
              <select {...field('mode')}>
                <option value="manager">Manager coordinates</option>
                <option value="swarm">Swarm learning (no manager)</option>
              </select>
            </label>
            <label>
              Rounds
              <input type="number" min="1" {...field('rounds')} />
            </label>
            <label>
              Epochs per round
              <input type="number" min="1" {...field('epochs')} />
            </label>
            <label className="wide">
              Aggregation
              <select {...field('aggregation')}>
                {state.strategies.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Data split
              <select {...field('split')}>
                <option value="even">Even</option>
                <option value="skewed">Skewed</option>
              </select>
            </label>
            <label title="FedProx: how strongly local training is pulled towards the global model. 0 turns it off.">
              FedProx strength
              <input type="number" min="0" max="10" step="0.01" {...field('proximal_mu')} />
            </label>
            <label
              className="wide"
              title="Cap on the number of training images, for a quick run. 0 uses all of them. Validation and test images are never capped."
            >
              Training images (0 = all)
              {state.dataset_limit_env ? (
                <input type="number" value={state.dataset_limit_env} disabled readOnly />
              ) : (
                <input type="number" min="0" step="1" {...field('dataset_limit')} />
              )}
            </label>
            {form.mode === 'swarm' && (
              <>
                <label>
                  Wait for a silent hospital (s)
                  <input type="number" min="5" {...field('grace_seconds')} />
                </label>
                <label title="Longest a round stays open for submissions. 0 means no limit.">
                  Round time limit (s)
                  <input type="number" min="0" {...field('round_seconds')} />
                </label>
              </>
            )}
            <button className="button" type="submit" disabled={running || !dirty || busy === 'configure'}>
              {saved && !dirty ? 'Saved' : 'Save configuration'}
            </button>
          </form>
          {state.dataset_limit_env ? (
            <p className="note">
              The cap is fixed at {state.dataset_limit_env} images by SWARMVISION_DATASET_LIMIT. Unset it and
              restart the API to choose here.
            </p>
          ) : (
            form.mode === 'swarm' &&
            Number(form.dataset_limit) === 0 && (
              <p className="note note-warn">
                Three nodes train at once in swarm mode. On a machine with 8 GB of memory, cap the training
                images (for example 240).
              </p>
            )
          )}
          {state.dataset_limit && running ? (
            <p className="note">Sample mode: this run uses {state.dataset_limit} training images.</p>
          ) : null}
        </Step>

        <Step
          number={2}
          title="Initialise network"
          description={
            swarm
              ? 'Split the data, then deploy the swarm contract with the three hospitals as equal peers.'
              : 'Split the data between the hospitals, deploy the contract and register them.'
          }
          status={processes.setup.status}
        >
          <button
            className="button button-primary"
            disabled={running || dirty || !servicesUp || busy === 'setup'}
            onClick={() => act('setup', '/api/setup')}
          >
            {finished || stage === 'ready' ? 'Initialise a new network' : 'Initialise network'}
          </button>
          {!servicesUp && <p className="note note-warn">Start the chain and IPFS first (see the banner above).</p>}
          {dirty && servicesUp && <p className="note">Save the configuration first.</p>}
        </Step>

        {swarm ? (
          <Step
            number={3}
            title="Start nodes"
            description="Every hospital runs its own node: it trains, merges and votes. Nothing but the contract coordinates them."
            status={nodesStatus}
          >
            <button
              className="button button-primary"
              disabled={stage !== 'ready' || busy === 'nodes'}
              onClick={() => act('nodes', '/api/nodes/start')}
            >
              Start nodes
            </button>
            {stage === 'training' && (
              <p className="note">
                {nodesRunning} of {nodes.length} nodes running. Stop one in the Overview tab to see the others
                carry on; two must stay for a round to complete.
              </p>
            )}
            {finished && <p className="note">This run has ended. Initialise a new network to run again.</p>}
          </Step>
        ) : (
          <>
            <Step
              number={3}
              title="Hospitals join"
              description="Each hospital connects, then waits for the model from the contract."
              status={joined ? 'completed' : processes.collaborator.status}
            >
              <button
                className="button button-primary"
                disabled={stage !== 'ready' || busy === 'join'}
                onClick={() => act('join', '/api/hospitals/join')}
              >
                Join hospitals
              </button>
              {stage === 'hospitals_joined' && joined && (
                <p className="note">All hospitals have joined and are waiting. Start training to continue.</p>
              )}
            </Step>

            <Step
              number={4}
              title="Train"
              description="The manager publishes the model and aggregates the weights every round."
              status={processes.manager.status}
            >
              <button
                className="button button-primary"
                disabled={stage !== 'hospitals_joined' || busy === 'train'}
                onClick={() => act('train', '/api/training/start')}
              >
                Start training
              </button>
              {finished && <p className="note">This run has ended. Initialise a new network to run again.</p>}
            </Step>
          </>
        )}
      </ol>
    </section>
  );
}

export default Pipeline;
