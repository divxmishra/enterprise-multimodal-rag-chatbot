/* Small DOM helpers shared by every module. All text is set with textContent, never parsed as HTML. */
const UI = (() => {
  const $ = (id) => document.getElementById(id);

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = v;
      else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? '' : v);
    }
    for (const c of children.flat()) {
      if (c === null || c === undefined || c === false) continue;
      node.append(c instanceof Node ? c : document.createTextNode(String(c)));
    }
    return node;
  }

  function showError(node, message) {
    node.textContent = message || '';
    node.classList.toggle('hidden', !message);
  }

  function fmtDate(iso) {
    if (!iso) return '-';
    return new Date(iso).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  }

  function fmtSize(bytes) {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  }

  async function busy(button, fn) {
    button.disabled = true;
    try { return await fn(); } finally { button.disabled = false; }
  }

  function confirmAction(message) {
    return window.confirm(message);
  }

  function statusBadge(status) {
    return el('span', { class: `badge badge-${status}`, text: status.replace('_', ' ') });
  }

  const ROLE_LABELS = {
    super_admin: 'Super Admin', org_admin: 'Organization Admin', dept_admin: 'Department Admin', employee: 'Employee',
  };
  const roleText = (roles) => roles.map((r) => ROLE_LABELS[r] || r).join(', ');

  /** Shared state filled by app.js after sign-in. */
  const state = { user: null, perms: new Set(), departments: [] };

  return { $, el, showError, fmtDate, fmtSize, busy, confirmAction, statusBadge, roleText, ROLE_LABELS, state };
})();
