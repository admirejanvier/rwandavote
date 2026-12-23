const API_BASE = (import.meta.env.VITE_API_URL || '/api').replace(/\/+$/, '');
let refreshPromise;

export function getToken() {
  return localStorage.getItem('rwandavote_access');
}

export function getRefreshToken() {
  return localStorage.getItem('rwandavote_refresh');
}

export function saveTokens(access, refresh) {
  localStorage.setItem('rwandavote_access', access);
  if (refresh) localStorage.setItem('rwandavote_refresh', refresh);
}

export function clearTokens() {
  localStorage.removeItem('rwandavote_access');
  localStorage.removeItem('rwandavote_refresh');
}

function expireSession() {
  clearTokens();
  window.dispatchEvent(new Event('rwandavote:session-expired'));
}

function errorMessage(payload, fallback) {
  if (typeof payload === 'string') return payload;
  if (payload?.detail) return String(payload.detail);
  if (payload?.message) return String(payload.message);

  if (payload && typeof payload === 'object') {
    const messages = Object.entries(payload).flatMap(([field, value]) => {
      const details = Array.isArray(value) ? value : [value];
      return details.flatMap((detail) => {
        if (typeof detail === 'string') {
          return [`${field === 'non_field_errors' ? '' : `${field.replaceAll('_', ' ')}: `}${detail}`];
        }
        if (detail && typeof detail === 'object') return [errorMessage(detail, '')];
        return [];
      });
    });
    if (messages.length) return messages.join(' ');
  }

  return fallback;
}

async function readResponse(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return text;
  }
}

export class ApiError extends Error {
  constructor(message, statusCode, payload) {
    super(message);
    this.name = 'ApiError';
    this.status = statusCode;
    this.payload = payload;
  }
}

async function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const refresh = getRefreshToken();
      if (!refresh) {
        expireSession();
        return null;
      }

      try {
        const response = await fetch(`${API_BASE}/auth/refresh/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh }),
        });
        const payload = await readResponse(response);
        if (!response.ok || !payload?.access) {
          expireSession();
          return null;
        }
        saveTokens(payload.access, payload.refresh || refresh);
        return payload.access;
      } catch (error) {
        throw error;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

async function sendRequest(path, options, token) {
  const headers = {
    ...(options.body && !(options.body instanceof FormData)
      ? { 'Content-Type': 'application/json' }
      : {}),
    ...(options.headers || {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  return { response, payload: await readResponse(response) };
}

export async function apiRequest(path, options = {}, token = getToken()) {
  let { response, payload } = await sendRequest(path, options, token);

  if (response.status === 401 && token && path !== '/auth/refresh/') {
    const newToken = await refreshAccessToken();
    if (newToken) {
      ({ response, payload } = await sendRequest(path, options, newToken));
      if (response.status === 401) expireSession();
    }
  }

  if (!response.ok) {
    const fallback = response.status === 429
      ? 'Too many attempts. Please wait a while and try again.'
      : 'Request failed.';
    throw new ApiError(
      response.status === 429 ? fallback : errorMessage(payload, fallback),
      response.status,
      payload
    );
  }

  return payload;
}

export async function apiDownload(path, token = getToken()) {
  const send = (accessToken) => fetch(`${API_BASE}${path}`, {
    headers: accessToken
      ? { Authorization: ['Bear', 'er ', accessToken].join('') }
      : {},
  });
  let response = await send(token);

  if (response.status === 401 && token && path !== '/auth/refresh/') {
    const newToken = await refreshAccessToken();
    if (newToken) {
      response = await send(newToken);
      if (response.status === 401) expireSession();
    }
  }

  if (!response.ok) {
    const payload = await readResponse(response);
    const fallback = response.status === 429
      ? 'Too many attempts. Please wait a while and try again.'
      : 'Request failed.';
    throw new ApiError(
      response.status === 429 ? fallback : errorMessage(payload, fallback),
      response.status,
      payload
    );
  }
  return response.blob();
}
