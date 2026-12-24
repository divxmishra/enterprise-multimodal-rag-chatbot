/* App shell: session, navigation (hash routes), overview. */
(function () {
  const { $, showError, roleText } = UI;
  const VIEWS = ['overview', 'chat', 'documents', 'admin'];

  function isAdmin() {
    const p = UI.state.perms;
    return p.has('users:read') || p.has('documents:manage') || p.has('audit:read') || p.has('departments:manage');
  }

  function route() {
    if (!UI.state.user) return;
    let view = location.hash.replace('#/', '') || 'overview';
    if (!VIEWS.includes(view) || (view === 'admin' && !isAdmin())) view = 'overview';
    if (view === 'chat' && !UI.state.perms.has('chat:use')) view = 'overview';
    VIEWS.forEach((v) => $(`view-${v}`).classList.toggle('hidden', v !== view));
    document.querySelectorAll('#nav a').forEach((a) => {
      const on = a.dataset.view === view;
      a.classList.toggle('selected', on);
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    if (view === 'overview') overview();
    if (view === 'chat') Chat.show();
    if (view === 'documents') Documents.show();
    if (view === 'admin') Admin.show();
  }

  async function overview() {
    const u = UI.state.user;
    $('org-name').textContent = u.organization.name;
    $('user-roles').textContent = roleText(u.roles);
    $('user-dept').textContent = u.department ? u.department.name : 'Not assigned';
    Api.request('/api/documents?limit=1').then((d) => { $('doc-count').textContent = String(d.total); }).catch(() => {});
    if (UI.state.perms.has('chat:use')) {
      Chat.loadList().then((c) => { $('conv-count').textContent = String(c.length); }).catch(() => {});
    }
    try {
      const [db, svc] = await Promise.all([
        fetch('/api/health/database').then((r) => r.json()),
        fetch('/api/health/services').then((r) => r.json()),
      ]);
      const parts = [
        `Database ${db.status}${db.pgvector ? ' · pgvector on' : ''}`,
        `Storage ${svc.storage.configured ? (svc.storage.reachable ? 'ready' : 'unreachable') : 'not configured'}`,
        `Gemini ${svc.gemini.configured ? 'configured' : 'not configured'}`,
      ];
      $('sys-status').textContent = parts.join(' · ');
    } catch {
      $('sys-status').textContent = 'Status check failed';
    }
  }

  function start(user) {
    UI.state.user = user;
    UI.state.perms = new Set(user.permissions);
    $('greeting').textContent = `Welcome, ${user.name}`;
    $('logout').classList.remove('hidden');
    $('demo-banner').classList.toggle('hidden', !user.is_demo);
    document.querySelectorAll('.needs-auth').forEach((a) => a.classList.remove('hidden'));
    if (!UI.state.perms.has('chat:use')) document.querySelector('[data-view=chat]').classList.add('hidden');
    document.querySelectorAll('.needs-admin').forEach((a) => a.classList.toggle('hidden', !isAdmin()));
    Chat.init();
    Documents.init();
    Admin.init();
    Admin.loadDepartments().catch(() => {}).finally(route);
    window.addEventListener('hashchange', route);
  }

  function showPublic() {
    $('public-view').classList.remove('hidden');
    document.querySelector('[data-view=overview]').classList.add('selected');
  }

  $('explore').addEventListener('click', async (e) => {
    e.target.disabled = true;
    try {
      Api.setSession(await Api.request('/api/auth/demo', { method: 'POST' }));
      location.hash = '#/chat';
      location.reload();
    } catch (err) {
      showError($('public-error'), err.message);
      e.target.disabled = false;
    }
  });

  $('logout').addEventListener('click', async () => {
    await Api.logout();
    location.href = '/';
  });

  Api.refresh().then((session) => (session ? start(session.user) : showPublic()));
})();
