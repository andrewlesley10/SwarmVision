import React from 'react';
import RoundAnimation from './RoundAnimation';
import python from '../assets/logos/python.svg';
import tensorflow from '../assets/logos/tensorflow.svg';
import keras from '../assets/logos/keras.svg';
import scikitlearn from '../assets/logos/scikitlearn.svg';
import ethereum from '../assets/logos/ethereum.svg';
import solidity from '../assets/logos/solidity.svg';
import ipfs from '../assets/logos/ipfs.svg';
import flask from '../assets/logos/flask.svg';
import react from '../assets/logos/react.svg';

// Brand colours as published by Simple Icons. Ethereum, Solidity and Flask are
// near-black marks, so they follow the text colour to stay visible in dark mode.
const TECHNOLOGIES = [
  { name: 'TensorFlow', logo: tensorflow, color: '#FF6F00', role: 'Trains the CNN at each hospital and evaluates the global model.' },
  { name: 'Keras', logo: keras, color: '#D00000', role: 'Defines the model: three convolution blocks and a dense head.' },
  { name: 'Ethereum', logo: ethereum, role: 'The ledger that coordinates the rounds and keeps the audit trail.' },
  { name: 'Solidity', logo: solidity, role: 'Language of the two smart contracts, FederatedLearning and SwarmLearning.' },
  { name: 'IPFS', logo: ipfs, color: '#65C2CB', role: 'Stores the model weights off chain. The chain holds only their hash.' },
  { name: 'Ganache', monogram: 'Ga', role: 'Local Ethereum chain used for the simulation.' },
  { name: 'Brownie', monogram: 'Br', role: 'Compiles, deploys and calls the contract from Python.' },
  { name: 'Python', logo: python, color: '#3776AB', role: 'Language of the training scripts, the core package and the API.' },
  { name: 'scikit-learn', logo: scikitlearn, color: '#F7931E', role: 'Computes AUC, the classification report and the confusion matrix.' },
  { name: 'Flask', logo: flask, role: 'API that starts the run and reports its progress.' },
  { name: 'React', logo: react, color: '#61DAFB', role: 'This dashboard.' },
];

const LAYERS = [
  {
    name: 'Dashboard',
    where: 'frontend/',
    text: 'Configures a run, starts each stage, and shows progress, logs, results and the audit trail.',
  },
  {
    name: 'API',
    where: 'backend/',
    text: 'Starts the run processes, follows their output, and reads the contract state and history from the chain.',
  },
  {
    name: 'Run scripts',
    where: 'scripts/',
    text: 'Setup deploys the contract and registers the hospitals. Then the manager and the hospitals run the rounds, or in swarm mode one node per hospital.',
  },
  {
    name: 'Core package',
    where: 'swarmvision/',
    text: 'Data split and input pipeline, the model, aggregation, evaluation, IPFS storage and chain access.',
  },
  {
    name: 'Infrastructure',
    where: 'contracts/, Ganache, IPFS',
    text: 'The smart contract on a local Ethereum chain, and an IPFS node for the weights.',
  },
];

const SWARM_STEPS = [
  ['Train', 'Every hospital trains on its own images at the same time and tells the contract it is still there.'],
  ['Submit', 'Each hospital stores its weights on IPFS and records the hash on the contract.'],
  [
    'Quorum',
    'The round goes on when all three have submitted, or when two have and the third has been silent for the waiting time. One hospital alone is never enough.',
  ],
  ['Merge', 'Every hospital downloads the accepted weights and merges them itself, in the same order.'],
  ['Vote', 'Each hospital records the hash of its merged model. Identical merges give identical hashes.'],
  ['Finalise', 'When two hospitals have voted for the same hash, the contract stores it as the global model and opens the next round.'],
];

function HowItWorks() {
  return (
    <div className="about">
      <section className="hero">
        <p className="eyebrow">The idea</p>
        <h2>Train one cancer-detection model across hospitals, without moving patient data</h2>
        <p>
          Hospitals hold images that could train a good oral cancer classifier, but privacy rules stop them from
          pooling those images. SwarmVision sends the model to the data instead. Each hospital trains on its own
          images and shares only the model weights. A smart contract decides who may take part and when a round is
          complete, and it leaves a permanent record of every step.
        </p>
        <div className="pillars">
          <div>
            <h3>Federated learning</h3>
            <p>Images stay inside each hospital. Only weights are shared and combined into a global model.</p>
          </div>
          <div>
            <h3>Blockchain coordination</h3>
            <p>A contract runs the rounds as a state machine and records each submission.</p>
          </div>
          <div>
            <h3>Off-chain storage</h3>
            <p>Weights are too large for a blockchain, so they live on IPFS and the chain stores their hash.</p>
          </div>
        </div>
      </section>

      <section className="card">
        <h2>One training round</h2>
        <p className="muted section-lead">
          Pick a mode, then press a step to look at it or let the animation play through the round.
        </p>
        <RoundAnimation />
      </section>

      <section className="card">
        <h2>Two ways to run it</h2>
        <p className="muted section-lead">Choose the mode in the Configure step. The animation above shows both.</p>
        <div className="pillars modes">
          <div>
            <h3>Manager coordinates</h3>
            <p>
              A manager account owns the contract, collects the hospitals' weights, averages them and moves the
              rounds forward. Simple, but the manager has to be trusted.
            </p>
          </div>
          <div>
            <h3>Swarm learning</h3>
            <p>
              No manager. The hospitals are equal peers and only the contract coordinates them. They merge the
              weights themselves and agree on the result by voting, and a round survives one hospital dropping out.
            </p>
          </div>
        </div>
        <h3 className="steps-title">One swarm round</h3>
        <ol className="swarm-steps">
          {SWARM_STEPS.map(([name, text]) => (
            <li key={name}>
              <strong>{name}</strong>
              <span>{text}</span>
            </li>
          ))}
        </ol>
      </section>

      <section className="card">
        <h2>Architecture</h2>
        <p className="muted section-lead">Each layer talks only to the one below it.</p>
        <ol className="layers">
          {LAYERS.map((layer) => (
            <li key={layer.name}>
              <div>
                <strong>{layer.name}</strong>
                <span className="mono muted">{layer.where}</span>
              </div>
              <p>{layer.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="card">
        <h2>Technologies</h2>
        <div className="tech-grid">
          {TECHNOLOGIES.map((tech) => (
            <article key={tech.name} className="tech">
              {tech.logo ? (
                <span
                  className="tech-logo"
                  role="img"
                  aria-label={`${tech.name} logo`}
                  style={{
                    maskImage: `url(${tech.logo})`,
                    WebkitMaskImage: `url(${tech.logo})`,
                    background: tech.color,
                  }}
                />
              ) : (
                <span className="tech-monogram" aria-hidden="true">
                  {tech.monogram}
                </span>
              )}
              <div>
                <h3>{tech.name}</h3>
                <p>{tech.role}</p>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="card">
        <h2>What this pilot does not do</h2>
        <ul className="plain-list">
          <li>In manager mode the manager aggregates the weights and owns the contract, so it is a trusted party.</li>
          <li>In swarm mode the chain itself is still one local Ganache node, and weights on IPFS are not encrypted.</li>
          <li>The three hospitals are simulated on one machine with a local test chain.</li>
          <li>It is a research pilot, not a clinical tool.</li>
        </ul>
      </section>
    </div>
  );
}

export default HowItWorks;
