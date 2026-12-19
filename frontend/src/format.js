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

// Recall of one class (0 = Normal, 1 = OSCC) from a [[tn, fp], [fn, tp]] matrix.
export function classRecall(matrix, index) {
  if (!matrix) return null;
  const total = matrix[index][0] + matrix[index][1];
  return total ? matrix[index][index] / total : null;
}

export const positiveRecall = (matrix) => classRecall(matrix, 1);

// Mean of the two class recalls: 50% for a model that always gives one answer.
export function balancedAccuracy(matrix) {
  const normal = classRecall(matrix, 0);
  const oscc = classRecall(matrix, 1);
  return normal == null || oscc == null ? null : (normal + oscc) / 2;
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
