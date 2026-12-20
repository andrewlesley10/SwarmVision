import React, { useEffect, useState } from 'react';

const HOSPITAL_NODES = {
  alpha: { x: 95, y: 70, title: 'Hospital Alpha', subtitle: 'local images' },
  beta: { x: 95, y: 190, title: 'Hospital Beta', subtitle: 'local images' },
  gamma: { x: 95, y: 310, title: 'Hospital Gamma', subtitle: 'local images' },
};
const MANAGER_NODES = {
  ...HOSPITAL_NODES,
  contract: { x: 380, y: 80, title: 'Smart contract', subtitle: 'round state, hashes' },
  ipfs: { x: 380, y: 300, title: 'IPFS', subtitle: 'model weights' },
  manager: { x: 665, y: 190, title: 'Manager', subtitle: 'aggregates weights' },
};
// Swarm learning has no manager: the hospitals deal with the contract and IPFS only.
const SWARM_NODES = {
  alpha: { ...HOSPITAL_NODES.alpha, subtitle: 'trains, merges, votes' },
  beta: { ...HOSPITAL_NODES.beta, subtitle: 'trains, merges, votes' },
  gamma: { ...HOSPITAL_NODES.gamma, subtitle: 'trains, merges, votes' },
  contract: { x: 560, y: 100, title: 'Swarm contract', subtitle: 'quorum, votes, no owner' },
  ipfs: { x: 560, y: 280, title: 'IPFS', subtitle: 'encrypted weights' },
};
const HOSPITALS = ['alpha', 'beta', 'gamma'];
const HALF_WIDTH = 75;

// Point on the left or right edge of a node, facing the other node.
function anchor(nodes, from, to) {
  const node = nodes[from];
  const side = nodes[to].x > node.x ? 1 : -1;
  return [node.x + side * HALF_WIDTH, node.y];
}

const HOSPITAL_EDGES = HOSPITALS.flatMap((name) => [
  [name, 'contract'],
  [name, 'ipfs'],
]);
const MANAGER_EDGES = [...HOSPITAL_EDGES, ['manager', 'contract'], ['manager', 'ipfs']];

const toAll = (from, kind) => HOSPITALS.map((name) => ({ from, to: name, kind }));
const fromAll = (to, kind) => HOSPITALS.map((name) => ({ from: name, to, kind }));

// kind "chain" = a transaction or event on the blockchain, "weights" = a file moving off chain.
const MANAGER_STEPS = [
  {
    title: 'Publish the model',
    text: 'The manager stores the model architecture on the contract and opens the round. Every hospital reads it from the chain.',
    flows: [{ from: 'manager', to: 'contract', kind: 'chain' }, ...toAll('contract', 'chain')],
    active: ['manager', 'contract'],
  },
  {
    title: 'Train locally',
    text: 'Each hospital trains the model on its own images. No image leaves the hospital.',
    flows: [],
    active: HOSPITALS,
  },
  {
    title: 'Store the weights on IPFS',
    text: 'Each hospital uploads its trained weights to IPFS and gets back a hash that identifies them.',
    flows: fromAll('ipfs', 'weights'),
    active: [...HOSPITALS, 'ipfs'],
  },
  {
    title: 'Record the hash on chain',
    text: 'Each hospital sends only the hash to the contract. The contract accepts one submission per hospital per round.',
    flows: fromAll('contract', 'chain'),
    active: [...HOSPITALS, 'contract'],
  },
  {
    title: 'Aggregate',
    text: 'When every hospital has submitted, the contract emits an event. The manager fetches the weights from IPFS and averages them.',
    flows: [
      { from: 'contract', to: 'manager', kind: 'chain' },
      { from: 'ipfs', to: 'manager', kind: 'weights' },
    ],
    active: ['manager'],
  },
  {
    title: 'Publish the global model',
    text: 'The manager uploads the averaged weights to IPFS and records their hash on the contract.',
    flows: [
      { from: 'manager', to: 'ipfs', kind: 'weights' },
      { from: 'manager', to: 'contract', kind: 'chain' },
    ],
    active: ['manager', 'contract', 'ipfs'],
  },
  {
    title: 'Start the next round',
    text: 'The hospitals see the event, download the global weights and train again. After the last round the contract is closed.',
    flows: [...toAll('contract', 'chain'), ...toAll('ipfs', 'weights')],
    active: HOSPITALS,
  },
];

const SWARM_STEPS = [
  {
    title: 'Train locally',
    text: 'Every hospital trains on its own images at the same time. While training, each one sends the contract a heartbeat so that it is not mistaken for a hospital that has dropped out.',
    flows: fromAll('contract', 'chain'),
    active: HOSPITALS,
  },
  {
    title: 'Store the weights on IPFS',
    text: 'Each hospital encrypts its trained weights with the key the hospitals share and uploads them to IPFS.',
    flows: fromAll('ipfs', 'weights'),
    active: [...HOSPITALS, 'ipfs'],
  },
  {
    title: 'Record the hash on chain',
    text: 'Each hospital sends the hash of its weights to the contract. No account has more rights than another.',
    flows: fromAll('contract', 'chain'),
    active: [...HOSPITALS, 'contract'],
  },
  {
    title: 'Quorum reached',
    text: 'The contract moves on when all three have submitted, or when two have and the third stayed silent. One hospital alone is never enough.',
    flows: toAll('contract', 'chain'),
    active: ['contract'],
  },
  {
    title: 'Merge',
    text: 'Every hospital downloads the accepted weights and merges them itself, in the same order, so each one arrives at the same model.',
    flows: toAll('ipfs', 'weights'),
    active: [...HOSPITALS, 'ipfs'],
  },
  {
    title: 'Vote',
    text: 'Each hospital uploads its merged model and records its hash on the contract as a vote. Identical merges give identical hashes.',
    flows: [...fromAll('ipfs', 'weights'), ...fromAll('contract', 'chain')],
    active: [...HOSPITALS, 'contract'],
  },
  {
    title: 'Finalise',
    text: 'When two votes name the same hash, the contract stores it as the global model and opens the next round. A wrong merge is outvoted.',
    flows: toAll('contract', 'chain'),
    active: ['contract', ...HOSPITALS],
  },
];

const SCENES = {
  manager: { label: 'Manager coordinates', nodes: MANAGER_NODES, edges: MANAGER_EDGES, steps: MANAGER_STEPS },
  swarm: { label: 'Swarm learning', nodes: SWARM_NODES, edges: HOSPITAL_EDGES, steps: SWARM_STEPS },
};

const STEP_SECONDS = 4;
const PACKET_TRIPS = 2; // how many times a packet crosses its edge during one step

// A packet drawn part-way along its edge. `progress` is the step's progress, 0 to 1.
function Packet({ nodes, flow, progress }) {
  const [x1, y1] = anchor(nodes, flow.from, flow.to);
  const [x2, y2] = anchor(nodes, flow.to, flow.from);
  const along = (progress * PACKET_TRIPS) % 1;
  const x = x1 + (x2 - x1) * along;
  const y = y1 + (y2 - y1) * along;
  return flow.kind === 'chain' ? (
    <rect className="packet packet-chain" x={x - 5} y={y - 5} width="10" height="10" rx="2" />
  ) : (
    <circle className="packet packet-weights" cx={x} cy={y} r="6" />
  );
}

const ICON = { width: 16, height: 16, viewBox: '0 0 24 24', fill: 'currentColor', 'aria-hidden': true };
const PlayIcon = () => (
  <svg {...ICON}>
    <path d="M7 4.5v15l13-7.5z" />
  </svg>
);
const PauseIcon = () => (
  <svg {...ICON}>
    <path d="M6 4.5h4.5v15H6zM13.5 4.5H18v15h-4.5z" />
  </svg>
);
const PreviousIcon = () => (
  <svg {...ICON}>
    <path d="M6 5h2.5v14H6zM20 5v14l-10-7z" />
  </svg>
);
const NextIcon = () => (
  <svg {...ICON}>
    <path d="M15.5 5H18v14h-2.5zM4 5v14l10-7z" />
  </svg>
);
const RestartIcon = () => (
  <svg {...ICON} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
    <path d="M4 12a8 8 0 1 0 2.6-5.9" />
    <path d="M4 4.5v4.2h4.2" />
  </svg>
);

function RoundAnimation() {
  const reducedMotion =
    typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
  // `progress` runs from 0 to 1 within the current step.
  const [position, setPosition] = useState({ step: 0, progress: 0, round: 1 });
  const [playing, setPlaying] = useState(!reducedMotion);
  const [mode, setMode] = useState('manager');
  const { nodes: NODES, edges: EDGES, steps: STEPS } = SCENES[mode];
  const chooseMode = (next) => {
    setMode(next);
    setPosition({ step: 0, progress: 0, round: 1 });
  };

  // Advance by real elapsed time, so the pace holds even if the browser slows its timers.
  useEffect(() => {
    if (!playing) return undefined;
    let frame;
    let last = performance.now();
    const tick = (now) => {
      const elapsed = (now - last) / 1000;
      last = now;
      setPosition(({ step, progress, round }) => {
        const next = progress + elapsed / STEP_SECONDS;
        if (next < 1) return { step, progress: next, round };
        const lastStep = step === STEPS.length - 1;
        return { step: lastStep ? 0 : step + 1, progress: 0, round: lastStep ? round + 1 : round };
      });
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, STEPS]);

  const { step, progress, round } = position;
  const current = STEPS[step];
  const goTo = (index) =>
    setPosition((previous) => ({
      step: (index + STEPS.length) % STEPS.length,
      progress: 0,
      round: previous.round,
    }));
  const flowOn = ([a, b]) =>
    current.flows.find((flow) => (flow.from === a && flow.to === b) || (flow.from === b && flow.to === a));

  return (
    <div className="round">
      <div className="segmented round-mode" role="tablist" aria-label="Mode shown">
        {Object.entries(SCENES).map(([id, scene]) => (
          <button
            key={id}
            role="tab"
            aria-selected={mode === id}
            className={mode === id ? 'active' : ''}
            onClick={() => chooseMode(id)}
          >
            {scene.label}
          </button>
        ))}
      </div>
      <ol className="round-track" aria-label="Steps of a round">
        {STEPS.map((item, index) => {
          const fill = index < step ? 1 : index === step ? progress : 0;
          return (
            <li key={item.title} className={index === step ? 'current' : index < step ? 'done' : ''}>
              <button onClick={() => goTo(index)} aria-current={index === step ? 'step' : undefined}>
                <span className="round-bar">
                  <span style={{ width: `${fill * 100}%` }} />
                </span>
                <span className="round-track-label">
                  <b>{index + 1}</b> {item.title}
                </span>
              </button>
            </li>
          );
        })}
      </ol>

      <div className="round-body">
        <div className="round-diagram">
          <svg
            viewBox="0 0 760 380"
            role="img"
            aria-label={`Step ${step + 1}: ${current.title}. ${current.text}`}
          >
            {EDGES.map((edge) => {
              const [x1, y1] = anchor(NODES, edge[0], edge[1]);
              const [x2, y2] = anchor(NODES, edge[1], edge[0]);
              const flow = flowOn(edge);
              return (
                <line
                  key={edge.join('-')}
                  className={`edge ${flow ? `edge-${flow.kind}` : ''}`}
                  x1={x1}
                  y1={y1}
                  x2={x2}
                  y2={y2}
                />
              );
            })}
            {!reducedMotion &&
              current.flows.map((flow) => (
                <Packet key={`${flow.from}-${flow.to}`} nodes={NODES} flow={flow} progress={progress} />
              ))}
            {Object.entries(NODES).map(([name, node]) => (
              <g key={name} className={`node ${current.active.includes(name) ? 'node-active' : ''}`}>
                <rect x={node.x - HALF_WIDTH} y={node.y - 30} width={HALF_WIDTH * 2} height="60" rx="10" />
                <text className="node-title" x={node.x} y={node.y - 4} textAnchor="middle">
                  {node.title}
                </text>
                <text className="node-subtitle" x={node.x} y={node.y + 14} textAnchor="middle">
                  {node.subtitle}
                </text>
              </g>
            ))}
          </svg>
          <div className="round-legend">
            <span>
              <i className="legend-chain" /> On-chain transaction or event
            </span>
            <span>
              <i className="legend-weights" /> Model weights, off chain
            </span>
          </div>
        </div>

        <div className="round-caption" aria-live="polite">
          <span className="round-count">
            Round {round} · Step {step + 1} of {STEPS.length}
          </span>
          <h3>{current.title}</h3>
          <p>{current.text}</p>
          <div className="round-controls">
            <button className="icon-button" onClick={() => goTo(step - 1)} aria-label="Previous step" title="Previous step">
              <PreviousIcon />
            </button>
            <button
              className="icon-button icon-button-primary"
              onClick={() => setPlaying(!playing)}
              aria-label={playing ? 'Pause' : 'Play'}
              title={playing ? 'Pause' : 'Play'}
            >
              {playing ? <PauseIcon /> : <PlayIcon />}
            </button>
            <button className="icon-button" onClick={() => goTo(step + 1)} aria-label="Next step" title="Next step">
              <NextIcon />
            </button>
            <button
              className="icon-button"
              onClick={() => setPosition({ step: 0, progress: 0, round: 1 })}
              aria-label="Restart"
              title="Restart"
            >
              <RestartIcon />
            </button>
            <span className={`round-state ${playing ? 'round-state-playing' : ''}`}>
              {playing ? 'Playing' : 'Paused'}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

export default RoundAnimation;
