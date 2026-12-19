// Base URL of the Flask API. Override with REACT_APP_API_URL at build time.
// The production build is served by the API itself, so it uses the same origin.
export const API_URL =
  process.env.REACT_APP_API_URL ??
  (process.env.NODE_ENV === 'development' ? 'http://localhost:5003' : '');

async function request(path, options) {
  let response;
  try {
    response = await fetch(`${API_URL}${path}`, options);
  } catch {
    throw new Error('The dashboard API is not reachable. Start it with `make backend`.');
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(body.message || `Request failed (${response.status})`);
  }
  return body;
}

export const get = (path) => request(path);

export const post = (path, body) =>
  request(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body || {}),
  });
