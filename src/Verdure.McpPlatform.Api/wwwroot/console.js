for (const time of document.querySelectorAll('time[datetime]')) {
  const date = new Date(time.dateTime);
  if (Number.isFinite(date.valueOf())) time.textContent = new Intl.DateTimeFormat(document.documentElement.lang,
    { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}
document.addEventListener('keydown', event => {
  if (event.key !== 'Escape' || document.querySelector('dialog[open]')) return;
  for (const menu of document.querySelectorAll('details[open]')) {
    menu.open = false;
    menu.querySelector('summary').focus();
  }
});
for (const select of document.querySelectorAll('select[data-toggle]')) {
  function update() {
    for (const panel of select.form.querySelectorAll('fieldset[data-mode]')) {
      panel.disabled = panel.hidden = panel.dataset.mode !== select.value;
    }
  }
  select.addEventListener('change', update);
  update();
}
for (const form of document.querySelectorAll('form[method=post]')) {
  form.addEventListener('submit', event => {
    if (form.dataset.pending) event.preventDefault();
    else form.dataset.pending = 'true';
  });
}
window.addEventListener('pageshow', () => {
  for (const form of document.querySelectorAll('form[data-pending]')) delete form.dataset.pending;
});
if (document.querySelector('[data-connections]')) {
  const zh = document.documentElement.lang.startsWith('zh');
  let active = false;
  async function refresh() {
    if (active || document.hidden) return;
    active = true;
    try {
      const response = await fetch('/connection-status' + location.search, { redirect: 'error', cache:'no-store' });
      if (!response.ok) return;
      const states = await response.json();
      for (const tag of document.querySelectorAll('[data-connection]')) {
        const status = states[tag.dataset.connection];
        if (status) tag.dataset.live = status === "Online" ? "yes" : "no";
        if (status) tag.textContent = zh ? ({ Online:'在线',Offline:'离线',Disabled:'已停用' })[status] : status;
      }
    } catch { /* Manual refresh remains available. */ }
    finally { active = false; }
  }
  setInterval(refresh, 30000);
  document.addEventListener('visibilitychange', refresh);
}

// Keep the native disclosure usable when dialogs or JavaScript are unavailable.
for (const dialog of document.querySelectorAll('.tool-dialog')) {
  if (!dialog.showModal) continue;
  const details = dialog.previousElementSibling;
  const trigger = details.querySelector('summary');
  trigger.setAttribute('aria-haspopup', 'dialog');
  while (trigger.nextElementSibling) dialog.append(trigger.nextElementSibling);
  const search = dialog.querySelector('input');
  search.autofocus = true;
  trigger.addEventListener('click', event => {
    event.preventDefault();
    dialog.showModal();
  });
  dialog.addEventListener('close', () => {
    search.value = '';
    search.dispatchEvent(new Event('input'));
    dialog.querySelector('ul').scrollTop = 0;
    trigger.focus();
  });
}

for (const filter of document.querySelectorAll('[data-tool-filter]')) {
  const input = filter.querySelector('input');
  const scope = filter.closest('.selection,form,main');
  const tools = Array.from(scope.querySelectorAll('[data-tool]'));
  function update() {
    const query = input.value.trim().toLowerCase();
    for (const tool of tools) tool.hidden = !tool.dataset.tool.toLowerCase().includes(query);
    const count = tools.filter(tool => !tool.hidden).length;
    filter.querySelector('[data-matches]').textContent = count;
    const empty = scope.querySelector('[data-no-match]');
    if (empty) empty.hidden = count !== 0;
    const selected = filter.querySelector('[data-selected]');
    if (selected) selected.textContent = scope.querySelectorAll('input[name=tools]:checked').length;
  }
  input.addEventListener('input', update);
  input.addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); });
  scope.addEventListener('change', update);
  filter.hidden = false;
  update();
}

document.addEventListener('click', event => {
  for (const menu of document.querySelectorAll('.top details[open]'))
    if (!menu.contains(event.target)) menu.open = false;
});

const drawer = document.getElementById('drawer');
if (drawer) {
  drawer.addEventListener('keydown', event => {
    if (event.key === 'Enter') { event.preventDefault(); drawer.click(); }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && drawer.checked && !document.querySelector('dialog[open]')) {
      drawer.checked = false;
      drawer.focus();
    }
  });
}
