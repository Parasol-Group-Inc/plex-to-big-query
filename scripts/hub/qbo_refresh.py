"""The QuickBooks tab's "Refresh monthly" view: a button per company that re-pulls the monthly
P&L and Balance Sheet tables after finance edits entries in QuickBooks (since 2026-12-14).

The page cannot reach Cloud Run. It calls the viewer's own claude.ai BigQuery connector
(capability `mcp`) to run `CALL parasolpipelines.qbo_control.request_refresh('<company>')`.
That procedure enforces the 15-minute cooldown and records who asked; the
`qbo-refresh-dispatcher` service in quickbooks-to-biquery picks the request up within
5 minutes (06:00-16:55 MT) and runs that company's reports service for the monthly tables
only. Flow and every safeguard: quickbooks-to-biquery docs/MANUAL_REFRESH.md.

Page-side safeguards: the button disables itself on press until the answer is back (no double
submit), stays disabled with a countdown while the company is inside its cooldown, and
company keys come from the fixed list below, never from input. Every press and answer is
logged to the console and to the view's own activity list.
"""

from __future__ import annotations

import json

# Declared on the hub artifact together with the Pending tab's db/user capabilities.
MCP_CAPABILITY = {"servers": [{"server": "Google Cloud BigQuery",
                               "tools": ["execute_sql", "execute_sql_readonly"]}]}

COMPANIES = [  # key (as the procedure expects), label, nightly jobs (MT) the dispatcher keeps clear of
    ("pcs", "PCS", "18:00 and 22:00"),
    ("qsm", "QSM", "18:30 and 20:30"),
    ("kaya", "Kaya", "21:00 and 21:30"),
    ("odf", "ODF", "20:00"),
    ("shipcentral", "Ship Central", "19:00 and 19:30"),
    ("sclogistics", "SC Logistics", "17:30 and 22:30"),
]
QUEUE = "parasolpipelines.qbo_control.refresh_requests"


def view() -> str:
    rows = "".join(
        f'<tr data-rf="{k}"><td><b>{label}</b><div class="rf-sub">nightly {at} MT</div></td>'
        f'<td class="rf-st">-</td><td class="rf-last">-</td>'
        f'<td><button class="btn rf-go" type="button" data-rf-go="{k}" disabled>Refresh {label}</button>'
        f'<div class="rf-note" aria-live="polite"></div></td></tr>'
        for k, label, at in COMPANIES)
    return f"""<div class="ref" id="qbo-refresh">
<div class="block"><h2>Refresh the monthly tables</h2>
<p class="lede">After you change entries in QuickBooks, press a company's button to re-pull its <b>monthly P&amp;L and
Balance Sheet</b> (rolling 14 months) instead of waiting for tonight. The daily snapshot tables are not touched.</p>
<ul class="plain rf-rules">
<li><b>Within about 5 minutes</b> the refresh starts; it takes about a minute. The status below updates by itself.</li>
<li><b>Once per company every 15 minutes.</b> The button shows when it is available again.</li>
<li><b>Runs 06:00-16:55 Mountain Time</b>, and never within 30 minutes of that company's nightly jobs. A request made outside those hours waits until it may run.</li>
<li>Each refresh sends the usual summary email, marked "(manual refresh)".</li>
</ul>
<div class="rf-msg" id="rf-msg">Connecting to BigQuery...</div>
<div class="scroll"><table class="rf-tbl"><thead><tr><th>Company</th><th>Latest refresh</th><th>Result</th><th></th></tr></thead>
<tbody>{rows}</tbody></table></div>
<div class="rf-bar"><button class="lk" type="button" id="rf-reload">Reload status</button>
<span class="rf-sub" id="rf-asof"></span></div>
<details class="how"><summary>Recent requests (7 days) and this session's activity</summary>
<div class="scroll"><table class="rf-tbl"><thead><tr><th>Requested (MT)</th><th>Company</th><th>By</th><th>Status</th><th>Result</th></tr></thead>
<tbody id="rf-log"><tr><td colspan="5">-</td></tr></tbody></table></div>
<ol class="rf-act" id="rf-act"></ol>
<p class="rf-sub">Queue: <code>{QUEUE}</code>. How it works: quickbooks-to-biquery <code>docs/MANUAL_REFRESH.md</code>.</p>
</details></div></div>"""


CSS = """
#qbo-refresh .rf-tbl{width:100%;border-collapse:collapse;font-size:14px}
#qbo-refresh .rf-tbl th,#qbo-refresh .rf-tbl td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
#qbo-refresh .rf-sub{font-size:12px;color:var(--muted)}
#qbo-refresh .rf-note{font-size:12.5px;margin-top:6px;color:var(--muted);max-width:32ch}
#qbo-refresh .rf-go{min-height:40px;min-width:140px}
#qbo-refresh .rf-go[disabled]{opacity:.55;cursor:not-allowed}
#qbo-refresh .rf-msg{margin:10px 0;padding:10px 12px;border:1px dashed var(--line);border-radius:8px;font-size:13.5px}
#qbo-refresh .rf-msg.err{border-color:var(--bad,#b42318);color:var(--bad,#b42318)}
#qbo-refresh .rf-msg:empty{display:none}
#qbo-refresh .rf-bar{display:flex;gap:12px;align-items:center;margin-top:10px}
#qbo-refresh .rf-act{font-size:12.5px;color:var(--muted);margin:8px 0}
#qbo-refresh .st{font-weight:600}
#qbo-refresh .st-done{color:var(--ok,#17803d)} #qbo-refresh .st-failed,#qbo-refresh .st-rejected{color:var(--bad,#b42318)}
#qbo-refresh .st-queued,#qbo-refresh .st-running,#qbo-refresh .st-partial{color:var(--warn,#a35b00)}
#qbo-refresh .scroll{overflow-x:auto}
"""

JS_TEMPLATE = r"""
(() => {
  const root = document.getElementById("qbo-refresh"); if (!root) return;
  const COMPANIES = __COMPANIES__;
  const QUEUE = __QUEUE__;
  const PROJECT = "parasolpipelines";
  const SERVER = "Google Cloud BigQuery";
  const COOLDOWN_MS = 15 * 60 * 1000;
  const $ = s => root.querySelector(s);
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
  const mt = t => t ? new Date(t).toLocaleString("en-US", {timeZone: "America/Denver", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit"}) : "";
  const clock = t => new Date(t).toLocaleTimeString("en-US", {timeZone: "America/Denver", hour: "2-digit", minute: "2-digit"});
  let mcp = null, latest = {}, inFlight = {}, pollTimer = null, ready = false;

  function activity(text, level) {
    const line = new Date().toLocaleTimeString() + "  " + text;
    (level === "error" ? console.error : console.info)("[qbo-refresh] " + text);
    const li = document.createElement("li"); li.textContent = line;
    $("#rf-act").prepend(li);
  }
  function banner(text, err) { const m = $("#rf-msg"); m.textContent = text || ""; m.classList.toggle("err", !!err); }

  // BigQuery connector answers: {schema:{fields:[{name}]}, rows:[{f:[{v}]}]}; also accept plain row objects or JSON text.
  function rowsOf(payload) {
    let p = payload;
    if (typeof p === "string") { try { p = JSON.parse(p); } catch (e) { return []; } }
    if (p && p.structuredContent) p = p.structuredContent;
    if (p && Array.isArray(p.content) && p.content[0] && typeof p.content[0].text === "string") {
      try { p = JSON.parse(p.content[0].text); } catch (e) { return []; }
    }
    if (!p || !Array.isArray(p.rows)) return [];
    const names = (p.schema && p.schema.fields || []).map(f => f.name);
    return p.rows.map(r => {
      if (!r || !Array.isArray(r.f)) return r;
      const o = {}; r.f.forEach((c, i) => { o[names[i]] = c ? c.v : null; }); return o;
    });
  }
  // BigQuery returns TIMESTAMP as epoch seconds (string, may be fractional) or ISO text.
  const ts = v => v == null ? null : (/^\d+(\.\d+)?(E\d+)?$/i.test(String(v)) ? Number(v) * 1000 : Date.parse(v));

  function explain(err) {
    const code = err && (err.code || (err.error && err.error.code));
    const text = String((err && (err.message || err.reason)) || err || "");
    if (code === "server_not_connected" || /not.?connected/i.test(text))
      return "Your claude.ai account has no Google Cloud BigQuery connector. Connect it in claude.ai Settings > Connectors, then reload this page.";
    if (/permission|denied|403|access/i.test(text))
      return "Your Google account may not queue refreshes. Ask Emilio to add you (quickbooks-to-biquery deploy/services.json manual_refresh).";
    if (/concurrent|aborted/i.test(text))
      return "Someone pressed at the same moment; reload the status and try again.";
    return "BigQuery said: " + text.slice(0, 300);
  }

  async function sql(tool, query) {
    const result = await mcp.callTool(SERVER, tool, {projectId: PROJECT, query});
    return rowsOf(result && result.payload !== undefined ? result.payload : result);
  }

  function render() {
    const now = Date.now();
    let pending = false;
    COMPANIES.forEach(([key]) => {
      const tr = root.querySelector(`tr[data-rf="${key}"]`); if (!tr) return;
      const r = latest[key], btn = tr.querySelector(".rf-go"), note = tr.querySelector(".rf-note");
      const st = r ? r.status : null;
      if (st === "queued" || st === "running") pending = true;
      tr.querySelector(".rf-st").innerHTML = r
        ? `<span class="st st-${esc(st)}">${esc(st)}</span><div class="rf-sub">${esc(mt(ts(r.requested_at)))} by ${esc((r.requested_by || "").split("@")[0])}</div>`
        : '<span class="rf-sub">none yet</span>';
      tr.querySelector(".rf-last").textContent = r ? (r.result_message || "") : "";
      const next = r && st !== "rejected" ? ts(r.requested_at) + COOLDOWN_MS : 0;
      if (inFlight[key]) { btn.disabled = true; return; }
      if (!ready) { btn.disabled = true; return; }
      if (next > now) { btn.disabled = true; note.textContent = "Available again at " + clock(next) + " MT"; }
      else { btn.disabled = false; if (!note.dataset.keep) note.textContent = ""; }
    });
    return pending;
  }

  async function load() {
    if (!mcp) return;
    try {
      const rows = await sql("execute_sql_readonly",
        `SELECT request_id, client, requested_by, requested_at, status, result_message FROM \`${QUEUE}\` ` +
        "WHERE requested_at > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY) ORDER BY requested_at DESC LIMIT 50");
      latest = {};
      rows.forEach(r => { if (!latest[r.client]) latest[r.client] = r; });
      $("#rf-log").innerHTML = rows.length ? rows.map(r => `<tr><td>${esc(mt(ts(r.requested_at)))}</td><td>${esc(r.client)}</td>` +
        `<td>${esc(r.requested_by)}</td><td><span class="st st-${esc(r.status)}">${esc(r.status)}</span></td><td>${esc(r.result_message)}</td></tr>`).join("")
        : '<tr><td colspan="5">No requests in the last 7 days.</td></tr>';
      ready = true; banner("");
      $("#rf-asof").textContent = "Status as of " + clock(Date.now()) + " MT";
    } catch (err) {
      ready = false; banner(explain(err), true); activity("status read failed: " + explain(err), "error");
    }
    const pending = render();
    clearTimeout(pollTimer);
    // Re-read every 30 s while something is queued or running, every 2 min otherwise, only while visible.
    pollTimer = setTimeout(() => { if (!root.closest("[hidden]")) load(); else render(); }, pending ? 30000 : 120000);
  }

  async function press(key) {
    const company = COMPANIES.find(c => c[0] === key); if (!company || inFlight[key]) return;
    const btn = root.querySelector(`[data-rf-go="${key}"]`), note = btn.parentElement.querySelector(".rf-note");
    inFlight[key] = true; btn.disabled = true; btn.textContent = "Requesting...";
    note.dataset.keep = "1"; note.textContent = "";
    activity(`requested ${company[1]}`);
    try {
      const out = (await sql("execute_sql", "CALL `parasolpipelines.qbo_control.request_refresh`('" + key + "')"))[0] || {};
      if (out.outcome === "queued") {
        note.textContent = "Queued. Starts within about 5 minutes (06:00-16:55 MT).";
        activity(`${company[1]} queued (${out.request_id})`);
      } else if (out.outcome === "cooldown") {
        note.textContent = "Already requested in the last 15 minutes. Available at " + clock(ts(out.next_allowed_at)) + " MT.";
        activity(`${company[1]} refused: cooldown`);
      } else {
        note.textContent = "Not queued: " + (out.message || "no answer from BigQuery");
        activity(`${company[1]} not queued: ${out.message || "empty answer"}`, "error");
      }
    } catch (err) {
      note.textContent = explain(err);
      activity(`${company[1]} failed: ${explain(err)}`, "error");
    } finally {
      btn.textContent = "Refresh " + company[1];
      inFlight[key] = false;
      setTimeout(() => { delete note.dataset.keep; }, 60000);
      await load();
    }
  }

  root.addEventListener("click", e => {
    const b = e.target.closest("[data-rf-go]"); if (b && !b.disabled) press(b.dataset.rfGo);
    if (e.target.closest("#rf-reload")) load();
  });
  setInterval(render, 30000); // countdowns
  (async () => {
    const use = window.claude && window.claude.use;
    mcp = use ? await window.claude.use("mcp") : null;
    if (!mcp) {
      banner("Open the hub in claude.ai, signed in with the Google Cloud BigQuery connector connected, to use these buttons.", true);
      return;
    }
    load();
  })();
})();
"""


def js() -> str:
    return (JS_TEMPLATE.replace("__COMPANIES__", json.dumps([list(c) for c in COMPANIES]))
            .replace("__QUEUE__", json.dumps(QUEUE)))
