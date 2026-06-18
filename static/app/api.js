// api.js - API fetch helpers

export function getCsrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  return meta ? meta.getAttribute('content') : '';
}

export async function apiFetch(url, options = {}) {
  const token = getCsrfToken();
  const headers = new Headers(options.headers || {});
  if (token) headers.set('X-CSRF-Token', token);
  if (!headers.has('Content-Type') && options.body) headers.set('Content-Type', 'application/json');
  return fetch(url, { ...options, headers, credentials: 'same-origin' });
}