export const percent = (value) => (value == null ? '–' : `${(value * 100).toFixed(1)}%`);

export const decimal = (value, digits = 3) => (value == null ? '–' : value.toFixed(digits));

export const shortHash = (hash) => (hash ? `${hash.slice(0, 8)}…${hash.slice(-6)}` : '–');

export function duration(seconds) {
  if (seconds == null) return '–';
  const total = Math.floor(seconds);
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const rest = total % 60;
  if (hours) return `${hours}h ${String(minutes).padStart(2, '0')}m`;
  if (minutes) return `${minutes}m ${String(rest).padStart(2, '0')}s`;
  return `${rest}s`;
}

export const clockTime = (epochSeconds) =>
  new Date(epochSeconds * 1000).toLocaleTimeString([], { hour12: false });

export const STAGE_LABELS = {
  idle: 'Idle',
  initialising: 'Initialising network',
  ready: 'Network ready',
  hospitals_joined: 'Hospitals joined',
  training: 'Training',
  completed: 'Completed',
  failed: 'Failed',
  stopped: 'Stopped',
};

// Recall on the positive (OSCC) class from a [[tn, fp], [fn, tp]] matrix.
export function positiveRecall(matrix) {
  if (!matrix) return null;
  const [falseNegatives, truePositives] = matrix[1];
  const total = falseNegatives + truePositives;
  return total ? truePositives / total : null;
}

export const dateTime = (epochSeconds) =>
  epochSeconds
    ? new Date(epochSeconds * 1000).toLocaleString([], {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      })
    : '–';
