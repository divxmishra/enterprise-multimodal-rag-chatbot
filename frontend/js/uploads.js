/* Documents: upload, list, detail/preview, download, versions, access, reprocess, delete, search. */
const Documents = (() => {
  const { $, el, showError, fmtDate, fmtSize, statusBadge } = UI;
  const ACCESS = { organization: 'Organization', department: 'Department', restricted: 'Restricted' };
  let pollTimer = null;
  let openDoc = null;
  let objectUrl = null;

  function deptName(id) {
    const d = UI.state.departments.find((x) => x.id === id);
    return d ? d.name : 'department';
  }

  function accessText(d) {
    return d.visibility === 'department' ? `${ACCESS.department}: ${deptName(d.department_id)}` : ACCESS[d.visibility];
  }

  async function load() {
    showError($('doc-error'), '');
    const q = $('doc-search').value.trim();
    let data;
    try {
      data = await Api.request(`/api/documents?limit=200${q ? `&q=${encodeURIComponent(q)}` : ''}`);
    } catch (err) {
      showError($('doc-error'), err.message);
      return;
    }
    $('doc-empty').classList.toggle('hidden', data.items.length > 0);
    $('doc-rows').replaceChildren(...data.items.map((d) => el('tr', {},
      el('td', {}, el('button', { type: 'button', class: 'linkish', text: d.title, onclick: () => open(d.id) })),
      el('td', { text: d.file_type.toUpperCase() }),
      el('td', { text: accessText(d) }),
      el('td', {}, statusBadge(d.status), d.status_message ? el('div', { class: 'muted small', text: d.status_message }) : null),
      el('td', { text: `v${d.current_version}` }),
      el('td', { class: 'row-actions' },
        el('button', { type: 'button', class: 'outline small-btn', text: 'Download',
          onclick: (e) => UI.busy(e.target, () => Api.download(`/api/documents/${d.id}/download`, d.original_filename)
            .catch((err) => showError($('doc-error'), err.message))) }),
        d.can_manage ? el('button', { type: 'button', class: 'outline small-btn danger', text: 'Delete',
          onclick: () => remove(d) }) : null),
    )));
    // Keep refreshing while anything is still being processed.
    clearTimeout(pollTimer);
    if (data.items.some((d) => d.status === 'queued' || d.status === 'processing')) {
      pollTimer = setTimeout(() => { if (location.hash === '#/documents') load(); }, 4000);
    }
    return data;
  }

  async function remove(d) {
    if (!UI.confirmAction(`Delete "${d.title}" and all its versions? It will be removed from search and chat. This cannot be undone.`)) return;
    try {
      await Api.request(`/api/documents/${d.id}`, { method: 'DELETE' });
      if ($('doc-dialog').open) $('doc-dialog').close();
      await load();
    } catch (err) { showError($('doc-error'), err.message); }
  }

  async function upload(e) {
    e.preventDefault();
    const form = e.target;
    if (!form.reportValidity()) return;
    showError($('upload-error'), '');
    const data = new FormData(form);
    if (!data.get('title')) data.delete('title');
    await UI.busy(form.querySelector('button'), async () => {
      try {
        await Api.request('/api/documents', { method: 'POST', form: data });
        form.reset();
        await load();
      } catch (err) { showError($('upload-error'), err.message); }
    });
  }

  function fillDeptSelect(select, selected) {
    select.replaceChildren(el('option', { value: '', text: 'None' }),
      ...UI.state.departments.map((d) => el('option', { value: d.id, text: d.name, selected: d.id === selected })));
  }

  async function media(d) {
    const box = $('dlg-media');
    box.replaceChildren();
    if (objectUrl) { URL.revokeObjectURL(objectUrl); objectUrl = null; }
    if (!['png', 'jpg', 'wav', 'mp3', 'm4a'].includes(d.file_type)) return;
    try {
      const blob = await Api.blob(`/api/documents/${d.id}/download?inline=true`);
      objectUrl = URL.createObjectURL(blob);
      box.append(d.file_type === 'png' || d.file_type === 'jpg'
        ? el('img', { src: objectUrl, alt: d.title, class: 'preview-img' })
        : el('audio', { src: objectUrl, controls: true }));
    } catch (err) { box.append(el('p', { class: 'muted small', text: `Preview unavailable: ${err.message}` })); }
  }

  async function open(id) {
    const dlg = $('doc-dialog');
    let d;
    try { d = await Api.request(`/api/documents/${id}`); } catch (err) {
      window.alert(err.status === 404 ? 'This document is not available to you.' : err.message);
      return;
    }
    openDoc = d;
    $('dlg-title').textContent = d.title;
    const meta = [`${d.file_type.toUpperCase()} · ${fmtSize(d.size_bytes)}`, `version ${d.current_version}`, accessText(d),
      d.page_count ? `${d.page_count} pages` : null, d.extraction_method ? `extracted by ${d.extraction_method}` : null,
      `${d.chunk_count} chunks`, `uploaded ${fmtDate(d.created_at)}`].filter(Boolean);
    $('dlg-meta').textContent = meta.join(' · ');
    const flags = Object.entries(d.sensitive_flags || {});
    $('dlg-flags').textContent = flags.length
      ? `Possible sensitive information detected: ${flags.map(([k, n]) => `${k.replace('_', ' ')} (${n})`).join(', ')}. High-risk values are masked before they are sent to Gemini or shown in answers.`
      : '';
    $('dlg-flags').classList.toggle('hidden', !flags.length);

    const actions = [
      el('button', { type: 'button', text: 'Download',
        onclick: (e) => UI.busy(e.target, () => Api.download(`/api/documents/${d.id}/download`, d.original_filename)) }),
    ];
    if (d.can_manage) {
      const versionInput = el('input', { type: 'file', class: 'hidden', accept: '.pdf,.docx,.csv,.txt,.png,.jpg,.jpeg,.wav,.mp3,.m4a' });
      versionInput.addEventListener('change', async () => {
        if (!versionInput.files.length) return;
        const data = new FormData();
        data.append('file', versionInput.files[0]);
        try {
          await Api.request(`/api/documents/${d.id}/versions`, { method: 'POST', form: data });
          await load();
          await open(d.id);
        } catch (err) { window.alert(err.message); }
      });
      actions.push(
        el('button', { type: 'button', class: 'outline', text: 'Upload new version', onclick: () => versionInput.click() }), versionInput,
        el('button', { type: 'button', class: 'outline', text: 'Reprocess',
          onclick: (e) => UI.busy(e.target, async () => {
            await Api.request(`/api/documents/${d.id}/reprocess`, { method: 'POST' });
            await load();
            await open(d.id);
          }) }),
        el('button', { type: 'button', class: 'outline danger', text: 'Delete', onclick: () => remove(d) }),
      );
    }
    $('dlg-actions').replaceChildren(...actions);

    $('dlg-perms').classList.toggle('hidden', !d.can_manage);
    if (d.can_manage) {
      const perms = await Api.request(`/api/documents/${d.id}/permissions`);
      const form = $('perm-form');
      form.elements.namedItem('visibility').value = perms.visibility;
      fillDeptSelect(form.querySelector('.dept-select'), perms.department_id);
      $('perm-depts').replaceChildren(...UI.state.departments.map((dep) => el('label', { class: 'check' },
        el('input', { type: 'checkbox', value: dep.id, checked: perms.department_ids.includes(dep.id) }), dep.name)));
      form.dataset.users = JSON.stringify(perms.user_ids);
      showError($('perm-error'), '');
    }

    const preview = await Api.request(`/api/documents/${d.id}/preview?limit=30`);
    $('dlg-preview').replaceChildren(...(preview.chunks.length ? preview.chunks.map((c) => el('div', { class: 'chunk' },
      el('div', { class: 'muted small', text: `Chunk ${c.chunk_index + 1}${c.page_number ? ` · page ${c.page_number}` : ''}` }),
      el('pre', { text: c.content }))) : [el('p', { class: 'muted', text: d.status === 'ready' ? 'No text.' : 'Not processed yet.' })]));
    if (preview.total_chunks > preview.chunks.length) {
      $('dlg-preview').append(el('p', { class: 'muted small', text: `Showing ${preview.chunks.length} of ${preview.total_chunks} chunks.` }));
    }
    if (!dlg.open) dlg.showModal();
    media(d);
  }

  async function savePerms(e) {
    e.preventDefault();
    const form = e.target;
    const body = {
      visibility: form.elements.namedItem('visibility').value,
      department_id: form.querySelector('.dept-select').value || null,
      user_ids: JSON.parse(form.dataset.users || '[]'),
      department_ids: [...$('perm-depts').querySelectorAll('input:checked')].map((i) => i.value),
    };
    try {
      await Api.request(`/api/documents/${openDoc.id}/permissions`, { method: 'PUT', body });
      showError($('perm-error'), '');
      await load();
      await open(openDoc.id);
    } catch (err) { showError($('perm-error'), err.message); }
  }

  async function search(e) {
    e.preventDefault();
    const q = e.target.elements.namedItem('q').value.trim();
    const list = $('search-results');
    list.replaceChildren(el('li', { class: 'muted', text: 'Searching…' }));
    try {
      const res = await Api.request(`/api/search?q=${encodeURIComponent(q)}`);
      list.replaceChildren(...(res.hits.length ? res.hits.map((h) => el('li', {},
        el('button', { type: 'button', class: 'linkish', text: `${h.document_title}${h.page_number ? `, page ${h.page_number}` : ''}`,
          onclick: () => open(h.document_id) }),
        el('p', { class: 'muted small', text: h.snippet }))) : [el('li', { class: 'muted', text: 'No matches in documents you can read.' })]));
      if (!res.semantic) list.prepend(el('li', { class: 'muted small', text: 'Keyword search only (semantic search unavailable).' }));
    } catch (err) { list.replaceChildren(el('li', { class: 'form-error', text: err.message })); }
  }

  function init() {
    $('upload-form').addEventListener('submit', upload);
    $('refresh-docs').addEventListener('click', load);
    let t;
    $('doc-search').addEventListener('input', () => { clearTimeout(t); t = setTimeout(load, 300); });
    $('search-form').addEventListener('submit', search);
    $('perm-form').addEventListener('submit', savePerms);
    $('dlg-close').addEventListener('click', () => $('doc-dialog').close());
    $('doc-dialog').addEventListener('close', () => {
      if (objectUrl) { URL.revokeObjectURL(objectUrl); objectUrl = null; }
      $('dlg-media').replaceChildren();
    });
  }

  function show() {
    $('upload-panel').classList.toggle('hidden', !UI.state.perms.has('documents:upload'));
    const vis = $('upload-form').elements.namedItem('visibility');
    vis.querySelector('[value=department]').disabled = !UI.state.user.department;
    load();
  }

  return { init, show, open, load };
})();
