/**
 * Client for the CARE FastAPI backend (backend/app). In development, Vite proxies /api and
 * /openapi.json to http://127.0.0.1:8000 (see vite.config.js). Set VITE_CARE_API_BASE to call
 * another origin; the backend must then allow that origin through CARE_CORS_ORIGINS.
 *
 * Endpoints (see http://127.0.0.1:8000/docs):
 *   POST /api/predict    { model?, patient: { ...73 inputs } } -> prediction
 *   GET  /api/models     five models, hyperparameters, CV ROC-AUC, thresholds
 *   GET  /api/metrics    saved test-set metrics, both thresholds + clinical rule
 *   GET  /api/dashboard  chart data (pie chart, comparison, ROC, confusion, FN)
 *   GET  /api/health     service status
 *   GET  /openapi.json   field definitions of the 73 prediction inputs
 */

const BASE = (import.meta.env.VITE_CARE_API_BASE ?? '').replace(/\/$/, '');

export class CareApiError extends Error {
  constructor(message, status, errors = []) {
    super(message);
    this.name = 'CareApiError';
    this.status = status;
    this.errors = errors;            // [{ field, message, type }] for 422 responses
  }
}

async function request(path, options = {}) {
  let response;
  try {
    response = await fetch(`${BASE}${path}`, {
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      ...options,
    });
  } catch (err) {
    if (err?.name === 'AbortError') throw err;
    throw new CareApiError('Cannot reach the CARE backend. Is it running on port 8000?', 0);
  }
  const body = await response.json().catch(() => null);
  // The Vite dev proxy answers an empty 5xx when nothing listens on port 8000; the backend's
  // own errors always carry a JSON body. Report the former as "backend unreachable".
  if (!response.ok && body === null && response.status >= 500) {
    throw new CareApiError('Cannot reach the CARE backend. Is it running on port 8000?', 0);
  }
  if (!response.ok) {
    const detail = typeof body?.detail === 'string' ? body.detail : `Request failed (HTTP ${response.status})`;
    throw new CareApiError(detail, response.status, Array.isArray(body?.errors) ? body.errors : []);
  }
  if (body === null) throw new CareApiError('The backend returned an unreadable response.', response.status);
  return body;
}

export const getHealth = (opts) => request('/api/health', opts);
export const getModels = (opts) => request('/api/models', opts);
export const getMetrics = (opts) => request('/api/metrics', opts);
export const getDashboard = (opts) => request('/api/dashboard', opts);
export const getOpenApi = (opts) => request('/openapi.json', opts);

/** When model is omitted the server uses the recommended model from its saved model index. */
export const predict = (patient, model, opts = {}) =>
  request('/api/predict', {
    method: 'POST',
    body: JSON.stringify(model ? { model, patient } : { patient }),
    ...opts,
  });
