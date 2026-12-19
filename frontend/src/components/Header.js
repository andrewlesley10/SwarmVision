import React from 'react';
import { shortHash, STAGE_LABELS } from '../format';

export function Logo({ size = 34 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" role="img" aria-label="SwarmVision logo">
      <rect width="64" height="64" rx="14" fill="#101418" />
      <g stroke="#338ced" strokeWidth="2.5" strokeLinecap="round">
        <line x1="32" y1="32" x2="32" y2="13" />
        <line x1="32" y1="32" x2="48.5" y2="41.5" />
        <line x1="32" y1="32" x2="15.5" y2="41.5" />
      </g>
      <path
        d="M32 13 48.5 41.5H15.5Z"
        fill="none"
        stroke="#338ced"
        strokeOpacity=".35"
        strokeWidth="2"
        strokeLinejoin="round"
      />
      <circle cx="32" cy="13" r="5.5" fill="#338ced" />
      <circle cx="48.5" cy="41.5" r="5.5" fill="#338ced" />
      <circle cx="15.5" cy="41.5" r="5.5" fill="#338ced" />
      <circle cx="32" cy="32" r="7" fill="#101418" stroke="#efefef" strokeWidth="2.5" />
      <circle cx="32" cy="32" r="2.5" fill="#efefef" />
    </svg>
  );
}

const ICON = {
  width: 18,
  height: 18,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  strokeWidth: 2,
  strokeLinecap: 'round',
  strokeLinejoin: 'round',
  'aria-hidden': true,
};

function SunIcon() {
  return (
    <svg {...ICON}>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg {...ICON}>
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  );
}

function Chip({ label, value, tone }) {
  return (
    <div className="chip">
      <span className={`dot dot-${tone}`} aria-hidden="true" />
      <span className="chip-label">{label}</span>
      <span className="chip-value">{value}</span>
    </div>
  );
}

function Header({ state, apiError, theme, onToggleTheme, pages, page }) {
  const services = state?.services;
  const contract = state?.contract;
  return (
    <header className="header">
      <div className="brand">
        <Logo />
        <div>
          <h1>SwarmVision</h1>
          <p>Blockchain-coordinated federated learning</p>
        </div>
      </div>
      <nav className="menu" aria-label="Main">
        {pages.map((item) => (
          <a
            key={item.id}
            href={`#/${item.id}`}
            className={page === item.id ? 'active' : ''}
            aria-current={page === item.id ? 'page' : undefined}
          >
            {item.label}
          </a>
        ))}
      </nav>
      <div className="chips">
        <Chip label="API" value={apiError ? 'Offline' : 'Online'} tone={apiError ? 'bad' : 'good'} />
        <Chip
          label="Chain"
          value={services?.chain.ok ? `Block ${services.chain.block}` : 'Offline'}
          tone={services?.chain.ok ? 'good' : 'bad'}
        />
        <Chip
          label="IPFS"
          value={services?.ipfs.ok ? `v${services.ipfs.version}` : 'Offline'}
          tone={services?.ipfs.ok ? 'good' : 'bad'}
        />
        <Chip
          label="Contract"
          value={contract?.state ? `${contract.state} · ${shortHash(contract.address)}` : 'Not deployed'}
          tone={contract?.state ? 'good' : 'idle'}
        />
        <Chip
          label="Run"
          value={STAGE_LABELS[state?.stage] || '–'}
          tone={
            { training: 'live', initialising: 'live', hospitals_joined: 'live', failed: 'bad', completed: 'good' }[
              state?.stage
            ] || 'idle'
          }
        />
        <button
          className="theme-button"
          onClick={onToggleTheme}
          aria-label={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
          title={theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
        >
          {theme === 'dark' ? <SunIcon /> : <MoonIcon />}
        </button>
      </div>
    </header>
  );
}

export default Header;
