/* AI chat: conversations, grounded answers, citations, retry. */
const Chat = (() => {
  const { $, el, showError, fmtDate } = UI;
  let current = null; // conversation id

  /** Render answer text safely: paragraphs, bullet lists, **bold**, and [S#] citation chips. */
  function renderText(text, citations) {
    const byId = new Map((citations || []).map((c) => [c.source_id, c]));
    const wrap = el('div', { class: 'answer' });
    let list = null;
    for (const line of text.split('\n')) {
      const bullet = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/);
      if (!line.trim()) { list = null; continue; }
      const target = bullet ? (list ||= wrap.appendChild(el('ul'))) : wrap;
      if (!bullet) list = null;
      const node = el(bullet ? 'li' : 'p');
      for (const part of (bullet ? bullet[1] : line).split(/(\[S\d+\]|\*\*[^*]+\*\*)/)) {
        if (!part) continue;
        if (/^\[S\d+\]$/.test(part)) {
          const id = part.slice(1, -1);
          const c = byId.get(id);
          node.append(el('button', {
            type: 'button', class: 'cite', text: id,
            title: c ? (c.document_title || '') : 'Source',
            onclick: () => c && !c.unavailable && Documents.open(c.document_id),
          }));
        } else if (part.startsWith('**')) {
          node.append(el('strong', { text: part.slice(2, -2) }));
        } else {
          node.append(part);
        }
      }
      target.append(node);
    }
    return wrap;
  }

  function sources(citations) {
    if (!citations || !citations.length) return null;
    return el('div', { class: 'sources' },
      el('p', { class: 'muted small', text: 'Sources' }),
      el('ol', {}, citations.map((c) => el('li', {},
        c.unavailable
          ? el('span', { class: 'muted', text: `${c.source_id}: ${c.document_title}` })
          : el('button', {
            type: 'button', class: 'linkish',
            text: `${c.source_id}: ${c.document_title}${c.page_number ? `, page ${c.page_number}` : ''}${c.version > 1 ? ` (v${c.version})` : ''}`,
            onclick: () => Documents.open(c.document_id),
          }),
        c.snippet ? el('blockquote', { text: c.snippet }) : null,
      ))));
  }

  function messageNode(m) {
    const isUser = m.role === 'user';
    const node = el('div', { class: `msg ${isUser ? 'msg-user' : 'msg-ai'} msg-${m.status}` },
      el('div', { class: 'msg-meta muted small', text: `${isUser ? 'You' : 'Assistant'} · ${fmtDate(m.created_at)}` }),
      isUser ? el('p', { text: m.content }) : renderText(m.content, m.citations),
      isUser ? null : sources(m.citations));
    if (m.status === 'failed') {
      node.append(el('button', {
        type: 'button', class: 'outline small-btn', text: 'Retry',
        onclick: async (e) => UI.busy(e.target, async () => {
          try {
            const updated = await Api.request(`/api/chat/conversations/${current}/messages/${m.id}/retry`, { method: 'POST' });
            node.replaceWith(messageNode(updated));
          } catch (err) { showError($('chat-error'), err.message); }
        }),
      }));
    }
    return node;
  }

  function empty() {
    return el('div', { class: 'empty' },
      el('p', { text: 'Ask a question about the documents you can access.' }),
      el('p', { class: 'muted small', text: 'Answers cite their sources. If the documents do not cover a topic, the assistant says so.' }));
  }

  async function loadList() {
    const convs = await Api.request('/api/chat/conversations');
    $('conv-list').replaceChildren(...(convs.length ? convs.map((c) => el('li', {},
      el('button', {
        type: 'button', class: `conv ${c.id === current ? 'active' : ''}`, text: c.title,
        onclick: () => openConversation(c.id),
      }))) : [el('li', { class: 'muted small', text: 'No conversations yet.' })]));
    return convs;
  }

  async function openConversation(id) {
    showError($('chat-error'), '');
    const conv = await Api.request(`/api/chat/conversations/${id}`);
    current = conv.id;
    $('conv-title').textContent = conv.title;
    $('rename-conv').classList.remove('hidden');
    $('delete-conv').classList.remove('hidden');
    const box = $('messages');
    box.replaceChildren(...(conv.messages.length ? conv.messages.map(messageNode) : [empty()]));
    box.scrollTop = box.scrollHeight;
    await loadList();
  }

  function reset() {
    current = null;
    $('conv-title').textContent = 'New conversation';
    $('rename-conv').classList.add('hidden');
    $('delete-conv').classList.add('hidden');
    $('messages').replaceChildren(empty());
    loadList().catch(() => {});
  }

  async function ask(e) {
    e.preventDefault();
    const input = $('question');
    const question = input.value.trim();
    if (!question) return;
    showError($('chat-error'), '');
    const box = $('messages');
    if (box.querySelector('.empty')) box.replaceChildren();
    const pending = el('div', { class: 'msg msg-user' }, el('p', { text: question }));
    const thinking = el('div', { class: 'msg msg-ai thinking' }, el('span', { class: 'spinner', 'aria-hidden': 'true' }),
      ' Searching your documents and writing an answer…');
    box.append(pending, thinking);
    box.scrollTop = box.scrollHeight;
    input.value = '';
    await UI.busy($('ask-btn'), async () => {
      try {
        if (!current) {
          current = (await Api.request('/api/chat/conversations', { method: 'POST', body: {} })).id;
        }
        const out = await Api.request(`/api/chat/conversations/${current}/messages`, { method: 'POST', body: { content: question } });
        pending.replaceWith(messageNode(out.user_message));
        thinking.replaceWith(messageNode(out.assistant_message));
        $('conv-title').textContent = out.conversation.title;
        $('rename-conv').classList.remove('hidden');
        $('delete-conv').classList.remove('hidden');
        await loadList();
      } catch (err) {
        thinking.remove();
        input.value = question;
        showError($('chat-error'), err.message);
      }
      box.scrollTop = box.scrollHeight;
    });
  }

  function init() {
    $('ask-form').addEventListener('submit', ask);
    $('question').addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); $('ask-form').requestSubmit(); }
    });
    $('new-conv').addEventListener('click', reset);
    $('rename-conv').addEventListener('click', async () => {
      const title = window.prompt('New name for this conversation', $('conv-title').textContent);
      if (!title || !title.trim()) return;
      try {
        const conv = await Api.request(`/api/chat/conversations/${current}`, { method: 'PATCH', body: { title: title.trim() } });
        $('conv-title').textContent = conv.title;
        await loadList();
      } catch (err) { showError($('chat-error'), err.message); }
    });
    $('delete-conv').addEventListener('click', async () => {
      if (!UI.confirmAction('Delete this conversation? This cannot be undone.')) return;
      try {
        await Api.request(`/api/chat/conversations/${current}`, { method: 'DELETE' });
        reset();
      } catch (err) { showError($('chat-error'), err.message); }
    });
  }

  function show() {
    if (current) openConversation(current).catch(() => reset());
    else reset();
  }

  return { init, show, loadList };
})();
