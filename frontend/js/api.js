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
    if (data && data.detail && typeof data.detail.message === 'string') return data.detail.message;
    if (status === 413) return 'The file is too large.';
    if (data && Array.isArray(data.detail)) {
      return data.detail.map((e) => {
        const field = Array.isArray(e.loc) ? e.loc[e.loc.length - 1] : '';
        return field ? `${field}: ${e.msg}` : e.msg;
      }).join('. ');
    }
    if (status === 429) return 'Too many attempts. Please wait a minute and try again.';
    return `Request failed (${status})`;
  }

  async function raw(path, { method = 'GET', body, form, binary = false } = {}) {
    const headers = {};
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
    const res = await fetch(path, {
      method,
      headers,
      body: form || (body !== undefined ? JSON.stringify(body) : undefined),
      credentials: 'same-origin',
    });
    if (binary && res.ok) return { res, data: await res.blob() };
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

  /** Fetch a protected file as a Blob (the Authorization header cannot be sent by a plain link). */
  async function blob(path) {
    return request(path, { binary: true });
  }

  async function download(path, filename) {
    const data = await blob(path);
    const url = URL.createObjectURL(data);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename || 'download';
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  }

  return { request, refresh, setSession, logout, blob, download };
})();
