import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
const require = createRequire(import.meta.url);
const { chromium } = require("../../../frontend/node_modules/playwright");

const web = (process.env.MATHHUB_WEB_URL || "http://127.0.0.1:5173").replace(/\/$/, "");
const out = path.resolve(process.env.MATHHUB_ACCEPT_DIR || "docs/analysis/acceptance/latest");
const user = process.env.MATHHUB_ADMIN_USER;
const password = process.env.MATHHUB_ADMIN_PASSWORD;
if (!user || !password) { console.error("MATHHUB_ADMIN_USER/PASSWORD required"); process.exit(2); }
fs.mkdirSync(out, { recursive: true });
const checks = [];
function check(name, ok, detail = "") { checks.push({ name, ok: !!ok, detail: String(detail || "") }); console.log((ok ? "PASS " : "FAIL ") + name + (detail ? " | " + detail : "")); }

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, acceptDownloads: true });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (error) => errors.push("pageerror: " + error.message));
page.on("console", (message) => { if (message.type() === "error") errors.push("console: " + message.text()); });

await page.goto(web + "/login", { waitUntil: "networkidle" });
await page.fill("#login-username", user);
await page.fill("#login-password", password);
await page.click(".login-submit");
await page.waitForURL("**/admin", { timeout: 30000 });
check("admin UI login", true, page.url());

await page.goto(web + "/analysis", { waitUntil: "networkidle" });
await page.waitForSelector(".dataset-item", { timeout: 30000 });
check("analysis route visible", (await page.locator("a[href=\"/analysis\"]").count()) >= 1);
check("dataset list", (await page.locator(".dataset-item").count()) >= 1, String(await page.locator(".dataset-item").count()));

let selectedWithHistory = false;
const datasetButtons = page.locator(".dataset-main");
const count = await datasetButtons.count();
for (let index = 0; index < count; index += 1) {
  await datasetButtons.nth(index).click();
  try {
    await page.waitForSelector(".run-history-item", { timeout: 8000 });
    selectedWithHistory = true;
    break;
  } catch {
    // try the next dataset
  }
}
check("run history visible", selectedWithHistory, "datasets=" + count);
if (!selectedWithHistory) {
  await page.screenshot({ path: path.join(out, "ui.png"), fullPage: true });
  fs.writeFileSync(path.join(out, "ui-result.json"), JSON.stringify({ passed: false, checks, errors }, null, 2));
  await browser.close();
  process.exit(1);
}

await page.locator(".run-history-main").first().click();
await page.waitForSelector(".result-panel", { timeout: 30000 });
await page.waitForSelector(".result-table", { timeout: 30000 });
const tableCount = await page.locator(".result-table").count();
const aiText = await page.locator(".interpretation .answer-body").innerText().catch(() => "");
check("result tables render", tableCount >= 6, String(tableCount));
check("AI interpretation renders", aiText.trim().length >= 50, String(aiText.trim().length) + " chars");
check("AI disclaimer renders", aiText.includes("仅供参考"), "");

await page.screenshot({ path: path.join(out, "ui.png"), fullPage: true });
let downloadName = "";
try {
  const [download] = await Promise.all([
    page.waitForEvent("download", { timeout: 60000 }),
    page.locator(".export-report").click(),
  ]);
  downloadName = download.suggestedFilename();
  await download.saveAs(path.join(out, "ui-report.docx"));
  check("UI export report", fs.statSync(path.join(out, "ui-report.docx")).size > 10000, downloadName);
} catch (error) {
  check("UI export report", false, String(error).slice(0, 200));
}

check("no browser console errors", errors.length === 0, errors.slice(0, 3).join(" | "));
const passed = checks.every((item) => item.ok);
fs.writeFileSync(path.join(out, "ui-result.json"), JSON.stringify({ timestamp: new Date().toISOString(), web, checks, errors }, null, 2));
console.log("SUMMARY " + (passed ? "PASS" : "FAIL") + " checks=" + checks.length);
await browser.close();
process.exit(passed ? 0 : 1);
