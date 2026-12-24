/* Admin: users, roles, departments, processing jobs, audit log. The server enforces every rule. */
const Admin = (() => {
  const { $, el, showError, fmtDate, statusBadge, roleText, ROLE_LABELS } = UI;
  const has = (p) => UI.state.perms.has(p);

  function assignableRoles() {
    const roles = ['employee', 'dept_admin', 'org_admin'];
    if (UI.state.user.roles.includes('super_admin')) roles.push('super_admin');
    return roles;
  }

  function roleSelect(selected) {
    return el('select', { 'aria-label': 'Role' },
      assignableRoles().map((r) => el('option', { value: r, text: ROLE_LABELS[r], selected: r === selected })));
  }

  async function loadUsers() {
    showError($('user-error'), '');
    let users;
    try { users = await Api.request('/api/admin/users?limit=200'); } catch (err) { showError($('user-error'), err.message); return; }
    $('user-count').textContent = `${users.length} ${users.length === 1 ? 'person' : 'people'}`;
    const canManage = has('users:manage') && has('roles:assign');
    $('user-rows').replaceChildren(...users.map((u) => {
      const self = u.id === UI.state.user.id;
      const actions = [];
      if (canManage && !self) {
        const sel = roleSelect(u.roles[0]);
        actions.push(sel, el('button', { type: 'button', class: 'outline small-btn', text: 'Save role',
          onclick: (e) => UI.busy(e.target, () => patch(u.id, { roles: [sel.value] })) }));
        actions.push(el('button', { type: 'button', class: `outline small-btn ${u.is_active ? 'danger' : ''}`,
          text: u.is_active ? 'Deactivate' : 'Activate',
          onclick: (e) => {
            if (u.is_active && !UI.confirmAction(`Deactivate ${u.name}? They will be signed out everywhere.`)) return;
            UI.busy(e.target, () => patch(u.id, { is_active: !u.is_active }));
          } }));
      }
      return el('tr', {},
        el('td', { text: u.name + (self ? ' (you)' : '') }), el('td', { text: u.email }), el('td', { text: roleText(u.roles) }),
        el('td', { text: u.department ? u.department.name : '-' }),
        el('td', {}, statusBadge(u.is_active ? 'active' : 'inactive')),
        el('td', { class: 'row-actions' }, actions));
    }));
  }

  async function patch(id, body) {
    try {
      await Api.request(`/api/admin/users/${id}`, { method: 'PATCH', body });
      await loadUsers();
    } catch (err) { showError($('user-error'), err.message); }
  }

  async function createUser(e) {
    e.preventDefault();
    const form = e.target;
    if (!form.reportValidity()) return;
    const f = (n) => form.elements.namedItem(n).value.trim();
    const body = { name: f('name'), email: f('email'), password: form.elements.namedItem('password').value,
      designation: f('designation'), roles: [f('role')] };
    if (f('department_id')) body.department_id = f('department_id');
    await UI.busy(form.querySelector('button'), async () => {
      try {
        await Api.request('/api/admin/users', { method: 'POST', body });
        form.reset();
        showError($('user-error'), '');
        await loadUsers();
      } catch (err) { showError($('user-error'), err.message); }
    });
  }

  async function loadDepartments() {
    const depts = await Api.request('/api/departments');
    UI.state.departments = depts;
    document.querySelectorAll('.dept-select').forEach((sel) => {
      const value = sel.value;
      sel.replaceChildren(el('option', { value: '', text: 'None' }), ...depts.map((d) => el('option', { value: d.id, text: d.name })));
      sel.value = value;
    });
    const canManage = has('departments:manage');
    $('dept-list').replaceChildren(...(depts.length ? depts.map((d) => el('li', { class: 'chip' }, d.name,
      canManage ? el('button', { type: 'button', class: 'chip-x', 'aria-label': `Delete ${d.name}`, text: '×',
        onclick: async () => {
          if (!UI.confirmAction(`Delete the ${d.name} department? Its members will be unassigned.`)) return;
          try { await Api.request(`/api/departments/${d.id}`, { method: 'DELETE' }); await loadDepartments(); } catch (err) {
            showError($('dept-error'), err.message);
          }
        } }) : null)) : [el('li', { class: 'muted', text: 'No departments yet.' })]));
    return depts;
  }

  async function createDepartment(e) {
    e.preventDefault();
    const form = e.target;
    if (!form.reportValidity()) return;
    try {
      await Api.request('/api/departments', { method: 'POST', body: { name: form.elements.namedItem('name').value.trim() } });
      form.reset();
      showError($('dept-error'), '');
      await loadDepartments();
    } catch (err) { showError($('dept-error'), err.message); }
  }

  async function loadJobs() {
    try {
      const jobs = await Api.request('/api/admin/jobs?limit=100');
      $('job-rows').replaceChildren(...(jobs.length ? jobs.map((j) => el('tr', {},
        el('td', {}, el('button', { type: 'button', class: 'linkish', text: j.document_title || j.document_id,
          onclick: () => Documents.open(j.document_id) })),
        el('td', { text: `v${j.version}` }), el('td', {}, statusBadge(j.status)),
        el('td', { text: `${j.attempts}/${j.max_attempts}` }), el('td', { class: 'small', text: j.last_error || '-' }),
        el('td', { text: fmtDate(j.created_at) }))) : [el('tr', {}, el('td', { colspan: 6, class: 'muted', text: 'No jobs yet.' }))]));
      showError($('job-error'), '');
    } catch (err) { showError($('job-error'), err.message); }
  }

  async function loadAudit() {
    try {
      const rows = await Api.request('/api/admin/audit-logs?limit=200');
      $('audit-rows').replaceChildren(...rows.map((r) => el('tr', {},
        el('td', { text: fmtDate(r.created_at) }), el('td', { text: r.action }),
        el('td', { class: 'small', text: r.target_type ? `${r.target_type} ${r.target_id || ''}` : '-' }),
        el('td', { text: r.ip_address || '-' }))));
      showError($('audit-error'), '');
    } catch (err) { showError($('audit-error'), err.message); }
  }

  function switchTab(name) {
    document.querySelectorAll('.admin-tabs .tab').forEach((t) => t.classList.toggle('active', t.dataset.tab === name));
    document.querySelectorAll('.admin-tab').forEach((p) => p.classList.toggle('hidden', p.id !== `tab-${name}`));
    if (name === 'users') loadUsers();
    if (name === 'departments') loadDepartments();
    if (name === 'jobs') loadJobs();
    if (name === 'audit') loadAudit();
  }

  function init() {
    $('user-form').addEventListener('submit', createUser);
    $('dept-form').addEventListener('submit', createDepartment);
    $('refresh-jobs').addEventListener('click', loadJobs);
    $('refresh-audit').addEventListener('click', loadAudit);
    document.querySelectorAll('.admin-tabs .tab').forEach((t) => t.addEventListener('click', () => switchTab(t.dataset.tab)));
  }

  function show() {
    const tabs = { users: has('users:read'), departments: true, jobs: has('documents:manage'), audit: has('audit:read') };
    document.querySelectorAll('.admin-tabs .tab').forEach((t) => t.classList.toggle('hidden', !tabs[t.dataset.tab]));
    $('user-form').classList.toggle('hidden', !has('users:manage'));
    $('dept-form').classList.toggle('hidden', !has('departments:manage'));
    const roleSel = $('user-form').querySelector('.role-select');
    roleSel.replaceChildren(...assignableRoles().map((r) => el('option', { value: r, text: ROLE_LABELS[r] })));
    switchTab(Object.keys(tabs).find((k) => tabs[k]));
  }

  return { init, show, loadDepartments };
})();
