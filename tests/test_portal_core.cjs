const { test } = require("node:test");
const assert = require("node:assert/strict");
const load = () => import("../services/frontend/portal/core.mjs");

test("filters separate unmeasured, disabled, unauthorized and online devices", async () => {
  const { filterDevices, networkSummary } = await load();
  const devices = [
    {
      id: 1,
      name: "Core",
      host: "10.0.0.1",
      status: "online",
      enabled: true,
      authorized: true,
    },
    {
      id: 2,
      name: "DNS",
      host: "10.0.0.2",
      status: "offline",
      enabled: true,
      authorized: true,
    },
    {
      id: 3,
      name: "Old",
      host: "10.0.0.3",
      status: "online",
      enabled: false,
      authorized: true,
    },
    {
      id: 4,
      name: "New",
      host: "10.0.0.4",
      status: "unknown",
      enabled: true,
      authorized: false,
    },
  ];
  assert.equal(filterDevices(devices, "10.0.0.2", "offline").length, 1);
  assert.equal(filterDevices(devices, "core", "online")[0].id, 1);
  assert.equal(filterDevices(devices, "", "disabled")[0].id, 3);
  assert.deepEqual(networkSummary(devices), {
    total: 4,
    online: 1,
    offline: 1,
    unknown: 0,
    disabled: 1,
    unauthorized: 1,
  });
});

test("incident filters distinguish active, recovered, and earlier identities", async () => {
  const { filterIncidents } = await load();
  const rows = [
    { id: 1, device_id: 1 },
    { id: 2, device_id: 1, acknowledged_at: "now" },
    { id: 3, device_id: 2, recovered_at: "now" },
    { id: 4, device_id: 1, superseded_at: "now" },
  ];
  assert.deepEqual(
    filterIncidents(rows, "unacknowledged", "").map((x) => x.id),
    [1],
  );
  assert.deepEqual(
    filterIncidents(rows, "acknowledged", "1").map((x) => x.id),
    [2],
  );
  assert.deepEqual(
    filterIncidents(rows, "recovered", "").map((x) => x.id),
    [3],
  );
  assert.deepEqual(filterIncidents(rows, "open").map((x) => x.id), [1, 2]);
  assert.deepEqual(filterIncidents(rows, "superseded").map((x) => x.id), [4]);
});

test("SSE parser handles UTF-8 byte splits, CRLF splits and multiline data", async () => {
  const { SSEParser } = await load();
  const events = [];
  const parser = new SSEParser((event, data) => events.push([event, data]));
  const data =
    'event: delta\r\ndata: {"text":\r\ndata: "Đã đo"}\r\n\r\nevent: done\ndata: {"status":"ok"}\n\n';
  for (const byte of new TextEncoder().encode(data))
    parser.push(Uint8Array.of(byte));
  parser.finish();
  assert.deepEqual(events, [
    ["delta", { text: "Đã đo" }],
    ["done", { status: "ok" }],
  ]);
});

test("history filters use actual timestamps and CSV defuses spreadsheet formulas", async () => {
  const { historyWindow, csvCell, escapeHTML } = await load();
  const now = Date.parse("2026-12-01T12:00:00Z");
  assert.equal(
    historyWindow(
      [
        { checked_at: "2026-12-01T11:59:00Z" },
        { checked_at: "2026-11-30T10:00:00Z" },
      ],
      1,
      now,
    ).length,
    1,
  );
  assert.equal(csvCell("=1+1"), '"\'=1+1"');
  assert.equal(csvCell('a"b'), '"a""b"');
  assert.equal(
    escapeHTML('<img onerror="x">'),
    "&lt;img onerror=&quot;x&quot;&gt;",
  );
});

test("AI markdown renders common formatting while escaping untrusted HTML", async () => {
  const { renderMarkdown } = await load();
  const html = renderMarkdown(
    "**Dữ kiện**\n\n- TCP mở\n- <img src=x onerror=alert(1)>",
  );
  assert.match(html, /<strong>Dữ kiện<\/strong>/);
  assert.match(html, /<ul><li>TCP mở<\/li>/);
  assert.match(html, /&lt;img src=x onerror=alert\(1\)&gt;/);
  assert.doesNotMatch(html, /<img/);
});
