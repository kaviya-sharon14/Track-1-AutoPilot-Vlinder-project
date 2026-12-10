"""Minimal self-contained HTML dashboard for visually verifying ApplyPilot."""

DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>ApplyPilot Dashboard</title>
  <style>
    :root {
      --bg: #0f172a;
      --card: #1e293b;
      --border: #334155;
      --text: #f8fafc;
      --muted: #94a3b8;
      --accent: #3b82f6;
      --green: #22c55e;
      --amber: #f59e0b;
      --red: #ef4444;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--text);
      padding: 24px;
    }
    .wrap { max-width: 1120px; margin: 0 auto; }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      margin-bottom: 20px;
      gap: 12px;
      flex-wrap: wrap;
    }
    h1 { margin: 0; font-size: 24px; }
    .sub { color: var(--muted); font-size: 13px; margin-top: 4px; }
    .actions { display: flex; gap: 8px; align-items: center; }
    button, .btn {
      background: var(--accent);
      color: #fff;
      border: none;
      border-radius: 8px;
      padding: 8px 14px;
      font-weight: 600;
      cursor: pointer;
      text-decoration: none;
      font-size: 13px;
    }
    button.secondary, .btn.secondary { background: var(--card); border: 1px solid var(--border); }
    button.ok { background: var(--green); color: #052e16; }
    button.no { background: var(--red); }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 12px;
      margin-bottom: 20px;
    }
    .card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 16px;
    }
    .stat-label { color: var(--muted); font-size: 12px; }
    .stat-val { font-size: 24px; font-weight: 700; margin-top: 4px; }
    section { margin-bottom: 22px; }
    h2 { font-size: 16px; margin: 0 0 10px; }
    table {
      width: 100%;
      border-collapse: collapse;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      overflow: hidden;
      font-size: 13px;
    }
    th, td {
      text-align: left;
      padding: 10px 12px;
      border-bottom: 1px solid var(--border);
      vertical-align: top;
    }
    th { color: var(--muted); font-weight: 600; background: #162033; }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
      background: #334155;
    }
    .badge.auto { background: #14532d; color: #86efac; }
    .badge.ask_user { background: #78350f; color: #fde68a; }
    .badge.block { background: #7f1d1d; color: #fca5a5; }
    .pending-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 12px;
      border-bottom: 1px solid var(--border);
    }
    .pending-item:last-child { border-bottom: none; }
    pre { margin: 0; white-space: pre-wrap; font-family: inherit; font-size: 13px; }
    a { color: #60a5fa; }
    .empty { color: var(--muted); font-size: 13px; padding: 12px; }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>ApplyPilot Dashboard <span id="demo-badge" class="badge" style="display:none">DEMO MODE</span></h1>
        <div class="sub">Autopilot tracker for jobs &amp; hackathons — SQLite + Shield + Audit Log</div>
      </div>
      <div class="actions">
        <button id="seed-btn" class="secondary">Seed Demo Data</button>
        <button id="refresh-btn">Refresh</button>
        <a class="btn secondary" href="/docs" target="_blank">API Docs</a>
      </div>
    </header>

    <div class="grid">
      <div class="card"><div class="stat-label">Tracked Opportunities</div><div id="stat-total" class="stat-val">0</div></div>
      <div class="card"><div class="stat-label">Active</div><div id="stat-active" class="stat-val">0</div></div>
      <div class="card"><div class="stat-label">Pending Confirmations</div><div id="stat-pending" class="stat-val">0</div></div>
      <div class="card"><div class="stat-label">Audit Log Entries</div><div id="stat-audit" class="stat-val">0</div></div>
    </div>

    <section>
      <h2>Pending Confirmations</h2>
      <div class="card" id="pending-list" style="padding:0">
        <div class="empty">No pending confirmations.</div>
      </div>
    </section>

    <section>
      <h2>Tracked Opportunities</h2>
      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Type</th>
            <th>Company / Event</th>
            <th>Role / Track</th>
            <th>Platform</th>
            <th>Status</th>
            <th>Round</th>
            <th>Due At</th>
            <th>Link</th>
          </tr>
        </thead>
        <tbody id="opps-body">
          <tr><td colspan="9" class="empty">Loading...</td></tr>
        </tbody>
      </table>
    </section>

    <section>
      <h2>Recent Audit Log</h2>
      <table>
        <thead>
          <tr>
            <th>Time</th>
            <th>Actor</th>
            <th>Action</th>
            <th>Decision</th>
            <th>Summary</th>
            <th>Reason</th>
          </tr>
        </thead>
        <tbody id="audit-body">
          <tr><td colspan="6" class="empty">Loading...</td></tr>
        </tbody>
      </table>
    </section>
  </div>

  <script>
    function esc(s) {
      return String(s ?? "").replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
      }[c]));
    }

    async function loadDashboard() {
      const res = await fetch("/api/dashboard");
      const data = await res.json();

      document.getElementById("demo-badge").style.display = data.demo_mode ? "inline-block" : "none";
      document.getElementById("stat-total").textContent = data.opportunities.length;
      const closed = new Set(["Rejected", "No Response", "Selected"]);
      document.getElementById("stat-active").textContent = data.opportunities.filter(o => !closed.has(o.status)).length;
      document.getElementById("stat-pending").textContent = data.pending_questions.length;
      document.getElementById("stat-audit").textContent = data.audit_logs.length;

      const pendingEl = document.getElementById("pending-list");
      if (!data.pending_questions.length) {
        pendingEl.innerHTML = '<div class="empty">No pending confirmations.</div>';
      } else {
        pendingEl.innerHTML = data.pending_questions.map(q => `
          <div class="pending-item">
            <pre>${esc(q.question)}</pre>
            <div style="display:flex;gap:6px;flex-shrink:0">
              <button class="ok" onclick="answerPending(${q.id}, 'yes')">Confirm</button>
              <button class="no" onclick="answerPending(${q.id}, 'no')">Cancel</button>
            </div>
          </div>
        `).join("");
      }

      const oppsBody = document.getElementById("opps-body");
      if (!data.opportunities.length) {
        oppsBody.innerHTML = '<tr><td colspan="9" class="empty">No opportunities tracked yet. Click "Seed Demo Data" or use the Chrome extension / Telegram bot.</td></tr>';
      } else {
        oppsBody.innerHTML = data.opportunities.map(o => `
          <tr>
            <td>#${o.id}</td>
            <td>${esc(o.type)}</td>
            <td><strong>${esc(o.company)}</strong></td>
            <td>${esc(o.role || "-")}</td>
            <td>${esc(o.platform || "-")}</td>
            <td><span class="badge">${esc(o.status)}</span></td>
            <td>${esc(o.round || "-")}</td>
            <td>${esc(o.due_at || "-")}</td>
            <td>${o.link ? `<a href="${esc(o.link)}" target="_blank">Open</a>` : "-"}</td>
          </tr>
        `).join("");
      }

      const auditBody = document.getElementById("audit-body");
      if (!data.audit_logs.length) {
        auditBody.innerHTML = '<tr><td colspan="6" class="empty">No audit entries yet.</td></tr>';
      } else {
        auditBody.innerHTML = data.audit_logs.map(a => `
          <tr>
            <td>${esc(a.timestamp)}</td>
            <td>${esc(a.actor)}</td>
            <td>${esc(a.action)}</td>
            <td><span class="badge ${esc(a.decision)}">${esc(a.decision)}</span></td>
            <td>${esc(a.input_summary)}</td>
            <td>${esc(a.reason)}</td>
          </tr>
        `).join("");
      }
    }

    async function answerPending(id, answer) {
      await fetch("/api/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question_id: id, answer })
      });
      await loadDashboard();
    }

    document.getElementById("refresh-btn").addEventListener("click", loadDashboard);
    document.getElementById("seed-btn").addEventListener("click", async () => {
      await fetch("/api/demo/seed", { method: "POST" });
      await loadDashboard();
    });

    loadDashboard();
  </script>
</body>
</html>
"""
