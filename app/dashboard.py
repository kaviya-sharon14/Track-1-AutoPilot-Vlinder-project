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
    .actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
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
    .form-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 10px;
      margin-bottom: 10px;
    }
    input, textarea {
      width: 100%;
      padding: 8px 10px;
      border-radius: 6px;
      border: 1px solid var(--border);
      background: var(--bg);
      color: var(--text);
      font-family: inherit;
      font-size: 13px;
    }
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
    .badge.auto, .badge.sent { background: #14532d; color: #86efac; }
    .badge.ask_user, .badge.pending { background: #78350f; color: #fde68a; }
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
    .alert-box {
      margin-top: 10px;
      padding: 10px 12px;
      border-radius: 8px;
      background: #172554;
      border: 1px solid #1d4ed8;
      font-size: 13px;
      white-space: pre-wrap;
      display: none;
    }
  </style>
</head>
<body>
  <div class="wrap">
    <header>
      <div>
        <h1>ApplyPilot Dashboard <span id="demo-badge" class="badge" style="display:none">DEMO MODE</span></h1>
        <div class="sub">Live pipeline view (auto-refreshes every 5s) — SQLite + Shield + Reminders + Audit Log</div>
      </div>
      <div class="actions">
        <button id="check-rem-btn" class="secondary">Check Due Reminders</button>
        <button id="seed-btn" class="secondary">Seed Demo Data</button>
        <button id="refresh-btn">Refresh</button>
        <a class="btn secondary" href="/docs" target="_blank">API Docs</a>
      </div>
    </header>

    <div class="grid">
      <div class="card"><div class="stat-label">Tracked Opportunities</div><div id="stat-total" class="stat-val">0</div></div>
      <div class="card"><div class="stat-label">Active in Pipeline</div><div id="stat-active" class="stat-val">0</div></div>
      <div class="card"><div class="stat-label">Pending Confirmations</div><div id="stat-pending" class="stat-val">0</div></div>
      <div class="card"><div class="stat-label">Scheduled Reminders</div><div id="stat-reminders" class="stat-val">0</div></div>
    </div>

    <section>
      <h2>I Applied / Track Opportunity Now</h2>
      <div class="card">
        <div class="form-grid">
          <input id="q-company" type="text" placeholder="Company / Event (e.g. Acme Corp)" />
          <input id="q-role" type="text" placeholder="Role / Track (e.g. Backend Intern)" />
          <input id="q-platform" type="text" placeholder="Platform (e.g. LinkedIn, Unstop)" />
          <input id="q-due" type="datetime-local" title="Deadline / Interview Date & Time" />
        </div>
        <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
          <input id="q-link" type="text" placeholder="Job / Hackathon Link (optional)" style="flex:1;min-width:220px" />
          <button id="track-now-btn">Track Now</button>
        </div>
        <div id="track-msg" class="alert-box"></div>
      </div>
    </section>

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
      <h2>Scheduled Reminders (48h &amp; 3h Before Deadline)</h2>
      <table>
        <thead>
          <tr>
            <th>Opportunity</th>
            <th>Kind</th>
            <th>Remind At</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody id="rem-body">
          <tr><td colspan="4" class="empty">Loading...</td></tr>
        </tbody>
      </table>
      <div id="rem-alert" class="alert-box"></div>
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
      document.getElementById("stat-reminders").textContent = (data.reminders || []).length;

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
        oppsBody.innerHTML = '<tr><td colspan="9" class="empty">No opportunities tracked yet. Fill "I Applied / Track Opportunity Now" above or click "Seed Demo Data".</td></tr>';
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

      const remBody = document.getElementById("rem-body");
      const rems = data.reminders || [];
      if (!rems.length) {
        remBody.innerHTML = '<tr><td colspan="4" class="empty">No reminders scheduled yet. Add an opportunity with a Due Date/Time to schedule 48h &amp; 3h reminders automatically.</td></tr>';
      } else {
        remBody.innerHTML = rems.map(r => `
          <tr>
            <td><strong>${esc(r.company)}</strong> ${r.role ? `(${esc(r.role)})` : ""}</td>
            <td>${esc(r.kind)}</td>
            <td>${esc(r.remind_at)}</td>
            <td><span class="badge ${r.sent_at ? "sent" : "pending"}">${r.sent_at ? "Sent" : "Pending"}</span></td>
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

    document.getElementById("track-now-btn").addEventListener("click", async () => {
      const company = document.getElementById("q-company").value.trim();
      const role = document.getElementById("q-role").value.trim();
      const platform = document.getElementById("q-platform").value.trim();
      const dueRaw = document.getElementById("q-due").value.trim();
      const link = document.getElementById("q-link").value.trim();

      if (!company) {
        alert("Please enter a Company or Event name.");
        return;
      }

      const lines = [
        `Company: ${company}`,
        role ? `Role: ${role}` : "",
        platform ? `Platform: ${platform}` : "",
        dueRaw ? `Due: ${dueRaw}:00+05:30` : "",
        link ? `Link: ${link}` : "",
        "Applied"
      ].filter(Boolean).join("\\n");

      const res = await fetch("/api/capture", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: link, title: `${role} - ${company}`, text: lines })
      });
      const out = await res.json();
      const box = document.getElementById("track-msg");
      box.style.display = "block";
      box.textContent = out.status === "pending_confirmation"
        ? "Preview ready below under Pending Confirmations — click Confirm to save & schedule reminders!"
        : out.message;

      document.getElementById("q-company").value = "";
      document.getElementById("q-role").value = "";
      document.getElementById("q-link").value = "";
      await loadDashboard();
    });

    document.getElementById("check-rem-btn").addEventListener("click", async () => {
      const res = await fetch("/api/reminders/check", { method: "POST" });
      const data = await res.json();
      const box = document.getElementById("rem-alert");
      box.style.display = "block";
      box.textContent = data.dispatched
        ? `Dispatched ${data.dispatched} due reminder(s):\\n\\n${data.alerts.join("\\n\\n")}`
        : "No reminders are due right now.";
      await loadDashboard();
    });

    document.getElementById("refresh-btn").addEventListener("click", loadDashboard);
    document.getElementById("seed-btn").addEventListener("click", async () => {
      await fetch("/api/demo/seed", { method: "POST" });
      await loadDashboard();
    });

    loadDashboard();
    setInterval(loadDashboard, 5000);
  </script>
</body>
</html>
"""
