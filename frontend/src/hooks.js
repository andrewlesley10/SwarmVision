import { useEffect, useRef, useState } from 'react';
import { get } from './api';

// Fetch `path` now and then every `interval` ms. Returns { data, error }.
export function usePolling(path, interval) {
  const [result, setResult] = useState({ data: null, error: null });

  useEffect(() => {
    let active = true;
    const load = async () => {
      try {
        const data = await get(path);
        if (active) setResult({ data, error: null });
      } catch (error) {
        if (active) setResult((previous) => ({ data: previous.data, error: error.message }));
      }
    };
    load();
    const timer = setInterval(load, interval);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [path, interval]);

  return result;
}

const MAX_LINES = 5000;

// Follow one process log, fetching only the lines not seen yet.
export function useLogs(source, basePath = '/api/logs') {
  const [lines, setLines] = useState([]);
  const cursor = useRef({ next: 0, startedAt: null });

  useEffect(() => {
    let active = true;
    cursor.current = { next: 0, startedAt: null };
    setLines([]);

    const load = async () => {
      try {
        const { next, startedAt } = cursor.current;
        const data = await get(`${basePath}?source=${source}&after=${next}`);
        if (!active) return;
        if (data.started_at !== startedAt) {
          // The process was (re)started: its log begins again from the first line.
          cursor.current = { next: next === 0 ? data.next : 0, startedAt: data.started_at };
          setLines(next === 0 ? data.lines.slice(-MAX_LINES) : []);
          return;
        }
        if (data.lines.length) {
          cursor.current.next = data.next;
          setLines((previous) => [...previous, ...data.lines].slice(-MAX_LINES));
        }
      } catch {
        // The state poll reports connection problems.
      }
    };
    load();
    const timer = setInterval(load, 1500);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [source, basePath]);

  return lines;
}

// Light or dark theme: remembered between visits, defaults to the system setting.
export function useTheme() {
  const [theme, setTheme] = useState(() => {
    const stored = window.localStorage.getItem('swarmvision-theme');
    if (stored === 'light' || stored === 'dark') return stored;
    return window.matchMedia?.('(prefers-color-scheme: light)').matches ? 'light' : 'dark';
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem('swarmvision-theme', theme);
  }, [theme]);

  return [theme, () => setTheme((current) => (current === 'dark' ? 'light' : 'dark'))];
}
