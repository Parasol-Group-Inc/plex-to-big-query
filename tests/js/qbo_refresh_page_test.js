const {JSDOM} = require("jsdom"); const fs = require("fs"); const assert = require("assert");
const html = fs.readFileSync(process.argv[2], "utf8"), js = fs.readFileSync(process.argv[3], "utf8");
const sleep = ms => new Promise(r => setTimeout(r, ms));
const now = Date.now() / 1000;
const queuePayload = rows => ({jobComplete: true, schema: {fields: ["request_id","client","requested_by","requested_at","status","result_message"].map(name => ({name}))},
  rows: rows.map(r => ({f: r.map(v => ({v}))}))});
function boot(mcpImpl) {
  const dom = new JSDOM(html, {runScripts: "outside-only"});
  const w = dom.window; const calls = [];
  w.console.info = () => {}; w.console.error = () => {};
  w.claude = {use: async name => name === "mcp" ? (mcpImpl ? {callTool: async (s, t, i) => { calls.push([s, t, i]); return mcpImpl(s, t, i, calls); }} : null) : null};
  w.eval(js);
  return {w, d: w.document, calls};
}
(async () => {
  // 1. status load: QSM requested 3 min ago -> disabled with countdown; PCS enabled
  let callN = 0;
  const t1 = boot((s, tool, input) => {
    assert.strictEqual(s, "Google Cloud BigQuery"); assert.strictEqual(input.projectId, "parasolpipelines");
    if (tool === "execute_sql_readonly") return {payload: queuePayload([["r1","qsm","jennilyn.tockstein@x","" + (now - 180),"running","sent to the reports service"]])};
    callN++;
    return new Promise(res => setTimeout(() => res({payload: {schema: {fields: [{name:"outcome"},{name:"request_id"},{name:"message"},{name:"next_allowed_at"}]},
      rows: [{f: [{v:"queued"},{v:"r2"},{v:"Queued."},{v: String(now + 900)}]}]}}), 50));
  });
  await sleep(100);
  const btn = k => t1.d.querySelector(`[data-rf-go="${k}"]`);
  assert.ok(btn("qsm").disabled, "qsm in cooldown must be disabled");
  assert.match(t1.d.querySelector('tr[data-rf="qsm"] .rf-note').textContent, /Available again at/);
  assert.match(t1.d.querySelector('tr[data-rf="qsm"] .rf-st').textContent, /running/);
  assert.ok(!btn("pcs").disabled, "pcs must be enabled");
  // 2. double click sends one CALL
  btn("pcs").click(); btn("pcs").click(); btn("pcs").dispatchEvent(new t1.w.MouseEvent("click", {bubbles: true}));
  assert.ok(btn("pcs").disabled, "disabled while in flight");
  assert.strictEqual(btn("pcs").textContent, "Requesting...");
  await sleep(150);
  assert.strictEqual(callN, 1, "exactly one CALL for a triple click");
  const callSql = t1.calls.find(c => c[1] === "execute_sql")[2].query;
  assert.strictEqual(callSql, "CALL `parasolpipelines.qbo_control.request_refresh`('pcs')");
  assert.match(t1.d.querySelector('tr[data-rf="pcs"] .rf-note').textContent, /Queued/);
  assert.ok(t1.d.querySelector("#rf-act").textContent.includes("pcs queued") || t1.d.querySelector("#rf-act").textContent.includes("PCS queued"));
  // 3. cooldown answer
  const t3 = boot((s, tool) => tool === "execute_sql_readonly" ? {payload: queuePayload([])} :
    {payload: {schema: {fields: [{name:"outcome"},{name:"request_id"},{name:"message"},{name:"next_allowed_at"}]}, rows: [{f: [{v:"cooldown"},{v:null},{v:"x"},{v:"1.797293372623E9"}]}]}});
  await sleep(80); t3.d.querySelector('[data-rf-go="odf"]').click(); await sleep(80);
  assert.match(t3.d.querySelector('tr[data-rf="odf"] .rf-note').textContent, /Available at \d\d:\d\d/);
  // 4. permission error explained; status read failure shows a red banner and disables buttons
  const t4 = boot(() => { const e = new Error("Access Denied: User does not have bigquery.jobs.create permission"); e.code = "tool_error"; throw e; });
  await sleep(80);
  assert.match(t4.d.querySelector("#rf-msg").textContent, /may not queue refreshes/);
  assert.ok(t4.d.querySelector('[data-rf-go="pcs"]').disabled);
  // 5. no mcp (outside claude.ai) -> explanation, buttons disabled
  const t5 = boot(null); await sleep(50);
  assert.match(t5.d.querySelector("#rf-msg").textContent, /Open the hub in claude.ai/);
  assert.ok(t5.d.querySelector('[data-rf-go="kaya"]').disabled);
  // 6. not connected
  const t6 = boot(() => { const e = new Error("nope"); e.code = "server_not_connected"; throw e; }); await sleep(80);
  assert.match(t6.d.querySelector("#rf-msg").textContent, /Connectors/);
  // 7. values are text, not markup
  const t7 = boot((s, tool) => ({payload: queuePayload([["r9","kaya","<img src=x onerror=alert(1)>@x","" + (now - 3600),"done","<b>hi</b>"]])}));
  await sleep(80);
  assert.ok(!t7.d.querySelector("#rf-log img") && !t7.d.querySelector('tr[data-rf="kaya"] b.x'));
  assert.ok(t7.d.querySelector("#rf-log").textContent.includes("<b>hi</b>"));
  console.log("page tests: 7 passed");
  process.exit(0);
})().catch(e => { console.error(e); process.exit(1); });
