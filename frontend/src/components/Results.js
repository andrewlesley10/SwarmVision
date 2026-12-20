import React, { useState } from 'react';
import LineChart from './LineChart';
import { balancedAccuracy, classRecall, decimal, percent, positiveRecall } from '../format';

// Categorical slots 1 and 2 of the chart palette; the values follow the theme.
const BLUE = 'var(--series-1)';
const ORANGE = 'var(--series-2)';
const CLASSES = ['Normal', 'OSCC'];

function Tile({ label, value, hint }) {
  return (
    <div className="tile">
      <span className="tile-label">{label}</span>
      <span className="tile-value">{value}</span>
      <span className="tile-hint">{hint}</span>
    </div>
  );
}

function ConfusionMatrix({ matrix, title = 'Confusion matrix' }) {
  if (!Array.isArray(matrix) || matrix.length !== 2) return <p className="muted">No confusion matrix.</p>;
  const largest = Math.max(...matrix.flat(), 1);
  return (
    <div className="confusion">
      <h4>{title}</h4>
      <table>
        <thead>
          <tr>
            <td />
            {CLASSES.map((name) => (
              <th key={name} scope="col">
                Predicted {name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.map((row, i) => (
            <tr key={CLASSES[i]}>
              <th scope="row">Actual {CLASSES[i]}</th>
              {row.map((count, j) => {
                const strength = count / largest;
                return (
                  <td
                    key={CLASSES[j]}
                    className={`cell ${strength > 0.55 ? 'cell-strong' : ''}`}
                    style={{
                      background: `color-mix(in srgb, var(--series-1) ${Math.round(10 + strength * 80)}%, var(--surface))`,
                    }}
                    title={`${count} ${CLASSES[i]} images predicted as ${CLASSES[j]}`}
                  >
                    {count}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// The same test images scored again with the cut-off chosen on the validation images.
function TunedThreshold({ report }) {
  const { tuned } = report;
  if (!tuned) return null;
  const rows = [
    ['Default (0.500)', report.confusion_matrix],
    [tuned.threshold == null ? 'Tuned by each hospital' : `Tuned (${decimal(tuned.threshold)})`, tuned.confusion_matrix],
  ];
  return (
    <div className="tuned">
      <h4>Decision threshold</h4>
      <p className="muted">
        The tuned cut-off is the one with the best balanced accuracy on the validation images. Both rows
        are measured on the test images.
        {tuned.threshold == null && ' In swarm mode every hospital tunes its own cut-off on its own images.'}
      </p>
      <table className="table">
        <thead>
          <tr>
            <th>Threshold</th>
            <th>Accuracy</th>
            <th>Balanced accuracy</th>
            <th>OSCC recall</th>
            <th>Normal recall</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, matrix]) => {
            const total = matrix.flat().reduce((sum, count) => sum + count, 0);
            return (
              <tr key={label}>
                <td>{label}</td>
                <td>{percent(total ? (matrix[0][0] + matrix[1][1]) / total : null)}</td>
                <td>{percent(balancedAccuracy(matrix))}</td>
                <td>{percent(classRecall(matrix, 1))}</td>
                <td>{percent(classRecall(matrix, 0))}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// Swarm mode: every hospital scores the agreed model on its own test images.
function PerHospital({ report }) {
  if (!report.nodes) return null;
  return (
    <div className="tuned">
      <h4>Per hospital</h4>
      <p className="muted">
        Each hospital scores the agreed model on its own test images. The round's figures add their counts
        together; loss and AUC are averages weighted by the number of test images.
      </p>
      <table className="table">
        <thead>
          <tr>
            <th>Hospital</th>
            <th>Test images</th>
            <th>Accuracy</th>
            <th>Balanced accuracy</th>
            <th>AUC</th>
            <th>OSCC recall</th>
            <th>Normal recall</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(report.nodes).map(([name, node]) => (
            <tr key={name}>
              <td>{name}</td>
              <td>{node.confusion_matrix.flat().reduce((sum, count) => sum + count, 0)}</td>
              <td>{percent(node.metrics.accuracy)}</td>
              <td>{percent(balancedAccuracy(node.confusion_matrix))}</td>
              <td>{decimal(node.metrics.auc)}</td>
              <td>{percent(classRecall(node.confusion_matrix, 1))}</td>
              <td>{percent(classRecall(node.confusion_matrix, 0))}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Results({ reports }) {
  const [expanded, setExpanded] = useState(null);

  if (!reports.length) {
    return (
      <section className="card">
        <h2>Training results</h2>
        <p className="empty">Results appear here after the first round is aggregated.</p>
      </section>
    );
  }

  const latest = reports[reports.length - 1];
  const rounds = reports.map((report) => report.round);
  const losses = reports.map((report) => report.metrics.loss);

  return (
    <div className="stack">
      <section className="tiles">
        <Tile label="Accuracy" value={percent(latest.metrics.accuracy)} hint={`Round ${latest.round}, ${latest.nodes ? 'hospitals\' own test sets' : 'pooled test set'}`} />
        <Tile
          label="Balanced accuracy"
          value={percent(balancedAccuracy(latest.confusion_matrix))}
          hint="Mean of the two recalls; 50% is guessing"
        />
        <Tile label="AUC" value={decimal(latest.metrics.auc)} hint="1.0 is perfect, 0.5 is guessing" />
        <Tile label="OSCC recall" value={percent(positiveRecall(latest.confusion_matrix))} hint="Cancer cases detected" />
        <Tile
          label="Normal recall"
          value={percent(classRecall(latest.confusion_matrix, 0))}
          hint="Healthy samples recognised"
        />
        <Tile label="Loss" value={decimal(latest.metrics.loss)} hint="Lower is better" />
      </section>

      <section className="card charts">
        <LineChart
          title="Accuracy and AUC"
          rounds={rounds}
          domain={[0, 1]}
          format={(value) => value.toFixed(2)}
          series={[
            { name: 'Accuracy', color: BLUE, values: reports.map((report) => report.metrics.accuracy) },
            { name: 'AUC', color: ORANGE, values: reports.map((report) => report.metrics.auc) },
          ]}
        />
        <LineChart
          title="Loss"
          rounds={rounds}
          domain={[0, Math.max(1, Math.ceil(Math.max(...losses) * 10) / 10)]}
          format={(value) => value.toFixed(2)}
          series={[{ name: 'Loss', color: BLUE, values: losses }]}
        />
      </section>

      <section className="card">
        <h2>Rounds</h2>
        <table className="table">
          <thead>
            <tr>
              <th>Round</th>
              <th>Loss</th>
              <th>Accuracy</th>
              <th>Balanced accuracy</th>
              <th>AUC</th>
              <th>OSCC recall</th>
              <th>Normal recall</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {reports.map((report) => (
              <React.Fragment key={report.round}>
                <tr>
                  <td>{report.round}</td>
                  <td>{decimal(report.metrics.loss)}</td>
                  <td>{percent(report.metrics.accuracy)}</td>
                  <td>{percent(balancedAccuracy(report.confusion_matrix))}</td>
                  <td>{decimal(report.metrics.auc)}</td>
                  <td>{percent(positiveRecall(report.confusion_matrix))}</td>
                  <td>{percent(classRecall(report.confusion_matrix, 0))}</td>
                  <td className="right">
                    <button
                      className="button button-ghost"
                      aria-expanded={expanded === report.round}
                      onClick={() => setExpanded(expanded === report.round ? null : report.round)}
                    >
                      {expanded === report.round ? 'Hide details' : 'Details'}
                    </button>
                  </td>
                </tr>
                {expanded === report.round && (
                  <tr className="details">
                    <td colSpan="8">
                      <div className="details-grid">
                        <div>
                          <h4>Classification report</h4>
                          <pre>{report.report}</pre>
                        </div>
                        <ConfusionMatrix matrix={report.confusion_matrix} />
                      </div>
                      <PerHospital report={report} />
                      <TunedThreshold report={report} />
                    </td>
                  </tr>
                )}
              </React.Fragment>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  );
}

export default Results;
