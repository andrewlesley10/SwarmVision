import React, { useEffect, useState } from 'react';
import Header from './components/Header';
import Pipeline from './components/Pipeline';
import RunView from './components/RunView';
import History from './components/History';
import HowItWorks from './components/HowItWorks';
import { usePolling, useTheme } from './hooks';

const PAGES = [
  { id: 'runs', label: 'Run' },
  { id: 'history', label: 'History' },
  { id: 'how-it-works', label: 'How it works' },
];

// "#/history/20261219-145258" -> { page: "history", detail: "20261219-145258" }
function readRoute() {
  const [page, detail] = window.location.hash.replace(/^#\//, '').split('/');
  return PAGES.some((item) => item.id === page) ? { page, detail } : { page: 'runs', detail: undefined };
}

function LiveRun({ state, onError }) {
  const { data: reportData } = usePolling('/api/reports', 4000);
  return (
    <main className="layout">
      <aside>
        <Pipeline state={state} onError={onError} />
      </aside>
      <RunView state={state} reports={reportData?.reports || []} logsPath="/api/logs" auditPath="/api/audit" live />
    </main>
  );
}

function App() {
  const [route, setRoute] = useState(readRoute);
  const { data: state, error: apiError } = usePolling('/api/state', 2000);
  const [error, setError] = useState(null);
  const [theme, toggleTheme] = useTheme();

  useEffect(() => {
    const onHashChange = () => setRoute(readRoute());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  const services = state?.services;
  const missing = [];
  if (services && !services.chain.ok) missing.push('the local chain (`make chain`)');
  if (services && !services.ipfs.ok) missing.push('IPFS (`make ipfs`)');

  return (
    <div className="app">
      <Header
        state={state}
        apiError={apiError}
        theme={theme}
        onToggleTheme={toggleTheme}
        pages={PAGES}
        page={route.page}
      />

      {apiError && <div className="banner banner-bad">{apiError}</div>}
      {route.page === 'runs' && !apiError && missing.length > 0 && (
        <div className="banner banner-warn">Not running: {missing.join(' and ')}. Start them in separate terminals.</div>
      )}
      {route.page === 'runs' && error && (
        <div className="banner banner-bad" role="alert">
          <span>{error}</span>
          <button className="button button-ghost" onClick={() => setError(null)}>
            Dismiss
          </button>
        </div>
      )}

      {route.page === 'runs' && <LiveRun state={state} onError={setError} />}
      {route.page === 'history' && (
        <main>
          <History runId={route.detail} />
        </main>
      )}
      {route.page === 'how-it-works' && (
        <main>
          <HowItWorks />
        </main>
      )}
    </div>
  );
}

export default App;
