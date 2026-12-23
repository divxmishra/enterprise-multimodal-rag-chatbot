/*
 * API client. The access token lives only in memory; the refresh token is an HttpOnly
 * cookie the browser sends to /api/auth/* automatically. On page load (or a 401) we call
 * /api/auth/refresh to get a fresh access token.
 */
const Api = (() => {
  let accessToken = null;
  let refreshing = null;

  function errorMessage(data, status) {
    if (data && typeof data.detail === 'string') return data.detail;
    if (data && Array.isArray(data.detail)) {
      return data.detail.map((e) => {
        const field = Array.isArray(e.loc) ? e.loc[e.loc.length - 1] : '';
        return field ? `${field}: ${e.msg}` : e.msg;
      }).join('. ');
    }
    if (status === 429) return 'Too many attempts. Please wait a minute and try again.';
    return `Request failed (${status})`;
  }

  async function raw(path, { method = 'GET', body } = {}) {
    const headers = {};
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
    const res = await fetch(path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: 'same-origin',
    });
    const data = res.status === 204 ? null : await res.json().catch(() => null);
    return { res, data };
  }

  function refresh() {
    if (!refreshing) {
      refreshing = raw('/api/auth/refresh', { method: 'POST' })
        .then(({ res, data }) => {
          accessToken = res.ok ? data.access_token : null;
          return res.ok ? data : null;
        })
        .catch(() => null)
        .finally(() => { refreshing = null; });
    }
    return refreshing;
  }

  async function request(path, options = {}) {
    let { res, data } = await raw(path, options);
    if (res.status === 401 && !path.startsWith('/api/auth/') && (await refresh())) {
      ({ res, data } = await raw(path, options));
    }
    if (!res.ok) {
      const err = new Error(errorMessage(data, res.status));
      err.status = res.status;
      throw err;
    }
    return data;
  }

  function setSession(data) { accessToken = data.access_token; }

  async function logout() {
    try { await raw('/api/auth/logout', { method: 'POST' }); } finally { accessToken = null; }
  }

  return { request, refresh, setSession, logout };
})();
