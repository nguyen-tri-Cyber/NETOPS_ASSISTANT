/* Run against tests/portal_browser_server.py, with a dedicated disposable database.
 * PORTAL_BROWSER_NODE_MODULES points at externally installed playwright + @axe-core/playwright.
 * No fixture rows enter production; actual probes run against this loopback test server.
 */
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const modules = process.env.PORTAL_BROWSER_NODE_MODULES;
if (!modules)
  throw Error(
    "Set PORTAL_BROWSER_NODE_MODULES to the test-only node_modules directory",
  );
const { chromium } = require(path.join(modules, "playwright"));
const { default: AxeBuilder } = require(
  path.join(modules, "@axe-core/playwright"),
);
const base = process.env.PORTAL_BROWSER_URL || "http://127.0.0.1:18120";
const artifacts = process.env.PORTAL_BROWSER_ARTIFACTS || "logs/portal-browser";
fs.mkdirSync(artifacts, { recursive: true });

test(
  "portal UI: real DB/probes, roles, every page, errors, charts, AI, responsive and keyboard",
  { timeout: 180000 },
  async () => {
    const browser = await chromium.launch({
      headless: true,
      channel: "chrome",
    });
    const context = await browser.newContext({
      viewport: { width: 1440, height: 1000 },
      acceptDownloads: true,
    });
    context.setDefaultTimeout(15000);
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("console", (message) => {
      if (
        message.type() === "error" &&
        !message.text().includes("Failed to load resource")
      )
        errors.push(message.text());
    });
    page.on("dialog", (dialog) => {
      errors.push("Native dialog: " + dialog.type());
      dialog.dismiss();
    });
    const visible = async (selector) => {
      await page.locator(selector).first().waitFor({ state: "visible" });
    };
    const click = async (selector) => page.locator(selector).first().click();
    const nav = async (name) => {
      await page.locator(`#navigation a[href="#${name}"]`).click();
      await visible(`#navigation a[href="#${name}"][aria-current=page]`);
    };
    const connect = async (role) => {
      await click("#connect-button");
      await page
        .locator("#connection-form input")
        .fill("portal-browser-test-" + role);
      await click("#connection-form button[type=submit]");
      await page.locator("#dialog").waitFor({ state: "hidden" });
      await visible("#connection.live");
    };
    const api = async (method, url, body) => {
      const response = await context.request.fetch(base + "/api/v2" + url, {
        method,
        headers: { Authorization: "Bearer portal-browser-test-admin" },
        data: body,
      });
      assert.ok(response.ok(), method + " " + url + " " + response.status());
      return response.status() === 204 ? null : response.json();
    };
    try {
      // Clean only this test's own rows; the DB name is guarded by the server.
      for (const d of await api("GET", "/devices"))
        await api("DELETE", "/devices/" + d.id);
      await page.goto(base);
      await visible("[data-action=connect]");
      assert.equal(await page.locator(".stat-number").count(), 0);
      await page.screenshot({
        path: path.join(artifacts, "01-onboarding.png"),
        fullPage: true,
      });
      await click("#connect-button");
      await page.locator("#connection-form input").fill("invalid-token");
      await click("#connection-form button[type=submit]");
      await visible("#dialog .form-error");
      assert.match(
        await page.locator("#dialog .form-error").innerText(),
        /Token/,
      );
      await click("#dialog .icon-button[data-close-dialog]");
      await connect("admin");
      await click("#add-device");
      await page.locator("#device-form [name=name]").fill("UI Web");
      await page.locator("#device-form [name=host]").fill("127.0.0.1");
      await page
        .locator("#device-form [name=service_type]")
        .selectOption("http");
      await page.locator("#device-form [name=port]").fill(new URL(base).port);
      await page.locator("#device-form [name=path]").fill("/probe-target");
      await page.locator("#device-form [name=authorized]").check();
      assert.ok(
        await page
          .locator("#device-form")
          .evaluate((form) => form.checkValidity()),
      );
      await click("#device-form button[type=submit]");
      await page.locator("#dialog").waitFor({ state: "hidden" });
      await nav("devices");
      await visible("td .device-name");
      await click("[data-action=edit]");
      await page.locator("#device-form [name=name]").fill("UI Web Updated");
      await click("#device-form button[type=submit]");
      await page.locator("#dialog").waitFor({ state: "hidden" });
      await visible("text=UI Web Updated");
      await click("[data-action=check]");
      await click("#dialog button[type=submit]");
      await page.locator("#dialog").waitFor({ state: "hidden" });
      await visible(".status-badge.online");
      await page.locator("#device-query").fill("does-not-exist");
      await visible("text=Không có thiết bị phù hợp");
      await click("[data-action=clear-device-filter]");
      await click("[data-action=history]");
      await visible(".chart circle");
      assert.equal(await page.locator("#view tbody tr").count(), 1);
      await page.locator("#history-window").selectOption("1");
      await visible(".chart circle");
      // Genuine failed TCP checks create an incident, no synthetic monitoring rows.
      const failed = await api("POST", "/devices", {
        name: "UI Failed TCP",
        host: "127.0.0.1",
        service_type: "tcp",
        port: 1,
        authorized: true,
      });
      for (let i = 0; i < 3; i++)
        await api("POST", `/devices/${failed.id}/check`);
      await nav("overview");
      await click("#refresh");
      await visible(".status-badge.warning");
      await page.screenshot({
        path: path.join(artifacts, "02-dashboard-light.png"),
        fullPage: true,
      });
      await nav("incidents");
      await click("[data-action=acknowledge]");
      await click("#dialog button[type=submit]");
      await page.locator("#dialog").waitFor({ state: "hidden" });
      await visible(".status-badge.acknowledged");
      await page.locator("#incident-status").selectOption("unacknowledged");
      await visible("text=Không có sự cố phù hợp");
      await page.locator("#incident-status").selectOption("open");
      await click("[data-action=incident]");
      await visible("text=Kết quả đã đo");
      assert.equal(await page.locator("details[open]").count(), 0);
      await page.locator(".tooltip-button").first().focus();
      await visible(".tooltip-text");
      await click("[data-action=diagnose]");
      await page.waitForFunction(() =>
        document
          .getElementById("ai-status")
          ?.textContent.includes("không khả dụng"),
      );
      assert.ok(await page.locator("text=Kết quả đã đo").isVisible());
      // Test-only SSE boundary fixture for success, interruption and cancellation.
      await page.route("**/api/v2/devices/*/diagnose", (route) =>
        route.fulfill({
          contentType: "text/event-stream",
          body: 'event: delta\ndata: {"text":"Đã phân tích bằng chứng tiếng Việt."}\n\nevent: done\ndata: {"status":"ok"}\n\n',
        }),
      );
      await click("[data-action=diagnose]");
      await page.waitForFunction(() =>
        document.getElementById("ai-status")?.textContent.includes("hoàn tất"),
      );
      assert.match(await page.locator("#ai-answer").innerText(), /tiếng Việt/);
      await page.unroute("**/api/v2/devices/*/diagnose");
      await page.route("**/api/v2/devices/*/diagnose", (route) =>
        route.fulfill({
          contentType: "text/event-stream",
          body: 'event: delta\ndata: {"text":"Chưa hoàn tất"}\n\n',
        }),
      );
      await click("[data-action=diagnose]");
      await page.waitForFunction(() =>
        document.getElementById("ai-status")?.textContent.includes("gián đoạn"),
      );
      await page.unroute("**/api/v2/devices/*/diagnose");
      await page.route("**/api/v2/devices/*/diagnose", async (route) => {
        await new Promise((r) => setTimeout(r, 1000));
        await route
          .fulfill({
            contentType: "text/event-stream",
            body: 'event: done\ndata: {"status":"ok"}\n\n',
          })
          .catch(() => {});
      });
      await click("[data-action=diagnose]");
      await click("[data-action=cancel-ai]");
      await page.waitForFunction(() =>
        document.getElementById("ai-status")?.textContent.includes("Đã dừng"),
      );
      await page.unroute("**/api/v2/devices/*/diagnose");
      await page.screenshot({
        path: path.join(artifacts, "03-evidence-ai.png"),
        fullPage: true,
      });
      // Recover the same incident using two actual successful HTTP probes.
      await api("PUT", `/devices/${failed.id}`, {
        name: failed.name,
        host: "127.0.0.1",
        service_type: "http",
        port: Number(new URL(base).port),
        path: "/probe-target",
        authorized: true,
      });
      for (let i = 0; i < 2; i++)
        await api("POST", `/devices/${failed.id}/check`);
      await nav("incidents");
      await click("#refresh");
      await page.locator("#incident-status").selectOption("recovered");
      await visible(".status-badge.recovered");
      await page.locator("#incident-device").selectOption(String(failed.id));
      await visible(".status-badge.recovered");
      await nav("notifications");
      await visible("text=Chưa có thông báo");
      await nav("reports");
      const downloadPromise = page.waitForEvent("download");
      await click("[data-action=export]");
      const download = await downloadPromise;
      await download.saveAs(path.join(artifacts, "report.csv"));
      assert.match(
        fs.readFileSync(path.join(artifacts, "report.csv"), "utf8"),
        /UI Web Updated/,
      );
      await nav("settings");
      await visible("text=Nhật ký quản trị");
      await page.locator("#theme-select").selectOption("dark");
      assert.equal(
        await page.locator("html").getAttribute("data-theme"),
        "dark",
      );
      await nav("overview");
      await page.screenshot({
        path: path.join(artifacts, "04-dashboard-dark.png"),
        fullPage: true,
      });
      const accessibility = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
        .analyze();
      fs.writeFileSync(
        path.join(artifacts, "axe.json"),
        JSON.stringify(accessibility.violations, null, 2),
      );
      assert.deepEqual(
        accessibility.violations.map((x) => [
          x.id,
          x.nodes.map((n) => n.target),
        ]),
        [],
      );
      for (const width of [320, 768, 1024, 1440]) {
        await page.setViewportSize({ width, height: 1000 });
        assert.ok(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
          "page overflow at " + width,
        );
        await page.screenshot({
          path: path.join(artifacts, `05-responsive-${width}.png`),
          fullPage: true,
          animations: "disabled",
        });
      }
      await page.setViewportSize({ width: 320, height: 800 });
      await click("#menu-toggle");
      await visible('#sidebar a[href="#devices"]');
      await nav("devices");
      assert.equal(
        await page.locator("#menu-toggle").getAttribute("aria-expanded"),
        "false",
      );
      await page.setViewportSize({ width: 1440, height: 1000 });
      // Verify all eight content pages in both themes, including native dialog labels.
      const findings = [];
      for (const theme of ["light", "dark"]) {
        await nav("settings");
        await page.locator("#theme-select").selectOption(theme);
        for (const name of [
          "overview",
          "devices",
          "monitoring",
          "incidents",
          "ai",
          "notifications",
          "reports",
          "settings",
        ]) {
          await nav(name);
          const result = await new AxeBuilder({ page })
            .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
            .analyze();
          findings.push(
            ...result.violations.map((v) => ({
              page: name,
              theme,
              id: v.id,
              targets: v.nodes.map((n) => n.target),
            })),
          );
        }
      }
      fs.writeFileSync(
        path.join(artifacts, "axe-all-pages.json"),
        JSON.stringify(findings, null, 2),
      );
      assert.deepEqual(findings, []);
      await connect("viewer");
      await nav("devices");
      assert.equal(
        await page
          .locator(
            "[data-action=edit],[data-action=delete],[data-action=check]",
          )
          .count(),
        0,
      );
      assert.ok(await page.locator("#add-device").isHidden());
      await click("[data-action=evidence]");
      await visible("text=Viewer · Chỉ đọc bằng chứng");
      assert.equal(await page.locator("[data-action=diagnose]").count(), 0);
      await connect("operator");
      await nav("devices");
      assert.equal(await page.locator("[data-action=edit]").count(), 0);
      await visible("[data-action=check]");
      await nav("incidents");
      await click("[data-action=incident]");
      await visible("[data-action=diagnose]");
      await connect("admin");
      await nav("settings");
      await page.clock.install();
      await page.locator("#refresh-interval").selectOption("30");
      // Advance timers to prove automatic polling, without a wall-clock sleep.
      const polled = page.waitForRequest("**/api/v2/devices");
      await page.clock.fastForward(31000);
      await polled;
      await page.route("**/api/v2/devices", (route) => route.abort("failed"));
      await click("#refresh");
      await visible("#global-message");
      assert.match(
        await page.locator("#global-message").innerText(),
        /dữ liệu cũ/,
      );
      await page.unroute("**/api/v2/devices");
      await click("#refresh");
      await page.locator("#global-message").waitFor({ state: "hidden" });
      await page.route("**/api/v2/devices", (route) =>
        route.fulfill({ contentType: "application/json", body: "{}" }),
      );
      await click("#refresh");
      await visible("#global-message");
      assert.match(
        await page.locator("#global-message").innerText(),
        /danh sách không hợp lệ/,
      );
      await page.unroute("**/api/v2/devices");
      await click("#refresh");
      await page.locator("#global-message").waitFor({ state: "hidden" });
      // Bounded history/evidence requests fail locally, preserve shell, and recover on retry.
      await page.route("**/api/v2/devices/*/checks?limit=500", (route) =>
        route.fulfill({
          status: 503,
          contentType: "application/json",
          body: "{}",
        }),
      );
      await nav("monitoring");
      await page.locator("#history-device").selectOption(String(failed.id));
      await visible("[data-action=retry-history]");
      await page.unroute("**/api/v2/devices/*/checks?limit=500");
      await click("[data-action=retry-history]");
      await visible("#view tbody tr");
      await page.route("**/api/v2/devices/*/evidence", (route) =>
        route.fulfill({
          status: 403,
          contentType: "application/json",
          body: "{}",
        }),
      );
      await nav("ai");
      await page.locator("#ai-device").selectOption(String(failed.id));
      await visible("[data-action=retry-evidence]");
      await page.unroute("**/api/v2/devices/*/evidence");
      await click("[data-action=retry-evidence]");
      await visible("text=Kết quả đã đo");
      await nav("devices");
      await click("[data-action=delete]");
      await page.locator("#dialog button[type=submit]").focus();
      await page.keyboard.press("Tab");
      assert.ok(
        await page.evaluate(
          () => document.activeElement.closest("dialog") !== null,
        ),
      );
      await click("#dialog button[type=submit]");
      await page.locator("#dialog").waitFor({ state: "hidden" });
      await page.locator('a[href="#lab"]').click();
      await visible("text=Khu vực thực hành độc lập");
      await click('a[href="/lab/chapter7"]');
      await visible("text=Khu vực Lab");
      await visible("#question");
      assert.deepEqual(errors, []);
      fs.writeFileSync(
        path.join(artifacts, "result.json"),
        JSON.stringify(
          {
            passed: true,
            consoleErrors: errors,
            viewports: [320, 768, 1024, 1440],
            database: process.env.PORTAL_TEST_DB_KIND || "isolated",
          },
          null,
          2,
        ),
      );
    } catch (error) {
      await page.screenshot({
        path: path.join(artifacts, "failure.png"),
        fullPage: true,
      });
      throw error;
    } finally {
      await browser.close();
    }
  },
);

test(
  "frontend origin unifies V2 proxy and original V1 Lab streaming",
  { timeout: 45000 },
  async () => {
    const browser = await chromium.launch({
      headless: true,
      channel: "chrome",
    });
    const page = await browser.newPage();
    const frontend =
      process.env.PORTAL_FRONTEND_URL || "http://127.0.0.1:18121";
    try {
      await page.goto(frontend);
      await page.locator("#connect-button").click();
      await page
        .locator("#connection-form input")
        .fill("portal-browser-test-viewer");
      await page.locator("#connection-form button[type=submit]").click();
      await page.locator("#connection.live").waitFor();
      await page.locator('#navigation a[href="#devices"]').click();
      await page.locator("td .device-name").first().waitFor();
      assert.equal(await page.locator("#add-device").isVisible(), false);
      await page.goto(frontend + "/lab/chapter7");
      await page
        .locator("#question")
        .fill("Kiểm tra cổng HTTPS trên máy chủ LMS");
      await page.locator("#send").click();
      await page.waitForFunction(
        () => document.getElementById("answer")?.textContent.length > 20,
      );
      assert.match(await page.locator("body").innerText(), /Khu vực Lab/);
      await page.screenshot({
        path: path.join(artifacts, "06-lab.png"),
        fullPage: true,
      });
    } finally {
      await browser.close();
    }
  },
);
