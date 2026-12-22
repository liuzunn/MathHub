import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
const require = createRequire(import.meta.url);
const { chromium } = require("../../../frontend/node_modules/playwright");
const web = (process.env.MATHHUB_WEB_URL || "http://127.0.0.1:8081").replace(/\/$/, "");
const out = path.resolve(process.env.MATHHUB_ACCEPT_DIR || "docs/analysis/acceptance/latest");
const user = process.env.MATHHUB_STUDENT_USER || "student01";
const password = process.env.MATHHUB_STUDENT_PASSWORD;
if (!password) { console.error("MATHHUB_STUDENT_PASSWORD required"); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const checks = [];
function check(name, ok, detail = "") { checks.push({ name, ok: !!ok, detail: String(detail || "") }); console.log((ok ? "PASS " : "FAIL ") + name + (detail ? " | " + detail : "")); }
const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
page.on("console", (m) => { if (m.type() === "error") errors.push("console: " + m.text()); });
await page.goto(web + "/login", { waitUntil: "networkidle" });
await page.fill("#login-username", user); await page.fill("#login-password", password); await page.click(".login-submit");
await page.waitForURL("**/student", { timeout: 30000 });
check("student login", true, page.url());

await page.goto(web + "/tools", { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
const toolText = await page.locator("body").innerText();
check("SPSS visible in tools", toolText.includes("SPSS"), "SPSS in page");
await page.screenshot({ path: path.join(out, "tools.png"), fullPage: true });

await page.goto(web + "/competitions/cmcm", { waitUntil: "networkidle" });
await page.waitForTimeout(1200);
const compText = await page.locator("body").innerText();
check("competitions 2026", compText.includes("2026"), "2026");
check("competitions 2025", compText.includes("2025"), "2025");
check("competitions 2024", compText.includes("2024"), "2024");
await page.screenshot({ path: path.join(out, "competition.png"), fullPage: true });
const compLock = await page.evaluate(() => ({ cls: document.body.className, overflow: getComputedStyle(document.body).overflow }));
check("competition page scroll unlocked", !compLock.cls.includes("mh-preview-open") && compLock.overflow !== "hidden", JSON.stringify(compLock));
await page.mouse.move(700, 700);
await page.mouse.wheel(0, 650);
await page.waitForTimeout(400);
const compScrollY = await page.evaluate(() => window.scrollY);
check("competition page wheel scrolls", compScrollY > 0, "scrollY=" + compScrollY);
await page.screenshot({ path: path.join(out, "competition-scroll.png") });

await page.goto(web + "/", { waitUntil: "networkidle" });
await page.waitForTimeout(800);
const latestCount = await page.locator(".latest-card").count();
const latestGrid = latestCount ? await page.locator(".latest-grid").evaluate((el) => getComputedStyle(el).display) : "none";
check("latest resources cards", latestCount >= 1, String(latestCount));
check("latest resources grid", latestGrid === "grid", latestGrid);
if (latestCount) await page.locator("#latest").screenshot({ path: path.join(out, "home-latest.png") });

await page.goto(web + "/student/assistant", { waitUntil: "networkidle" });
await page.waitForSelector("#assistant-question", { timeout: 30000 });
await page.fill("#assistant-question", "线性规划建模的一般步骤是什么？");
await page.click(".composer button[type=submit]");
await page.waitForSelector(".message.assistant .answer-body", { timeout: 120000 });
await page.waitForTimeout(1500);
const answer = await page.locator(".message.assistant .answer-body").last().innerText();
const citationCount = await page.locator(".message.assistant .citations a").count();
check("AI assistant answer", answer.trim().length >= 20, String(answer.trim().length) + " chars");
check("AI assistant citations", citationCount >= 1, String(citationCount));
await page.screenshot({ path: path.join(out, "assistant.png"), fullPage: true });
await page.locator(".message.assistant .citations a").last().click();
await page.waitForSelector("[role=dialog]", { timeout: 30000 });
const dialogText = await page.locator("[role=dialog]").innerText();
check("citation dialog opens", dialogText.length > 0, "dialog visible");
check("citation dialog locator", dialogText.includes("引用位置"), "locator shown");
check("citation dialog excerpt", dialogText.includes("引用片段"), "excerpt shown");
await page.screenshot({ path: path.join(out, "citation-preview.png"), fullPage: true });
await page.locator(".preview-close").click();

await page.goto(web + "/courses", { waitUntil: "networkidle" });
await page.waitForTimeout(500);
const courseHref = await page.locator("a[href^=\"/courses/\"]").evaluateAll((links) => links.map((link) => link.getAttribute("href")).find((href) => /^\/courses\/\d+$/.test(href || "")) || null);
if (courseHref) {
  await page.goto(web + courseHref, { waitUntil: "networkidle" });
  await page.waitForTimeout(600);
  const courseLock = await page.evaluate(() => ({ cls: document.body.className, overflow: getComputedStyle(document.body).overflow }));
  check("course page scroll unlocked", !courseLock.cls.includes("mh-preview-open") && courseLock.overflow !== "hidden", JSON.stringify(courseLock));
  const coursePreviewButton = page.getByRole("button", { name: "预览课程" });
  check("course preview action", (await coursePreviewButton.count()) >= 1, "预览课程 button");
  if (await coursePreviewButton.count()) {
    await coursePreviewButton.first().click();
    await page.waitForSelector("[role=dialog]", { timeout: 30000 });
    await page.waitForTimeout(800);
    const courseDialog = await page.locator("[role=dialog]").innerText();
    check("course text preview", courseDialog.includes("文本预览") && /决策变量|目标函数|标准形/.test(courseDialog), courseDialog.slice(0, 80).replace(/\n/g, " | "));
    await page.screenshot({ path: path.join(out, "course-preview.png") });
    await page.locator(".preview-close").click();
  }
  const downloadCount = await page.locator("a.download").count();
  check("courseware download link", downloadCount >= 1, String(downloadCount));
  if (downloadCount) {
    try {
      const [download] = await Promise.all([
        page.waitForEvent("download", { timeout: 30000 }),
        page.locator("a.download").first().click(),
      ]);
      const target = path.join(out, "courseware-download.docx");
      await download.saveAs(target);
      const size = fs.statSync(target).size;
      check("courseware download works", size > 1000, download.suggestedFilename() + " " + size + " B");
    } catch (error) {
      check("courseware download works", false, String(error).slice(0, 200));
    }
  }
  await page.screenshot({ path: path.join(out, "course-detail.png") });
}
check("no browser console errors", errors.length === 0, errors.slice(0, 3).join(" | "));
const passed = checks.every((item) => item.ok);
fs.writeFileSync(path.join(out, "feature-ui.json"), JSON.stringify({ timestamp: new Date().toISOString(), checks, errors }, null, 2));
console.log("SUMMARY " + (passed ? "PASS" : "FAIL") + " checks=" + checks.length);
await browser.close();
process.exit(passed ? 0 : 1);
