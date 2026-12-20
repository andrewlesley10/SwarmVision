import React, { useState } from 'react';
import Overview from './Overview';
import LogsPanel from './LogsPanel';
import Results from './Results';
import AuditTrail from './AuditTrail';

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'logs', label: 'Logs' },
  { id: 'results', label: 'Results' },
  { id: 'audit', label: 'Audit trail' },
];

// The four views of one run. Used for the live run and for a saved one.
function RunView({ state, reports, logsPath, auditPath, live = false }) {
  const [tab, setTab] = useState('overview');
  return (
    <div className="content">
      <nav className="tabs" role="tablist" aria-label="Views">
        {TABS.map((item) => (
          <button
            key={item.id}
            role="tab"
            aria-selected={tab === item.id}
            className={tab === item.id ? 'active' : ''}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </nav>
      {tab === 'overview' && <Overview state={state} live={live} />}
      {tab === 'logs' && <LogsPanel basePath={logsPath} state={state} />}
      {tab === 'results' && <Results reports={reports} />}
      {tab === 'audit' && <AuditTrail path={auditPath} />}
    </div>
  );
}

export default RunView;
