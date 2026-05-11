const POLL_INTERVAL = 30_000;
let activeHash = null;

async function triggerAnalyze() {
  const btn = document.getElementById('btn-analyze');
  btn.disabled = true;
  btn.textContent = 'Analyzing...';
  try {
    const res = await fetch('/api/analyze', { method: 'POST' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      console.error('Analyze failed', data);
      alert(`Analyze failed: ${data.detail || `HTTP ${res.status}`}`);
      return;
    }
    console.info('Analyze finished', data);
    await refresh();
  } catch (e) {
    console.error('Analyze failed', e);
    alert(`Analyze failed: ${e}`);
  } finally {
    btn.disabled = false;
    btn.textContent = 'Analyze Now';
  }
}

async function fetchErrors() {
  const res = await fetch('/api/errors?limit=100');
  return res.ok ? res.json() : [];
}

async function fetchStats() {
  const res = await fetch('/api/stats');
  return res.ok ? res.json() : null;
}

async function fetchDetail(hash) {
  const res = await fetch(`/api/errors/${hash}`);
  return res.ok ? res.json() : null;
}

function formatTime(iso) {
  if (!iso) return '';
  try {
    return new Date(iso).toLocaleTimeString();
  } catch {
    return iso;
  }
}

function truncate(str, n) {
  return str && str.length > n ? str.slice(0, n) + '…' : str;
}

function renderList(errors) {
  const container = document.getElementById('error-list');
  if (!errors.length) {
    container.innerHTML = '<div style="padding:20px;color:#475569;font-size:0.8rem;text-align:center">No errors yet</div>';
    return;
  }

  container.innerHTML = errors.map(e => `
    <div class="error-card ${e.hash === activeHash ? 'active' : ''}"
         data-hash="${e.hash}" onclick="selectError('${e.hash}')">
      <div class="error-card-top">
        <span class="process-name">${e.process_name || 'Unknown'}</span>
        <span class="badge badge-error">Error</span>
      </div>
      <div class="error-time">${formatTime(e.last_seen)}</div>
      <div class="error-msg">${truncate(e.error_text, 80)}</div>
      <div class="occurrence-count">×${e.occurrence_count} occurrence${e.occurrence_count !== 1 ? 's' : ''}</div>
    </div>
  `).join('');
}

function renderJiraActions(error) {
  if (error.jira_key && error.jira_url) {
    return `<a class="jira-link" href="${escapeAttr(error.jira_url)}" target="_blank" rel="noopener">Jira: ${escapeHtml(error.jira_key)} ↗</a>`;
  }
  if (error.jira_key) {
    return `<span class="jira-link">Jira: ${escapeHtml(error.jira_key)}</span>`;
  }
  return `<button class="btn-jira" id="btn-jira" onclick="createJira('${error.hash}')">Create Jira Task</button>
          <span id="jira-status"></span>`;
}

function renderDetail(error) {
  const empty = document.getElementById('detail-empty');
  const content = document.getElementById('detail-content');

  empty.style.display = 'none';
  content.style.display = 'block';

  const xamlHtml = error.xaml_snippet
    ? `<pre class="detail-xaml">${escapeHtml(error.xaml_snippet)}</pre>`
    : `<p class="no-xaml">No XAML source found for this process.</p>`;

  content.innerHTML = `
    <div class="detail-process">${error.process_name || 'Unknown Process'}</div>
    <div class="detail-meta">
      Robot: ${error.robot_name || '—'} &nbsp;·&nbsp;
      First seen: ${formatTime(error.first_seen)} &nbsp;·&nbsp;
      Last seen: ${formatTime(error.last_seen)} &nbsp;·&nbsp;
      ×${error.occurrence_count}
    </div>

    <div class="detail-actions">${renderJiraActions(error)}</div>

    <div class="detail-section">
      <div class="detail-section-title">Error Message</div>
      <div class="detail-error-msg">${escapeHtml(error.error_text || '')}</div>
    </div>

    <div class="detail-section">
      <div class="detail-section-title">XAML Source</div>
      ${xamlHtml}
    </div>

    <div class="detail-section">
      <div class="detail-section-title">AI Recommendation</div>
      <div class="detail-recommendation">${escapeHtml(error.recommendation || 'No recommendation available.')}</div>
    </div>
  `;
}

async function createJira(hash) {
  const btn = document.getElementById('btn-jira');
  const status = document.getElementById('jira-status');
  if (btn) { btn.disabled = true; btn.textContent = 'Creating...'; }
  if (status) status.innerHTML = '';

  try {
    const res = await fetch(`/api/errors/${hash}/jira`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: '{}',
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const msg = data.detail || `HTTP ${res.status}`;
      if (status) status.innerHTML = `<span class="jira-error">${escapeHtml(msg)}</span>`;
      if (btn) { btn.disabled = false; btn.textContent = 'Create Jira Task'; }
      return;
    }
    const detail = await fetchDetail(hash);
    if (detail) renderDetail(detail);
  } catch (e) {
    if (status) status.innerHTML = `<span class="jira-error">${escapeHtml(String(e))}</span>`;
    if (btn) { btn.disabled = false; btn.textContent = 'Create Jira Task'; }
  }
}

function escapeAttr(str) {
  return escapeHtml(str);
}

function escapeHtml(str) {
  return str
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

async function selectError(hash) {
  activeHash = hash;
  document.querySelectorAll('.error-card').forEach(el => {
    el.classList.toggle('active', el.dataset.hash === hash);
  });
  const detail = await fetchDetail(hash);
  if (detail) renderDetail(detail);
}

async function updateStats() {
  const s = await fetchStats();
  if (!s) return;
  document.getElementById('stat-total').textContent = s.total_errors;
  document.getElementById('stat-llm').textContent = s.llm_calls;
  document.getElementById('stat-hits').textContent = s.cache_hits;
  document.getElementById('stat-rate').textContent = (s.cache_hit_rate * 100).toFixed(0) + '%';
}

function updateLastScan() {
  document.getElementById('last-scan').textContent = 'Last poll: ' + new Date().toLocaleTimeString();
}

async function refresh() {
  const errors = await fetchErrors();
  renderList(errors);
  await updateStats();
  updateLastScan();

  // re-render active detail if still in list
  if (activeHash && errors.some(e => e.hash === activeHash)) {
    const detail = await fetchDetail(activeHash);
    if (detail) renderDetail(detail);
  }
}

// Boot
refresh();
setInterval(refresh, POLL_INTERVAL);
