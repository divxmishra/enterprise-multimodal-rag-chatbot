(function () {
  const $ = (id) => document.getElementById(id);
  const ROLE_LABELS = {
    super_admin: 'Super Admin', org_admin: 'Organization Admin', dept_admin: 'Department Admin', employee: 'Employee',
  };
  const roleText = (roles) => roles.map((r) => ROLE_LABELS[r] || r).join(', ');

  function cell(text) {
    const td = document.createElement('td');
    td.textContent = text;
    return td;
  }

  function showError(el, message) {
    el.textContent = message || '';
    el.classList.toggle('hidden', !message);
  }

  async function check(url, id) {
    const el = $(id);
    el.textContent = 'Checking...';
    try {
      const res = await fetch(url);
      const data = await res.json();
      if (!res.ok) throw new Error(data.status || 'Request failed');
      el.textContent = data.pgvector === undefined ? data.status : `${data.status} · pgvector ${data.pgvector ? 'on' : 'off'}`;
    } catch (err) {
      el.textContent = 'Connection failed';
    }
  }
  $('check-api').addEventListener('click', () => check('/api/health', 'api-status'));
  $('check-db').addEventListener('click', () => check('/api/health/database', 'db-status'));

  async function loadUsers() {
    const users = await Api.request('/api/admin/users?limit=200');
    const body = $('user-rows');
    body.replaceChildren(...users.map((u) => {
      const tr = document.createElement('tr');
      tr.append(cell(u.name), cell(u.email), cell(roleText(u.roles)), cell(u.department ? u.department.name : '-'),
        cell(u.is_active ? 'Active' : 'Inactive'));
      return tr;
    }));
    $('user-count').textContent = `${users.length} ${users.length === 1 ? 'person' : 'people'}`;
  }

  async function loadDepartments() {
    const depts = await Api.request('/api/departments');
    const list = $('dept-list');
    if (!depts.length) {
      const li = document.createElement('li');
      li.className = 'muted';
      li.textContent = 'No departments yet.';
      list.replaceChildren(li);
      return;
    }
    list.replaceChildren(...depts.map((d) => {
      const li = document.createElement('li');
      li.className = 'chip';
      li.textContent = d.name;
      return li;
    }));
  }

  function showApp(user) {
    $('greeting').textContent = `Welcome, ${user.name}`;
    $('org-name').textContent = user.organization.name;
    $('user-roles').textContent = roleText(user.roles);
    $('user-dept').textContent = user.department ? user.department.name : 'Not assigned';
    $('app-view').classList.remove('hidden');
    $('logout').classList.remove('hidden');
    $('demo-banner').classList.toggle('hidden', !user.is_demo);

    const perms = new Set(user.permissions);
    if (perms.has('users:read')) {
      $('admin-panel').classList.remove('hidden');
      loadUsers().catch(() => {});
    }
    if (perms.has('departments:manage')) $('dept-form').classList.remove('hidden');
    loadDepartments().catch(() => {});
  }

  function showPublic() {
    $('public-view').classList.remove('hidden');
  }

  $('dept-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const form = e.target;
    if (!form.reportValidity()) return;
    showError($('dept-error'), '');
    try {
      await Api.request('/api/departments', { method: 'POST', body: { name: form.elements.namedItem('name').value.trim() } });
      form.reset();
      await loadDepartments();
    } catch (err) {
      showError($('dept-error'), err.message);
    }
  });

  $('explore').addEventListener('click', async (e) => {
    e.target.disabled = true;
    try {
      Api.setSession(await Api.request('/api/auth/demo', { method: 'POST' }));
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

  Api.refresh().then((session) => (session ? showApp(session.user) : showPublic()));
})();
