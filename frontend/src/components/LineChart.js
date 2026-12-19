import React, { useState } from 'react';

const WIDTH = 560;
const HEIGHT = 240;
const MARGIN = { top: 16, right: 76, bottom: 30, left: 44 };

// Line chart over rounds. `series` is [{ name, color, values }], one value per round.
function LineChart({ title, rounds, series, domain, format }) {
  const [hover, setHover] = useState(null);
  const innerWidth = WIDTH - MARGIN.left - MARGIN.right;
  const innerHeight = HEIGHT - MARGIN.top - MARGIN.bottom;
  const [min, max] = domain;

  const x = (index) => MARGIN.left + (rounds.length > 1 ? (index / (rounds.length - 1)) * innerWidth : innerWidth / 2);
  const y = (value) => MARGIN.top + (1 - (value - min) / (max - min)) * innerHeight;
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((step) => min + step * (max - min));

  const onMove = (event) => {
    const box = event.currentTarget.getBoundingClientRect();
    const position = ((event.clientX - box.left) / box.width) * WIDTH;
    const ratio = (position - MARGIN.left) / innerWidth;
    const index = Math.round(ratio * (rounds.length - 1));
    setHover(Math.max(0, Math.min(rounds.length - 1, index)));
  };

  // Place end labels, nudging apart any that would overlap.
  const last = rounds.length - 1;
  const labels = series
    .map((item) => ({ name: item.name, y: y(item.values[last]) }))
    .sort((a, b) => a.y - b.y);
  for (let i = 1; i < labels.length; i += 1) {
    if (labels[i].y - labels[i - 1].y < 14) labels[i].y = labels[i - 1].y + 14;
  }

  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      <div className="chart-plot">
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={`${title} per round`}
          onMouseMove={onMove}
          onMouseLeave={() => setHover(null)}
        >
          {ticks.map((tick) => (
            <g key={tick}>
              <line className="grid" x1={MARGIN.left} x2={WIDTH - MARGIN.right} y1={y(tick)} y2={y(tick)} />
              <text className="tick" x={MARGIN.left - 8} y={y(tick)} textAnchor="end" dominantBaseline="middle">
                {format(tick)}
              </text>
            </g>
          ))}
          {rounds.map((round, index) => (
            <text key={round} className="tick" x={x(index)} y={HEIGHT - 8} textAnchor="middle">
              {round}
            </text>
          ))}
          {hover != null && (
            <line className="crosshair" x1={x(hover)} x2={x(hover)} y1={MARGIN.top} y2={MARGIN.top + innerHeight} />
          )}
          {series.map((item) => (
            <g key={item.name}>
              <polyline
                fill="none"
                stroke={item.color}
                strokeWidth="2"
                strokeLinejoin="round"
                strokeLinecap="round"
                points={item.values.map((value, index) => `${x(index)},${y(value)}`).join(' ')}
              />
              {item.values.map((value, index) => (
                <circle
                  key={index}
                  className="marker"
                  cx={x(index)}
                  cy={y(value)}
                  r={hover === index ? 5 : 4}
                  fill={item.color}
                />
              ))}
            </g>
          ))}
          {labels.map((label) => (
            <text key={label.name} className="end-label" x={WIDTH - MARGIN.right + 10} y={label.y} dominantBaseline="middle">
              {label.name}
            </text>
          ))}
        </svg>
        {hover != null && (
          <div
            className="tooltip"
            style={{ left: `${(x(hover) / WIDTH) * 100}%` }}
            data-side={hover > rounds.length / 2 ? 'left' : 'right'}
          >
            <strong>Round {rounds[hover]}</strong>
            {series.map((item) => (
              <span key={item.name}>
                <i style={{ background: item.color }} />
                {item.name} <b>{format(item.values[hover])}</b>
              </span>
            ))}
          </div>
        )}
      </div>
      <span className="axis-title">Round</span>
    </figure>
  );
}

export default LineChart;
