/* Opt-in browser E2E for the isolated product stack with real Gemini and MCP services. */
const { test } = require("node:test");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { chromium } = require(
  path.join(process.env.PORTAL_BROWSER_NODE_MODULES, "playwright"),
);
const { default: AxeBuilder } = require(
  path.join(process.env.PORTAL_BROWSER_NODE_MODULES, "@axe-core/playwright"),
);
const base = "http://127.0.0.1:18130";

test(
  "one entry point: login, real DB context, Agent/Gemini/MCP stream and session restore",
  { timeout: 180000 },
  async () => {
    const browser = await chromium.launch({
      headless: true,
      channel: "chrome",
    });
    const context = await browser.newContext({
      viewport: { width: 1440, height: 1100 },
    });
    const page = await context.newPage();
    const errors = [],
      ports = new Set();
    let id, csrf;
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("request", (request) => {
      const url = new URL(request.url());
      if (url.protocol === "http:") ports.add(url.port);
    });
    try {
      await page.goto(base);
      const loginAxe = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
        .analyze();
      assert.deepEqual(
        loginAxe.violations.map((v) => v.id),
        [],
      );
      await page.locator("#login-form [name=username]").fill("admin");
      await page
        .locator("#login-form [name=password]")
        .fill("product-e2e-password");
      await page.locator("#login-form button").click();
      await page.locator("#connection.live").waitFor();
      const session = await (
        await context.request.get(base + "/api/v2/session")
      ).json();
      csrf = session.csrf_token;
      await page.locator('#navigation a[href="#ai"]').click();
      await page.locator("#chat-question").fill("hi");
      await page.locator("#chat-form button[type=submit]").click();
      await page.waitForFunction(
        () =>
          document
            .getElementById("ai-status")
            ?.textContent.includes("Phân tích hoàn tất"),
        null,
        { timeout: 60000 },
      );
      const greeting = await page.locator("#ai-answer").innerText();
      assert.ok(greeting.length < 300, "Greeting should remain concise");
      assert.doesNotMatch(
        greeting,
        /Dữ kiện đã đo|Giả thuyết|Dữ liệu thiếu|\*\*/,
      );
      assert.equal(await page.locator("#ai-tools .tool-card").count(), 0);
      const created = await context.request.post(base + "/api/v2/devices", {
        headers: { "X-CSRF-Token": csrf },
        data: {
          name: "product-e2e-browser",
          host: "lab-web",
          service_type: "http",
          port: 8080,
          authorized: true,
          interval_seconds: 300,
        },
      });
      assert.equal(created.status(), 201);
      id = (await created.json()).id;
      assert.equal(
        (
          await context.request.post(base + `/api/v2/devices/${id}/check`, {
            headers: { "X-CSRF-Token": csrf },
          })
        ).status(),
        200,
      );
      await page.locator("#refresh").click();
      await page.locator('#navigation a[href="#ai"]').click();
      await page.locator("#ai-device").selectOption(String(id));
      await page
        .locator("#chat-question")
        .fill(
          "Dùng check_port kiểm tra TCP trên thiết bị đã chọn với cổng đã khai báo, sau đó phân tích bằng chứng.",
        );
      await page.locator("#chat-form button[type=submit]").click();
      await page.waitForFunction(
        () =>
          document
            .getElementById("ai-status")
            ?.textContent.includes("Phân tích hoàn tất"),
        null,
        { timeout: 120000 },
      );
      assert.ok((await page.locator("#ai-tools .tool-card").count()) >= 3);
      assert.match(await page.locator("#ai-tools").innerText(), /mcp.v1/);
      assert.match(
        await page.locator("#ai-tools").innerText(),
        /monitoring.mcp/,
      );
      assert.ok((await page.locator("#ai-answer").innerText()).length > 40);
      assert.doesNotMatch(
        await page.locator("#ai-answer").innerText(),
        /(?:^|\n)\s*(?:[*#-]\s|\d+[.)]\s)|\*\*/m,
        "Technical answers should read as natural prose, not a Markdown report",
      );
      await page.locator("#ai-usage").waitFor();
      await page.locator("#chat-form button[type=submit]:enabled").waitFor();
      const sendButton = page.locator("#chat-form button[type=submit]");
      await sendButton.hover();
      assert.match(await sendButton.innerText(), /Gửi cho Trợ lý AI/);
      assert.ok(
        await sendButton.evaluate((button) => {
          const style = getComputedStyle(button);
          return style.color !== style.backgroundColor;
        }),
      );
      await page.screenshot({
        path: "logs/product-ai-real.png",
        fullPage: true,
      });
      const axe = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21aa"])
        .analyze();
      assert.deepEqual(
        axe.violations.map((v) => v.id),
        [],
      );
      await page.reload();
      await page.locator("#connection.live").waitFor();
      assert.ok(await page.locator("#login-screen").isHidden());
      assert.equal(await page.locator('a[href="#lab"]').count(), 0);
      assert.deepEqual([...ports], ["18130"]);
      assert.deepEqual(errors, []);
      fs.writeFileSync(
        "logs/product-browser.json",
        JSON.stringify(
          {
            passed: true,
            ports: [...ports],
            consoleErrors: errors,
            axeViolations: axe.violations.length,
          },
          null,
          2,
        ),
      );
    } finally {
      if (id)
        await context.request.delete(base + `/api/v2/devices/${id}`, {
          headers: { "X-CSRF-Token": csrf },
        });
      await browser.close();
    }
  },
);
