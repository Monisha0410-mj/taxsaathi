// "Search History" in the sidebar: one collapsible list of the signed-in person's conversations.
// Loaded after app.js, which provides $, $$, esc, openConversation, newChat and currentConversation.
(() => {
  const OPEN_KEY = 'taxsaathi-history-open';
  const panel = $('#history');
  const toggle = $('#history-toggle');
  const search = $('#history-search');
  const list = $('#history-list');
  const clearButton = $('#history-clear');
  const dialog = $('#confirm-dialog');
  let items = [];
  let request = 0;

  async function api(path, options) {
    const response = await fetch(`/api/conversations${path}`, options);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    return response.json();
  }

  function setOpen(open) {
    panel.classList.toggle('open', open);
    toggle.setAttribute('aria-expanded', open);
    $('#history-body').hidden = !open;
  }

  function groupOf(date) {
    const midnight = new Date();
    midnight.setHours(0, 0, 0, 0);
    const day = new Date(date);
    day.setHours(0, 0, 0, 0);
    const age = Math.round((midnight - day) / 86400000);
    if (age <= 0) return 'Today';
    if (age === 1) return 'Yesterday';
    return age <= 7 ? 'Previous 7 Days' : 'Older';
  }

  function timeLabel(date, group) {
    if (group === 'Today' || group === 'Yesterday') return date.toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
    const sameYear = date.getFullYear() === new Date().getFullYear();
    return date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', ...(sameYear ? {} : { year: 'numeric' }) });
  }

  function render() {
    clearButton.hidden = !items.length && !search.value.trim();
    if (!items.length) {
      list.innerHTML = `<p class="history-empty">${search.value.trim() ? 'No conversation matches that.' : 'Your conversations will appear here.'}</p>`;
      return;
    }
    let last = '';
    list.innerHTML = items.map((item) => {
      const date = new Date(item.updated_at * 1000);
      const group = groupOf(date);
      const heading = group === last ? '' : `<h3>${group}</h3>`;
      last = group;
      const active = item.id === currentConversation();
      return `${heading}<div class="history-item" data-id="${esc(item.id)}"${active ? ' data-active' : ''}>
          <button type="button" class="history-open"${active ? ' aria-current="true"' : ''} title="${esc(item.title)}">
            <span>${esc(item.title)}</span><small>${timeLabel(date, group)}</small>
          </button>
          <button type="button" class="history-action" data-rename aria-label="Rename ${esc(item.title)}" title="Rename"><span class="material-symbols-outlined" aria-hidden="true">edit</span></button>
          <button type="button" class="history-action" data-delete aria-label="Delete ${esc(item.title)}" title="Delete"><span class="material-symbols-outlined" aria-hidden="true">delete</span></button>
        </div>`;
    }).join('');
  }

  async function refresh() {
    const mine = ++request; // a slower, older search must not overwrite a newer one
    try {
      const data = await api(`?q=${encodeURIComponent(search.value.trim())}`);
      if (mine !== request) return;
      items = data.conversations;
      render();
    } catch (error) {
      if (mine === request) list.innerHTML = '<p class="history-empty">History could not be loaded.</p>';
    }
  }

  function confirmAction(title, text, button) {
    $('#confirm-title').textContent = title;
    $('#confirm-text').textContent = text;
    $('#confirm-yes').textContent = button;
    dialog.returnValue = '';
    dialog.showModal();
    return new Promise((resolve) => dialog.addEventListener('close', () => resolve(dialog.returnValue === 'yes'), { once: true }));
  }

  function startRename(row, item) {
    const input = document.createElement('input');
    input.className = 'history-rename';
    input.value = item.title;
    input.maxLength = 80;
    input.setAttribute('aria-label', 'Conversation name');
    row.replaceChildren(input);
    input.focus();
    input.select();
    let done = false;
    const finish = async (keep) => {
      if (done) return;
      done = true;
      const title = input.value.trim();
      if (keep && title && title !== item.title) {
        try {
          await api(`/${item.id}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ title }) });
        } catch (error) { /* the refresh shows the real name */ }
      }
      refresh();
    };
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter') finish(true);
      if (event.key === 'Escape') { event.stopPropagation(); finish(false); }
    });
    input.addEventListener('blur', () => finish(true));
  }

  list.addEventListener('click', async (event) => {
    const row = event.target.closest('.history-item');
    if (!row) return;
    const item = items.find((entry) => entry.id === row.dataset.id);
    if (!item) return;
    if (event.target.closest('[data-rename]')) {
      startRename(row, item);
    } else if (event.target.closest('[data-delete]')) {
      if (!await confirmAction('Delete this conversation?', `"${item.title}" will be removed for good.`, 'Delete')) return;
      try {
        await api(`/${item.id}`, { method: 'DELETE' });
        if (item.id === currentConversation()) newChat();
      } catch (error) { /* the refresh shows what is still there */ }
      refresh();
    } else if (event.target.closest('.history-open')) {
      try {
        openConversation(await api(`/${item.id}`));
        render();
      } catch (error) {
        refresh();
      }
    }
  });

  clearButton.addEventListener('click', async () => {
    if (!await confirmAction('Clear all history?', 'Every saved conversation on your account will be removed for good.', 'Clear all')) return;
    try {
      await api('', { method: 'DELETE' });
      search.value = '';
      newChat();
    } catch (error) { /* the refresh shows what is still there */ }
    refresh();
  });

  let typing;
  search.addEventListener('input', () => {
    clearTimeout(typing);
    typing = setTimeout(refresh, 250);
  });

  toggle.addEventListener('click', () => {
    const open = !panel.classList.contains('open');
    setOpen(open);
    try { localStorage.setItem(OPEN_KEY, open ? 'yes' : 'no'); } catch (error) { /* storage blocked */ }
  });

  let saved = null;
  try { saved = localStorage.getItem(OPEN_KEY); } catch (error) { /* storage blocked */ }
  setOpen(saved !== 'no');

  window.refreshHistory = refresh;
  window.markHistory = render;
  refresh();
})();
