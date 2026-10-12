// VINTED SNIPER DASHBOARD — CLIENT SCRIPT
document.addEventListener('DOMContentLoaded', () => {
  // --- STATO APPLICATIVO ---
  let currentTab = 'dashboard';
  let isBotPaused = false;
  let allSearches = [];
  let pollInterval = null;
  let logsPollInterval = null;

  // --- ELEMENTI DOM ---
  const navItems = document.querySelectorAll('.nav-item');
  const tabPanes = document.querySelectorAll('.tab-pane');
  
  // Header
  const botStatusPill = document.getElementById('bot-status-pill');
  const botStatusText = document.getElementById('bot-status-text');
  const lastCheckText = document.getElementById('last-check-text');
  const btnToggleBot = document.getElementById('btn-toggle-bot');
  const btnToggleText = document.getElementById('btn-toggle-text');
  const sidebarTgStatus = document.getElementById('sidebar-tg-status');

  // Stats
  const statTotalItems = document.getElementById('stat-total-items');
  const statNotifiedItems = document.getElementById('stat-notified-items');
  const statActiveSearches = document.getElementById('stat-active-searches');
  const searchesBadge = document.getElementById('searches-count-badge');

  // Feed
  const itemsGrid = document.getElementById('items-grid');
  const feedFilterSearch = document.getElementById('feed-filter-search');
  const btnRefreshFeed = document.getElementById('btn-refresh-feed');

  // Searches
  const searchesGrid = document.getElementById('searches-grid');
  const btnOpenModal = document.getElementById('btn-open-new-search');
  const btnOpenModal2 = document.getElementById('btn-open-new-search-2');
  const searchModal = document.getElementById('search-modal');
  const btnCloseModal = document.getElementById('btn-close-modal');
  const btnCancelModal = document.getElementById('btn-cancel-modal');
  const searchForm = document.getElementById('search-form');

  // Logs
  const consoleBox = document.getElementById('console-box');
  const consoleOutput = document.getElementById('console-output');
  const btnRefreshLogs = document.getElementById('btn-refresh-logs');
  const autoscrollCheckbox = document.getElementById('autoscroll-logs');

  // Settings
  const settingsForm = document.getElementById('settings-form');
  const inputTgToken = document.getElementById('input-tg-token');
  const labelTgTokenMasked = document.getElementById('label-tg-token-masked');
  const inputTgChatId = document.getElementById('input-tg-chat-id');
  const inputDefaultInterval = document.getElementById('input-default-interval');
  const inputJitter = document.getElementById('input-jitter');
  const inputRateLimit = document.getElementById('input-rate-limit');
  const inputNotifyStartup = document.getElementById('input-notify-startup');

  // --- GESTIONE TAB ---
  navItems.forEach(btn => {
    btn.addEventListener('click', () => {
      const tab = btn.dataset.tab;
      switchTab(tab);
    });
  });

  function switchTab(tabId) {
    currentTab = tabId;
    navItems.forEach(n => n.classList.toggle('active', n.dataset.tab === tabId));
    tabPanes.forEach(p => p.classList.toggle('active', p.id === `tab-${tabId}`));

    if (tabId === 'dashboard') loadFeed();
    if (tabId === 'searches') loadSearches();
    if (tabId === 'logs') loadLogs();
    if (tabId === 'settings') loadSettings();
  }

  // --- API: STATO BOT & POLLING ---
  async function fetchStatus() {
    try {
      const res = await fetch('/api/status');
      if (!res.ok) return;
      const data = await res.json();

      isBotPaused = data.is_paused;
      updateStatusUI(data);
    } catch (e) {
      console.error('Errore fetch status:', e);
    }
  }

  function updateStatusUI(data) {
    // Statistiche numeriche
    statTotalItems.textContent = data.total_items.toLocaleString();
    statNotifiedItems.textContent = data.notified_items.toLocaleString();
    statActiveSearches.textContent = `${data.active_searches} / ${data.total_searches}`;
    searchesBadge.textContent = data.total_searches;

    if (data.last_checked_at) {
      lastCheckText.textContent = `Ultimo controllo: ${data.last_checked_at}`;
    }

    // Badge status ON/OFF
    if (data.is_paused) {
      botStatusPill.className = 'status-pill paused';
      botStatusText.textContent = 'BOT IN PAUSA';
      btnToggleText.textContent = 'Riprendi';
      btnToggleBot.className = 'btn btn-primary';
    } else {
      botStatusPill.className = 'status-pill active';
      botStatusText.textContent = 'BOT IN ESECUZIONE';
      btnToggleText.textContent = 'Metti in Pausa';
      btnToggleBot.className = 'btn btn-warning';
    }

    // Telegram
    const tgDot = sidebarTgStatus.querySelector('.status-dot');
    const tgText = sidebarTgStatus.querySelector('span:last-child');
    if (data.telegram_configured) {
      tgDot.className = 'status-dot online';
      tgText.textContent = 'Telegram Connesso';
    } else {
      tgDot.className = 'status-dot';
      tgText.textContent = 'Telegram Non Configurato';
    }
  }

  // Toggle Pause/Resume
  btnToggleBot.addEventListener('click', async () => {
    const endpoint = isBotPaused ? '/api/bot/resume' : '/api/bot/pause';
    try {
      await fetch(endpoint, { method: 'POST' });
      fetchStatus();
    } catch (e) {
      alert('Errore modifica stato bot: ' + e);
    }
  });

  // --- API: FEED ANNUNCI ---
  async function loadFeed() {
    const searchFilter = feedFilterSearch.value;
    const url = searchFilter 
      ? `/api/items?limit=60&search_name=${encodeURIComponent(searchFilter)}`
      : '/api/items?limit=60';

    try {
      const res = await fetch(url);
      const items = await res.json();
      renderFeed(items);
    } catch (e) {
      console.error('Errore caricamento feed:', e);
    }
  }

  function renderFeed(items) {
    if (!items || items.length === 0) {
      itemsGrid.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">📦</div>
          <h3>Nessun annuncio memorizzato al momento</h3>
          <p>Non appena il bot troverà capi corrispondenti alle tue ricerche, compariranno qui in tempo reale!</p>
        </div>
      `;
      return;
    }

    itemsGrid.innerHTML = items.map(it => {
      const imgHtml = it.photo_url 
        ? `<img src="${it.photo_url}" alt="${escapeHtml(it.title)}" class="item-image" loading="lazy" onerror="this.src='https://placehold.co/400x300/1e293b/white?text=No+Photo'">`
        : `<div class="item-image-placeholder">📷</div>`;

      const hasPriceDrop = it.last_price && it.last_price > it.price;
      const priceClass = hasPriceDrop ? 'item-price-badge discount' : 'item-price-badge';
      const priceText = hasPriceDrop 
        ? `<s>${it.last_price.toFixed(2)}€</s> ${it.price.toFixed(2)} €`
        : `${it.price.toFixed(2)} €`;

      const sizeTag = it.size ? `<span class="meta-chip">📏 ${escapeHtml(it.size)}</span>` : '';
      const brandTag = it.brand ? `<span class="meta-chip">🏷️ ${escapeHtml(it.brand)}</span>` : '';
      const condTag = it.condition ? `<span class="meta-chip">✨ ${escapeHtml(it.condition)}</span>` : '';

      return `
        <div class="item-card">
          <div class="item-image-wrapper">
            ${imgHtml}
            <span class="item-search-tag">${escapeHtml(it.search_name)}</span>
            <div class="${priceClass}">${priceText}</div>
          </div>
          <div class="item-content">
            <h4 class="item-title" title="${escapeHtml(it.title)}">${escapeHtml(it.title)}</h4>
            <div class="item-meta">
              ${brandTag}
              ${sizeTag}
              ${condTag}
            </div>
            <div class="item-footer">
              <span class="item-seller">👤 ${escapeHtml(it.seller_name || 'Venditore')}</span>
              <a href="${it.url}" target="_blank" rel="noopener noreferrer" class="btn-vinted-open">
                Vedi su Vinted ↗
              </a>
            </div>
          </div>
        </div>
      `;
    }).join('');
  }

  btnRefreshFeed.addEventListener('click', loadFeed);
  feedFilterSearch.addEventListener('change', loadFeed);

  // --- API: RICERCHE ---
  async function loadSearches() {
    try {
      const res = await fetch('/api/searches');
      allSearches = await res.json();
      renderSearches(allSearches);
      updateSearchFilterOptions(allSearches);
    } catch (e) {
      console.error('Errore caricamento ricerche:', e);
    }
  }

  function updateSearchFilterOptions(searches) {
    const current = feedFilterSearch.value;
    feedFilterSearch.innerHTML = '<option value="">Tutte le Ricerche</option>' +
      searches.map(s => `<option value="${escapeHtml(s.name)}" ${s.name === current ? 'selected' : ''}>${escapeHtml(s.name)}</option>`).join('');
  }

  function renderSearches(searches) {
    if (!searches || searches.length === 0) {
      searchesGrid.innerHTML = `
        <div class="empty-state">
          <div class="empty-icon">🔍</div>
          <h3>Nessuna ricerca configurata</h3>
          <p>Clicca sul pulsante in alto per aggiungere la tua prima ricerca Vinted!</p>
        </div>
      `;
      return;
    }

    searchesGrid.innerHTML = searches.map(s => {
      const isEnabled = s.enabled !== false;
      const cardClass = isEnabled ? 'search-card' : 'search-card disabled';
      
      const priceBadge = (s.price_min != null || s.price_max != null)
        ? `<span class="search-badge price">💰 €${s.price_min || 0} - €${s.price_max || '∞'}</span>`
        : '';

      const urlBadge = s.vinted_url
        ? `<span class="search-badge url">🔗 Link Vinted Nativo</span>`
        : '';

      const kwBadge = (s.any_keywords && s.any_keywords.length > 0)
        ? `<span class="search-badge">OR: ${escapeHtml(s.any_keywords.join(', '))}</span>`
        : (s.keywords && s.keywords.length > 0 ? `<span class="search-badge">${escapeHtml(s.keywords.join(', '))}</span>` : '');

      const brandBadge = s.brand ? `<span class="search-badge">Brand: ${escapeHtml(s.brand)}</span>` : '';
      const sizeBadge = (s.sizes && s.sizes.length > 0) ? `<span class="search-badge">Taglie: ${escapeHtml(s.sizes.join(', '))}</span>` : '';
      const intervalBadge = `<span class="search-badge">⏱️ Ogni ${s.check_interval_seconds || 15}s</span>`;

      return `
        <div class="${cardClass}">
          <div class="search-card-header">
            <div>
              <h3 class="search-card-title">${escapeHtml(s.name)}</h3>
            </div>
            <label class="switch" title="Attiva / Disattiva">
              <input type="checkbox" ${isEnabled ? 'checked' : ''} onchange="toggleSearch('${escapeHtml(s.name)}')">
              <span class="slider"></span>
            </label>
          </div>

          <div class="search-badges">
            ${urlBadge}
            ${priceBadge}
            ${brandBadge}
            ${sizeBadge}
            ${kwBadge}
            ${intervalBadge}
          </div>

          <div class="search-card-footer">
            <span style="font-size:0.78rem; color:var(--text-muted);">
              ${isEnabled ? '🟢 Monitoraggio attivo' : '⏸️ In pausa'}
            </span>
            <button class="btn btn-danger btn-icon" onclick="deleteSearch('${escapeHtml(s.name)}')" title="Elimina Ricerca">
              <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/></svg>
            </button>
          </div>
        </div>
      `;
    }).join('');
  }

  // Toggle singola ricerca
  window.toggleSearch = async (name) => {
    try {
      await fetch(`/api/searches/${encodeURIComponent(name)}/toggle`, { method: 'POST' });
      loadSearches();
      fetchStatus();
    } catch (e) {
      alert('Errore toggle ricerca: ' + e);
    }
  };

  // Elimina singola ricerca
  window.deleteSearch = async (name) => {
    if (!confirm(`Sei sicuro di voler eliminare la ricerca "${name}"?`)) return;
    try {
      await fetch(`/api/searches/${encodeURIComponent(name)}`, { method: 'DELETE' });
      loadSearches();
      loadFeed();
      fetchStatus();
    } catch (e) {
      alert('Errore eliminazione: ' + e);
    }
  };

  // --- MODALE NUOVA RICERCA ---
  function openModal() {
    searchForm.reset();
    document.getElementById('edit-search-name').value = '';
    document.getElementById('modal-title').textContent = 'Nuova Ricerca Vinted';
    searchModal.classList.add('active');
  }

  function closeModal() {
    searchModal.classList.remove('active');
  }

  btnOpenModal.addEventListener('click', openModal);
  btnOpenModal2.addEventListener('click', openModal);
  btnCloseModal.addEventListener('click', closeModal);
  btnCancelModal.addEventListener('click', closeModal);

  // Tab nel modale (URL vs Manuale)
  const modalTabBtns = document.querySelectorAll('.modal-tab-btn');
  modalTabBtns.forEach(btn => {
    btn.addEventListener('click', () => {
      modalTabBtns.forEach(b => b.classList.remove('active'));
      btn.classList.add('active');
      const target = btn.dataset.modaltab;
      document.getElementById('modal-pane-url').classList.toggle('active', target === 'tab-url');
      document.getElementById('modal-pane-manual').classList.toggle('active', target === 'tab-manual');
    });
  });

  // Salva ricerca dal form modale
  searchForm.addEventListener('submit', async (e) => {
    e.preventDefault();

    const name = document.getElementById('modal-name').value.trim();
    const url = document.getElementById('modal-url').value.trim();
    const isUrlTab = document.querySelector('.modal-tab-btn.active').dataset.modaltab === 'tab-url';

    const payload = {
      name: name,
      enabled: true,
      notify_on_startup: document.getElementById('modal-notify-startup').checked,
      check_interval_seconds: parseInt(document.getElementById('modal-interval').value) || 15
    };

    if (isUrlTab && url) {
      payload.vinted_url = url;
    } else {
      const anyKw = document.getElementById('modal-any-kw').value.split(',').map(s => s.trim()).filter(Boolean);
      const brand = document.getElementById('modal-brand').value.trim();
      const sizes = document.getElementById('modal-sizes').value.split(',').map(s => s.trim()).filter(Boolean);
      const conds = document.getElementById('modal-conditions').value.split(',').map(s => s.trim()).filter(Boolean);
      const pMin = parseFloat(document.getElementById('modal-price-min').value);
      const pMax = parseFloat(document.getElementById('modal-price-max').value);

      if (anyKw.length > 0) payload.any_keywords = anyKw;
      if (brand) payload.brand = brand;
      if (sizes.length > 0) payload.sizes = sizes;
      if (conds.length > 0) payload.conditions = conds;
      if (!isNaN(pMin)) payload.price_min = pMin;
      if (!isNaN(pMax)) payload.price_max = pMax;
    }

    const excKw = document.getElementById('modal-exclude-kw').value.split(',').map(s => s.trim()).filter(Boolean);
    if (excKw.length > 0) payload.exclude_keywords = excKw;

    const minFeed = parseInt(document.getElementById('modal-min-feedbacks').value);
    if (!isNaN(minFeed)) payload.min_seller_feedback_count = minFeed;

    try {
      const res = await fetch('/api/searches', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Errore salvataggio ricerca');
      }

      closeModal();
      loadSearches();
      fetchStatus();
    } catch (err) {
      alert('Errore: ' + err.message);
    }
  });

  // --- API: LOGS IN STREAMING ---
  async function loadLogs() {
    try {
      const res = await fetch('/api/logs?lines=100');
      const data = await res.json();
      renderLogs(data.logs || []);
    } catch (e) {
      console.error('Errore lettura log:', e);
    }
  }

  function renderLogs(lines) {
    consoleOutput.innerHTML = lines.map(line => {
      let cls = 'log-line';
      if (line.includes('[WARNING]')) cls += ' warn';
      if (line.includes('[ERROR]')) cls += ' err';
      if (line.includes('NUOVO ANNUNCIO') || line.includes('CALO PREZZO') || line.includes('inviata con successo')) cls += ' success';
      return `<div class="${cls}">${escapeHtml(line)}</div>`;
    }).join('');

    if (autoscrollCheckbox.checked) {
      consoleBox.scrollTop = consoleBox.scrollHeight;
    }
  }

  btnRefreshLogs.addEventListener('click', loadLogs);

  // --- API: IMPOSTAZIONI ---
  async function loadSettings() {
    try {
      const res = await fetch('/api/settings');
      const data = await res.json();
      
      inputDefaultInterval.value = data.settings.default_interval_seconds || 60;
      inputJitter.value = data.settings.jitter_seconds || 15;
      inputRateLimit.value = data.settings.rate_limit_delay_seconds || 3.0;
      inputNotifyStartup.checked = !!data.settings.notify_on_startup;
      inputTgChatId.value = data.telegram_chat_id || '';
      labelTgTokenMasked.textContent = data.telegram_bot_token_masked || 'Non configurato';
    } catch (e) {
      console.error('Errore caricamento impostazioni:', e);
    }
  }

  settingsForm.addEventListener('submit', async (e) => {
    e.preventDefault();

    const payload = {
      default_interval_seconds: parseInt(inputDefaultInterval.value) || 60,
      jitter_seconds: parseInt(inputJitter.value) || 15,
      rate_limit_delay_seconds: parseFloat(inputRateLimit.value) || 3.0,
      notify_on_startup: inputNotifyStartup.checked,
      telegram_chat_id: inputTgChatId.value.trim()
    };

    if (inputTgToken.value.trim()) {
      payload.telegram_bot_token = inputTgToken.value.trim();
    }

    try {
      const res = await fetch('/api/settings', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      if (!res.ok) throw new Error('Errore salvataggio');
      alert('Impostazioni salvate con successo!');
      inputTgToken.value = '';
      loadSettings();
      fetchStatus();
    } catch (err) {
      alert('Errore salvataggio impostazioni: ' + err.message);
    }
  });

  // Helper escape HTML
  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  // --- AVVIO POLLING AUTOMATICO ---
  fetchStatus();
  loadFeed();
  loadSearches();

  // Polling stato ogni 4 secondi
  pollInterval = setInterval(() => {
    fetchStatus();
    if (currentTab === 'dashboard') loadFeed();
  }, 4000);

  // Polling logs ogni 3 secondi se nella tab logs
  logsPollInterval = setInterval(() => {
    if (currentTab === 'logs') loadLogs();
  }, 3000);
});
