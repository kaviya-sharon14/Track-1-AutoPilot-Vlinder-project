"""Plain HTML/CSS/JS web dashboard served by FastAPI on localhost."""

DASHBOARD_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ApplyPilot Dashboard</title>
  <style>
    :root {
      --bg: #0b1120;
      --card: #111827;
      --card-2: #1e293b;
      --border: #263248;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #3b82f6;
      --green: #22c55e;
      --amber: #f59e0b;
      --red: #ef4444;
      --purple: #a855f7;
      --cyan: #06b6d4;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 20px;
      line-height: 1.45;
    }
    .wrap { max-width: 1220px; margin: 0 auto; }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
      margin-bottom: 18px;
    }
    h1 { margin: 0; font-size: 22px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
    .sub { color: var(--muted); font-size: 13px; margin-top: 3px; }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
    button, .btn {
      background: var(--accent);
      color: #fff;
      border: 1px solid transparent;
      border-radius: 8px;
      padding: 8px 13px;
      font-weight: 600;
      font-size: 13px;
      cursor: pointer;
      text-decoration: none;
      display: inline-flex;
      align-items: center;
      gap: 6px;
    }
    button:hover { filter: brightness(1.08); }
    button.secondary, .btn.secondary { background: var(--card-2); border-color: var(--border); color: var(--text); }
    button.ok { background: var(--green); color: #052e16; }
    button.danger { background: var(--red); color: #fff; }
    button.sm { padding: 5px 10px; font-size: 12px; }

    .summary-grid {
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 12px;
      margin-bottom: 18px;
    }
    .stat-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px;
      cursor: pointer;
      text-align: left;
      transition: border-color 0.15s, transform 0.1s;
    }
    .stat-card:hover { border-color: var(--accent); transform: translateY(-1px); }
    .stat-card.active { border-color: var(--accent); background: #172554; }
    .stat-label { font-size: 12px; color: var(--muted); }
    .stat-val { font-size: 24px; font-weight: 700; margin-top: 4px; color: var(--text); }

    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }
    section { margin-bottom: 20px; }
    h2 { font-size: 15px; margin: 0 0 10px; display: flex; align-items: center; gap: 8px; }

    .action-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 12px;
    }
    .action-col {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 12px;
    }
    .action-col h3 { margin: 0 0 8px; font-size: 13px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }
    .action-item {
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--card-2);
      margin-bottom: 8px;
      font-size: 13px;
    }
    .action-item:last-child { margin-bottom: 0; }
    .action-item.clickable { cursor: pointer; }
    .action-item.clickable:hover { outline: 1px solid var(--accent); }

    .tabs {
      display: flex;
      gap: 6px;
      flex-wrap: wrap;
      margin-bottom: 12px;
    }
    .tab-btn {
      background: var(--card);
      border: 1px solid var(--border);
      color: var(--muted);
      padding: 7px 14px;
      border-radius: 8px;
      font-size: 13px;
      font-weight: 600;
      cursor: pointer;
    }
    .tab-btn.active { background: var(--accent); color: #fff; border-color: var(--accent); }

    .filters {
      display: grid;
      grid-template-columns: 2fr 1fr 1fr 1fr auto;
      gap: 8px;
      margin-bottom: 12px;
    }
    input, select, textarea {
      width: 100%;
      padding: 8px 10px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--text);
      font-family: inherit;
      font-size: 13px;
    }
    textarea { min-height: 110px; resize: vertical; }

    .table-wrap {
      overflow-x: auto;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
    }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 13px;
      min-width: 780px;
    }
    th, td {
      text-align: left;
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      vertical-align: middle;
    }
    th { color: var(--muted); font-weight: 600; background: #0f172a; white-space: nowrap; }
    tbody tr.data-row { cursor: pointer; }
    tbody tr.data-row:hover { background: #1e293b; }

    .status-pill {
      display: inline-block;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
      white-space: nowrap;
    }
    .st-Applied { background: #1e3a8a; color: #bfdbfe; }
    .st-Registered { background: #164e63; color: #a5f3fc; }
    .st-Shortlisted { background: #4c1d95; color: #e9d5ff; }
    .st-Round-Scheduled { background: #78350f; color: #fde68a; }
    .st-Submitted { background: #312e81; color: #c7d2fe; }
    .st-Completed { background: #3f6212; color: #d9f99d; }
    .st-Selected { background: #14532d; color: #86efac; }
    .st-Rejected { background: #7f1d1d; color: #fecaca; }
    .st-No-Response { background: #334155; color: #cbd5e1; }

    .banner {
      padding: 10px 14px;
      border-radius: 8px;
      margin-bottom: 14px;
      font-size: 13px;
      display: none;
    }
    .banner.error { background: #450a0a; border: 1px solid #b91c1c; color: #fecaca; display: block; }
    .banner.info { background: #172554; border: 1px solid #1d4ed8; color: #bfdbfe; display: block; }
    .empty { color: var(--muted); font-size: 13px; padding: 14px; text-align: center; }
    a { color: #60a5fa; }

    .modal-backdrop {
      position: fixed;
      inset: 0;
      background: rgba(2, 6, 23, 0.75);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 16px;
      z-index: 50;
    }
    .modal-backdrop.open { display: flex; }
    .modal {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      width: 100%;
      max-width: 680px;
      max-height: 90vh;
      overflow-y: auto;
      padding: 18px;
    }
    .modal-head {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 12px;
    }
    .modal-head h2 { margin: 0; }
    .form-grid {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
      margin-bottom: 12px;
    }
    .form-field label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 4px; }
    .timeline-item {
      border-left: 2px solid var(--accent);
      padding: 6px 0 6px 12px;
      margin-bottom: 8px;
      font-size: 13px;
    }
    .timeline-meta { font-size: 11px; color: var(--muted); }
    .login-box { max-width: 420px; margin: 60px auto; }

    @media (max-width: 900px) {
      .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
      .action-grid { grid-template-columns: 1fr; }
      .filters { grid-template-columns: 1fr 1fr; }
    }
    @media (max-width: 560px) {
      body { padding: 12px; }
      .summary-grid { grid-template-columns: 1fr; }
      .filters { grid-template-columns: 1fr; }
      .form-grid { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <div id="login-view" class="login-box card" style="display:none">
    <h2>ApplyPilot Owner Login</h2>
    <p class="sub">Enter your owner token to view and manage your applications.</p>
    <div id="login-error" class="banner" style="margin-top:10px"></div>
    <div style="margin:12px 0">
      <input id="login-token" type="password" placeholder="Owner token (EXTENSION_SECRET_TOKEN)" />
    </div>
    <button id="login-btn" style="width:100%">Unlock Dashboard</button>
  </div>

  <div id="app-view" class="wrap" style="display:none">
    <header>
      <div>
        <h1>
          ApplyPilot
          <span id="demo-badge" class="status-pill st-Round-Scheduled" style="display:none">DEMO MODE</span>
        </h1>
        <div id="sync-meta" class="sub">Loading...</div>
      </div>
      <div class="actions">
        <button id="open-add-btn">+ Add Manually</button>
        <button id="open-csv-btn" class="secondary">Import CSV</button>
        <button id="check-rem-btn" class="secondary">Check Reminders</button>
        <button id="demo-seed-btn" class="secondary" style="display:none">Load 30 Demo</button>
        <button id="demo-clear-btn" class="secondary" style="display:none">Clear Demo</button>
        <button id="refresh-btn" class="secondary">Refresh</button>
        <button id="logout-btn" class="secondary" style="display:none">Logout</button>
      </div>
    </header>

    <div id="global-banner" class="banner"></div>

    <div class="summary-grid">
      <button class="stat-card" data-card="all">
        <div class="stat-label">Total applied</div>
        <div id="sum-total" class="stat-val">0</div>
      </button>
      <button class="stat-card" data-card="upcoming">
        <div class="stat-label">Upcoming</div>
        <div id="sum-upcoming" class="stat-val">0</div>
      </button>
      <button class="stat-card" data-card="awaiting">
        <div class="stat-label">Awaiting result</div>
        <div id="sum-awaiting" class="stat-val">0</div>
      </button>
      <button class="stat-card" data-card="selected">
        <div class="stat-label">Selected</div>
        <div id="sum-selected" class="stat-val">0</div>
      </button>
      <button class="stat-card" data-card="rejected">
        <div class="stat-label">Rejected</div>
        <div id="sum-rejected" class="stat-val">0</div>
      </button>
    </div>

    <section>
      <h2>Needs your action</h2>
      <div class="action-grid">
        <div class="action-col">
          <h3>Deadlines within 48h (<span id="cnt-48h">0</span>)</h3>
          <div id="box-48h"><div class="empty">None due in 48h</div></div>
        </div>
        <div class="action-col">
          <h3>Pending confirmations (<span id="cnt-pending">0</span>)</h3>
          <div id="box-pending"><div class="empty">Nothing waiting</div></div>
        </div>
        <div class="action-col">
          <h3>Follow-ups due (<span id="cnt-followups">0</span>)</h3>
          <div id="box-followups"><div class="empty">No follow-ups due</div></div>
        </div>
      </div>
    </section>

    <section>
      <div class="tabs">
        <button class="tab-btn" data-tab="upcoming">Upcoming</button>
        <button class="tab-btn" data-tab="applied">Applied</button>
        <button class="tab-btn" data-tab="completed">Completed</button>
        <button class="tab-btn" data-tab="closed">Closed</button>
        <button class="tab-btn active" data-tab="all">All</button>
      </div>

      <div class="filters">
        <input id="f-search" type="search" placeholder="Search company, role, platform, next step..." />
        <select id="f-type">
          <option value="">All Types</option>
          <option value="job">Job</option>
          <option value="hackathon">Hackathon</option>
        </select>
        <select id="f-platform">
          <option value="">All Platforms</option>
        </select>
        <select id="f-status">
          <option value="">All Statuses</option>
          <option value="Applied">Applied</option>
          <option value="Registered">Registered</option>
          <option value="Shortlisted">Shortlisted</option>
          <option value="Round Scheduled">Round Scheduled</option>
          <option value="Submitted">Submitted</option>
          <option value="Completed">Completed</option>
          <option value="Selected">Selected</option>
          <option value="Rejected">Rejected</option>
          <option value="No Response">No Response</option>
        </select>
        <button id="f-reset" class="secondary">Reset</button>
      </div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Company</th>
              <th>Role</th>
              <th>Location</th>
              <th>Type</th>
              <th>Platform</th>
              <th>Applied date</th>
              <th>Status</th>
              <th>Next step / Round</th>
              <th>Due date</th>
              <th>Link</th>
            </tr>
          </thead>
          <tbody id="opps-tbody">
            <tr><td colspan="10" class="empty">Loading applications...</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </div>

  <!-- Row Details / Edit / Delete Modal -->
  <div id="detail-modal" class="modal-backdrop">
    <div class="modal">
      <div class="modal-head">
        <h2 id="detail-title">Application Details</h2>
        <button class="secondary sm" onclick="closeModal('detail-modal')">Close</button>
      </div>
      <div id="detail-error" class="banner"></div>
      <div class="form-grid">
        <div class="form-field"><label>Company</label><input id="ed-company" /></div>
        <div class="form-field"><label>Role</label><input id="ed-role" /></div>
        <div class="form-field"><label>Location</label><input id="ed-location" /></div>
        <div class="form-field">
          <label>Type</label>
          <select id="ed-type"><option value="job">Job</option><option value="hackathon">Hackathon</option></select>
        </div>
        <div class="form-field"><label>Platform</label><input id="ed-platform" /></div>
        <div class="form-field">
          <label>Status</label>
          <select id="ed-status">
            <option value="Applied">Applied</option>
            <option value="Registered">Registered</option>
            <option value="Shortlisted">Shortlisted</option>
            <option value="Round Scheduled">Round Scheduled</option>
            <option value="Submitted">Submitted</option>
            <option value="Completed">Completed</option>
            <option value="Selected">Selected</option>
            <option value="Rejected">Rejected</option>
            <option value="No Response">No Response</option>
          </select>
        </div>
        <div class="form-field"><label>Round</label><input id="ed-round" /></div>
        <div class="form-field"><label>Next step</label><input id="ed-next" /></div>
        <div class="form-field"><label>Due date (ISO or YYYY-MM-DDTHH:MM)</label><input id="ed-due" /></div>
      </div>
      <div class="form-field" style="margin-bottom:12px"><label>Link</label><input id="ed-link" /></div>
      <div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:16px">
        <button id="save-edit-btn">Save Changes</button>
        <div id="delete-controls" style="display:flex;gap:8px;align-items:center">
          <button id="delete-ask-btn" class="danger">Delete</button>
          <span id="delete-confirm-box" style="display:none;gap:6px;align-items:center">
            <span style="font-size:12px;color:#fecaca">Confirm delete?</span>
            <button id="delete-yes-btn" class="danger sm">Yes, Delete</button>
            <button id="delete-no-btn" class="secondary sm">Cancel</button>
          </span>
        </div>
      </div>
      <h3 style="font-size:14px;margin:0 0 8px">Timeline of Updates</h3>
      <div id="detail-timeline"><div class="empty">No updates yet.</div></div>
    </div>
  </div>

  <!-- Add Manually Modal -->
  <div id="add-modal" class="modal-backdrop">
    <div class="modal">
      <div class="modal-head">
        <h2>Add Manually</h2>
        <button class="secondary sm" onclick="closeModal('add-modal')">Close</button>
      </div>
      <div id="add-msg" class="banner"></div>
      <div class="form-grid">
        <div class="form-field"><label>Company / Event *</label><input id="add-company" /></div>
        <div class="form-field"><label>Role / Track</label><input id="add-role" /></div>
        <div class="form-field"><label>Location</label><input id="add-location" placeholder="Bengaluru, Remote..." /></div>
        <div class="form-field">
          <label>Type</label>
          <select id="add-type"><option value="job">Job</option><option value="hackathon">Hackathon</option></select>
        </div>
        <div class="form-field"><label>Platform</label><input id="add-platform" placeholder="LinkedIn, Naukri, Unstop..." /></div>
        <div class="form-field">
          <label>Status</label>
          <select id="add-status">
            <option value="Applied">Applied</option>
            <option value="Registered">Registered</option>
            <option value="Shortlisted">Shortlisted</option>
            <option value="Round Scheduled">Round Scheduled</option>
            <option value="Submitted">Submitted</option>
            <option value="Completed">Completed</option>
          </select>
        </div>
        <div class="form-field"><label>Due date &amp; time</label><input id="add-due" type="datetime-local" /></div>
      </div>
      <div class="form-field" style="margin-bottom:10px"><label>Next step</label><input id="add-next" /></div>
      <div class="form-field" style="margin-bottom:12px"><label>Link</label><input id="add-link" placeholder="https://..." /></div>
      <div id="add-preview-box" class="card" style="display:none;margin-bottom:12px;background:#0f172a"></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        <button id="add-preview-btn" class="secondary">Preview &amp; Check Duplicates</button>
        <button id="add-save-btn" class="ok" style="display:none">Confirm &amp; Save</button>
      </div>
    </div>
  </div>

  <!-- Import CSV Modal -->
  <div id="csv-modal" class="modal-backdrop">
    <div class="modal">
      <div class="modal-head">
        <h2>Import CSV</h2>
        <button class="secondary sm" onclick="closeModal('csv-modal')">Close</button>
      </div>
      <p class="sub" style="margin-bottom:8px">Columns: <code>company,role,type,platform,status,due_at,link,next_step</code></p>
      <div id="csv-msg" class="banner"></div>
      <div style="margin-bottom:8px">
        <input id="csv-file" type="file" accept=".csv,text/csv" />
      </div>
      <textarea id="csv-text" placeholder="company,role,type,platform,status,due_at,link,next_step&#10;Acme Corp,Backend Intern,job,LinkedIn,Applied,,https://linkedin.com/jobs/1,Wait for reply"></textarea>
      <div style="display:flex;gap:8px;margin:10px 0;flex-wrap:wrap">
        <button id="csv-preview-btn" class="secondary">Preview &amp; Check Duplicates</button>
        <button id="csv-import-btn" class="ok" style="display:none">Confirm Import (Skip Duplicates)</button>
      </div>
      <div id="csv-preview-wrap" class="table-wrap" style="display:none">
        <table>
          <thead><tr><th>Company</th><th>Role</th><th>Type</th><th>Status</th><th>Duplicate?</th></tr></thead>
          <tbody id="csv-preview-body"></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    const TOKEN_KEY = "applypilot_owner_token";
    let dashboardData = null;
    let activeTab = "all";
    let activeCard = "";
    let currentDetailId = null;
    let manualPayload = null;
    let csvPreviewRows = [];
    let refreshTimer = null;

    function esc(v) {
      return String(v ?? "").replace(/[&<>"']/g, (c) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      }[c]));
    }

    function safeUrl(url) {
      const s = String(url || "").trim();
      if (!s) return "";
      try {
        const u = new URL(s);
        return (u.protocol === "http:" || u.protocol === "https:") ? u.href : "";
      } catch {
        return "";
      }
    }

    function statusClass(status) {
      return "st-" + String(status || "Applied").replace(/\s+/g, "-");
    }

    function fmtDate(iso) {
      if (!iso) return "-";
      const d = new Date(iso);
      if (isNaN(d.getTime())) return esc(iso);
      return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
    }

    function getHeaders() {
      const tok = sessionStorage.getItem(TOKEN_KEY) || "";
      const h = { "Content-Type": "application/json" };
      if (tok) h["X-Owner-Token"] = tok;
      return h;
    }

    async function apiFetch(url, opts = {}) {
      const res = await fetch(url, { ...opts, headers: { ...getHeaders(), ...(opts.headers || {}) } });
      if (res.status === 401) {
        showLogin("Session locked or invalid owner token.");
        throw new Error("Unauthorized");
      }
      return res;
    }

    function showBanner(id, msg, kind = "info") {
      const el = document.getElementById(id);
      if (!msg) { el.className = "banner"; el.textContent = ""; return; }
      el.className = `banner ${kind}`;
      el.textContent = msg;
    }

    function showLogin(errMsg = "") {
      if (refreshTimer) clearInterval(refreshTimer);
      document.getElementById("app-view").style.display = "none";
      document.getElementById("login-view").style.display = "block";
      showBanner("login-error", errMsg, errMsg ? "error" : "");
    }

    function closeModal(id) {
      document.getElementById(id).classList.remove("open");
    }

    async function initApp() {
      try {
        const st = await (await fetch("/api/auth/status")).json();
        const savedToken = sessionStorage.getItem(TOKEN_KEY) || "";
        document.getElementById("logout-btn").style.display = st.token_required ? "inline-flex" : "none";
        if (st.token_required && !savedToken) {
          showLogin("");
          return;
        }
        document.getElementById("login-view").style.display = "none";
        document.getElementById("app-view").style.display = "block";
        await loadDashboard();
        if (refreshTimer) clearInterval(refreshTimer);
        refreshTimer = setInterval(loadDashboard, 10000);
      } catch (err) {
        showBanner("global-banner", "Failed to initialize dashboard: " + err.message, "error");
      }
    }

    async function loadDashboard() {
      try {
        const res = await apiFetch("/api/dashboard");
        if (!res.ok) throw new Error("HTTP " + res.status);
        dashboardData = await res.json();
        showBanner("global-banner", "");
        document.getElementById("demo-badge").style.display = dashboardData.demo_mode ? "inline-block" : "none";
        const hasDemoRows = dashboardData.opportunities.some(o => o.is_demo);
        document.getElementById("demo-clear-btn").style.display = hasDemoRows ? "inline-flex" : "none";
        document.getElementById("demo-seed-btn").style.display = hasDemoRows ? "none" : "inline-flex";
        document.getElementById("sync-meta").textContent =
          "Auto-refreshes every 10s • Last updated " + new Date().toLocaleTimeString();
        renderSummary();
        renderNeedsAction();
        populatePlatformFilter();
        renderTable();
      } catch (err) {
        if (err.message !== "Unauthorized") {
          showBanner("global-banner", "Could not load dashboard data: " + err.message, "error");
        }
      }
    }

    function renderSummary() {
      const s = dashboardData.summary;
      document.getElementById("sum-total").textContent = s.total_applied;
      document.getElementById("sum-upcoming").textContent = s.upcoming;
      document.getElementById("sum-awaiting").textContent = s.awaiting_result;
      document.getElementById("sum-selected").textContent = s.selected;
      document.getElementById("sum-rejected").textContent = s.rejected;

      document.querySelectorAll(".stat-card").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.card === activeCard);
      });
    }

    function renderNeedsAction() {
      const na = dashboardData.needs_action;
      document.getElementById("cnt-48h").textContent = na.deadlines_48h.length;
      document.getElementById("cnt-pending").textContent = na.pending_confirmations.length;
      document.getElementById("cnt-followups").textContent = na.followups_due.length;

      const b48 = document.getElementById("box-48h");
      b48.innerHTML = na.deadlines_48h.length
        ? na.deadlines_48h.map(o => `
            <div class="action-item clickable" onclick="openDetail(${o.id})">
              <strong>${esc(o.company)}</strong> — ${esc(o.role || o.type)}<br/>
              <span class="sub">Due: ${fmtDate(o.due_at)}</span>
            </div>
          `).join("")
        : '<div class="empty">None due within 48h</div>';

      const bPend = document.getElementById("box-pending");
      bPend.innerHTML = na.pending_confirmations.length
        ? na.pending_confirmations.map(q => `
            <div class="action-item">
              <div style="margin-bottom:6px;white-space:pre-wrap">${esc(q.question)}</div>
              <div style="display:flex;gap:6px">
                <button class="ok sm" onclick="answerPending(${q.id}, 'yes')">Confirm</button>
                <button class="secondary sm" onclick="answerPending(${q.id}, 'no')">Dismiss</button>
              </div>
            </div>
          `).join("")
        : '<div class="empty">No pending confirmations</div>';

      const bFol = document.getElementById("box-followups");
      bFol.innerHTML = na.followups_due.length
        ? na.followups_due.map(o => `
            <div class="action-item clickable" onclick="openDetail(${o.id})">
              <strong>${esc(o.company)}</strong> — ${esc(o.role || o.type)}<br/>
              <span class="sub">Applied: ${fmtDate(o.created_at)}</span>
            </div>
          `).join("")
        : '<div class="empty">No follow-ups due</div>';
    }

    function populatePlatformFilter() {
      const sel = document.getElementById("f-platform");
      const current = sel.value;
      const platforms = [...new Set(dashboardData.opportunities.map(o => o.platform).filter(Boolean))].sort();
      sel.innerHTML = '<option value="">All Platforms</option>' +
        platforms.map(p => `<option value="${esc(p)}">${esc(p)}</option>`).join("");
      sel.value = platforms.includes(current) ? current : "";
    }

    function filterByTab(opps) {
      if (activeTab === "upcoming") {
        const list = opps.filter(o =>
          ["Round Scheduled", "Shortlisted", "Registered"].includes(o.status) ||
          (o.due_at && !["Completed", "Selected", "Rejected", "No Response"].includes(o.status))
        );
        return list.sort((a, b) => {
          const da = a.due_at ? Date.parse(a.due_at) : Number.MAX_SAFE_INTEGER;
          const db = b.due_at ? Date.parse(b.due_at) : Number.MAX_SAFE_INTEGER;
          return (isNaN(da) ? Number.MAX_SAFE_INTEGER : da) - (isNaN(db) ? Number.MAX_SAFE_INTEGER : db);
        });
      }
      if (activeTab === "applied") {
        return opps.filter(o => ["Applied", "Registered"].includes(o.status));
      }
      if (activeTab === "completed") {
        return opps.filter(o => ["Completed", "Submitted"].includes(o.status));
      }
      if (activeTab === "closed") {
        return opps.filter(o => ["Selected", "Rejected", "No Response"].includes(o.status));
      }
      return opps;
    }

    function renderTable() {
      const q = document.getElementById("f-search").value.trim().toLowerCase();
      const t = document.getElementById("f-type").value;
      const p = document.getElementById("f-platform").value;
      const st = document.getElementById("f-status").value;

      let list = filterByTab([...dashboardData.opportunities]);
      list = list.filter(o => {
        if (t && o.type !== t) return false;
        if (p && o.platform !== p) return false;
        if (st && o.status !== st) return false;
        if (q) {
          const hay = `${o.company} ${o.role} ${o.location} ${o.platform} ${o.next_step} ${o.round}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

      const tbody = document.getElementById("opps-tbody");
      if (!list.length) {
        tbody.innerHTML = '<tr><td colspan="10" class="empty">No applications match this tab or filter yet.</td></tr>';
        return;
      }

      tbody.innerHTML = list.map(o => {
        const href = safeUrl(o.link);
        const step = [o.round, o.next_step].filter(Boolean).join(" — ");
        return `
          <tr class="data-row" onclick="openDetail(${o.id})">
            <td><strong>${esc(o.company)}</strong>${o.is_demo ? ' <span class="status-pill st-No-Response">DEMO</span>' : ""}</td>
            <td>${esc(o.role || "-")}</td>
            <td>${esc(o.location || "-")}</td>
            <td>${esc(o.type === "hackathon" ? "Hackathon" : "Job")}</td>
            <td>${esc(o.platform || "-")}</td>
            <td>${fmtDate(o.created_at)}</td>
            <td><span class="status-pill ${statusClass(o.status)}">${esc(o.status)}</span></td>
            <td>${esc(step || "-")}</td>
            <td>${fmtDate(o.due_at)}</td>
            <td onclick="event.stopPropagation()">${href ? `<a href="${esc(href)}" target="_blank" rel="noopener">Open</a>` : "-"}</td>
          </tr>
        `;
      }).join("");
    }

    async function answerPending(id, answer) {
      await apiFetch("/api/confirm", {
        method: "POST",
        body: JSON.stringify({ question_id: id, answer })
      });
      await loadDashboard();
    }

    async function openDetail(id) {
      currentDetailId = id;
      showBanner("detail-error", "");
      document.getElementById("delete-confirm-box").style.display = "none";
      document.getElementById("delete-ask-btn").style.display = "inline-flex";
      const res = await apiFetch(`/api/opportunities/${id}`);
      if (!res.ok) return;
      const data = await res.json();
      const o = data.opportunity;

      document.getElementById("detail-title").textContent = `${o.company} (${o.role || o.type})`;
      document.getElementById("ed-company").value = o.company || "";
      document.getElementById("ed-role").value = o.role || "";
      document.getElementById("ed-location").value = o.location || "";
      document.getElementById("ed-type").value = o.type || "job";
      document.getElementById("ed-platform").value = o.platform || "";
      document.getElementById("ed-status").value = o.status || "Applied";
      document.getElementById("ed-round").value = o.round || "";
      document.getElementById("ed-next").value = o.next_step || "";
      document.getElementById("ed-due").value = o.due_at || "";
      document.getElementById("ed-link").value = o.link || "";

      const tl = document.getElementById("detail-timeline");
      tl.innerHTML = data.updates.length
        ? data.updates.map(u => `
            <div class="timeline-item">
              <div>${esc(u.summary)}</div>
              <div class="timeline-meta">${esc(u.source)} • ${fmtDate(u.created_at)}</div>
            </div>
          `).join("")
        : '<div class="empty">No updates logged yet.</div>';

      document.getElementById("detail-modal").classList.add("open");
    }

    document.getElementById("save-edit-btn").addEventListener("click", async () => {
      if (!currentDetailId) return;
      const body = {
        company: document.getElementById("ed-company").value.trim(),
        role: document.getElementById("ed-role").value.trim(),
        location: document.getElementById("ed-location").value.trim(),
        type: document.getElementById("ed-type").value,
        platform: document.getElementById("ed-platform").value.trim(),
        status: document.getElementById("ed-status").value,
        round: document.getElementById("ed-round").value.trim(),
        next_step: document.getElementById("ed-next").value.trim(),
        due_at: document.getElementById("ed-due").value.trim(),
        link: document.getElementById("ed-link").value.trim(),
      };
      const res = await apiFetch(`/api/opportunities/${currentDetailId}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        showBanner("detail-error", "Failed to save changes", "error");
        return;
      }
      closeModal("detail-modal");
      await loadDashboard();
    });

    document.getElementById("delete-ask-btn").addEventListener("click", () => {
      document.getElementById("delete-ask-btn").style.display = "none";
      document.getElementById("delete-confirm-box").style.display = "inline-flex";
    });
    document.getElementById("delete-no-btn").addEventListener("click", () => {
      document.getElementById("delete-confirm-box").style.display = "none";
      document.getElementById("delete-ask-btn").style.display = "inline-flex";
    });
    document.getElementById("delete-yes-btn").addEventListener("click", async () => {
      if (!currentDetailId) return;
      await apiFetch(`/api/opportunities/${currentDetailId}`, { method: "DELETE" });
      closeModal("detail-modal");
      await loadDashboard();
    });

    // Summary cards click -> filter
    document.querySelectorAll(".stat-card").forEach(btn => {
      btn.addEventListener("click", () => {
        activeCard = btn.dataset.card;
        document.getElementById("f-status").value = "";
        if (activeCard === "all") activeTab = "all";
        else if (activeCard === "upcoming") activeTab = "upcoming";
        else if (activeCard === "awaiting") activeTab = "completed";
        else if (activeCard === "selected") { activeTab = "all"; document.getElementById("f-status").value = "Selected"; }
        else if (activeCard === "rejected") { activeTab = "all"; document.getElementById("f-status").value = "Rejected"; }
        document.querySelectorAll(".tab-btn").forEach(t => t.classList.toggle("active", t.dataset.tab === activeTab));
        renderSummary();
        renderTable();
      });
    });

    document.querySelectorAll(".tab-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        activeTab = btn.dataset.tab;
        activeCard = "";
        document.querySelectorAll(".tab-btn").forEach(t => t.classList.toggle("active", t === btn));
        renderSummary();
        renderTable();
      });
    });

    ["f-search", "f-type", "f-platform", "f-status"].forEach(id => {
      document.getElementById(id).addEventListener("input", renderTable);
      document.getElementById(id).addEventListener("change", renderTable);
    });

    document.getElementById("f-reset").addEventListener("click", () => {
      document.getElementById("f-search").value = "";
      document.getElementById("f-type").value = "";
      document.getElementById("f-platform").value = "";
      document.getElementById("f-status").value = "";
      activeCard = "";
      renderSummary();
      renderTable();
    });

    // Add Manually
    document.getElementById("open-add-btn").addEventListener("click", () => {
      manualPayload = null;
      showBanner("add-msg", "");
      document.getElementById("add-preview-box").style.display = "none";
      document.getElementById("add-save-btn").style.display = "none";
      document.getElementById("add-modal").classList.add("open");
    });

    document.getElementById("add-preview-btn").addEventListener("click", async () => {
      const company = document.getElementById("add-company").value.trim();
      if (!company) { showBanner("add-msg", "Company / Event name is required.", "error"); return; }
      const dueRaw = document.getElementById("add-due").value.trim();
      manualPayload = {
        company,
        role: document.getElementById("add-role").value.trim(),
        location: document.getElementById("add-location").value.trim(),
        type: document.getElementById("add-type").value,
        platform: document.getElementById("add-platform").value.trim(),
        status: document.getElementById("add-status").value,
        due_at: dueRaw ? (dueRaw.length === 16 ? dueRaw + ":00+05:30" : dueRaw) : "",
        next_step: document.getElementById("add-next").value.trim(),
        link: document.getElementById("add-link").value.trim(),
      };
      const res = await apiFetch("/api/opportunities/manual/preview", {
        method: "POST",
        body: JSON.stringify(manualPayload),
      });
      const prev = await res.json();
      const box = document.getElementById("add-preview-box");
      box.style.display = "block";
      box.innerHTML = `
        <div><strong>Preview:</strong> ${esc(manualPayload.company)} — ${esc(manualPayload.role || manualPayload.type)} (${esc(manualPayload.status)})</div>
        <div class="sub">${prev.duplicate_count ? `Warning: ${prev.duplicate_count} duplicate(s) found.` : "No duplicates found."}</div>
      `;
      document.getElementById("add-save-btn").style.display = "inline-flex";
    });

    document.getElementById("add-save-btn").addEventListener("click", async () => {
      if (!manualPayload) return;
      const res = await apiFetch("/api/opportunities/manual", {
        method: "POST",
        body: JSON.stringify(manualPayload),
      });
      if (!res.ok) { showBanner("add-msg", "Failed to save.", "error"); return; }
      closeModal("add-modal");
      ["add-company", "add-role", "add-location", "add-platform", "add-due", "add-next", "add-link"].forEach(id => {
        document.getElementById(id).value = "";
      });
      await loadDashboard();
    });

    // CSV Import
    document.getElementById("open-csv-btn").addEventListener("click", () => {
      csvPreviewRows = [];
      showBanner("csv-msg", "");
      document.getElementById("csv-preview-wrap").style.display = "none";
      document.getElementById("csv-import-btn").style.display = "none";
      document.getElementById("csv-modal").classList.add("open");
    });

    document.getElementById("csv-file").addEventListener("change", async (e) => {
      const file = e.target.files[0];
      if (!file) return;
      document.getElementById("csv-text").value = await file.text();
    });

    document.getElementById("csv-preview-btn").addEventListener("click", async () => {
      const csv_text = document.getElementById("csv-text").value.trim();
      if (!csv_text) { showBanner("csv-msg", "Paste CSV text or upload a file first.", "error"); return; }
      const res = await apiFetch("/api/csv/preview", {
        method: "POST",
        body: JSON.stringify({ csv_text }),
      });
      const data = await res.json();
      csvPreviewRows = data.rows || [];
      showBanner("csv-msg", `Parsed ${csvPreviewRows.length} row(s), ${data.duplicate_count} duplicate(s).`, "info");
      document.getElementById("csv-preview-body").innerHTML = csvPreviewRows.map(r => `
        <tr>
          <td>${esc(r.company)}</td>
          <td>${esc(r.role || "-")}</td>
          <td>${esc(r.type)}</td>
          <td>${esc(r.status)}</td>
          <td>${r.is_duplicate ? '<span class="status-pill st-Rejected">Duplicate</span>' : '<span class="status-pill st-Selected">New</span>'}</td>
        </tr>
      `).join("") || '<tr><td colspan="5" class="empty">No valid rows found.</td></tr>';
      document.getElementById("csv-preview-wrap").style.display = "block";
      document.getElementById("csv-import-btn").style.display = csvPreviewRows.length ? "inline-flex" : "none";
    });

    document.getElementById("csv-import-btn").addEventListener("click", async () => {
      const res = await apiFetch("/api/csv/import", {
        method: "POST",
        body: JSON.stringify({ rows: csvPreviewRows, skip_duplicates: true }),
      });
      const data = await res.json();
      closeModal("csv-modal");
      showBanner("global-banner", `CSV imported: ${data.imported} added, ${data.skipped} skipped.`, "info");
      await loadDashboard();
    });

    // Reminders & Auth
    document.getElementById("check-rem-btn").addEventListener("click", async () => {
      const res = await apiFetch("/api/reminders/check", { method: "POST" });
      const data = await res.json();
      showBanner(
        "global-banner",
        data.dispatched ? `Dispatched ${data.dispatched} reminder(s): ${data.alerts.join(" | ")}` : "No due reminders right now.",
        "info"
      );
      await loadDashboard();
    });

    document.getElementById("refresh-btn").addEventListener("click", loadDashboard);

    document.getElementById("demo-seed-btn").addEventListener("click", async () => {
      await apiFetch("/api/demo/seed", { method: "POST" });
      await loadDashboard();
    });

    document.getElementById("demo-clear-btn").addEventListener("click", async () => {
      await apiFetch("/api/demo/clear", { method: "DELETE" });
      await loadDashboard();
    });

    document.getElementById("login-btn").addEventListener("click", async () => {
      const token = document.getElementById("login-token").value.trim();
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ token }),
      });
      if (!res.ok) {
        showBanner("login-error", "Invalid owner token.", "error");
        return;
      }
      sessionStorage.setItem(TOKEN_KEY, token);
      await initApp();
    });

    document.getElementById("logout-btn").addEventListener("click", () => {
      sessionStorage.removeItem(TOKEN_KEY);
      initApp();
    });

    initApp();
  </script>
</body>
</html>
"""
