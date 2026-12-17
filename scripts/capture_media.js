/*
 * Capture Media Gallery screenshots from a fresh running PawPulse app.
 *
 * Usage:  node scripts/capture_media.js
 * Requires: local Chrome + the bundled Playwright package (default path below, override PLAYWRIGHT_PKG).
 */
const path = require("path");
const fs = require("fs");
// Uses a global/dev Playwright install (node package); override PLAYWRIGHT_PKG to point at one.
let chromium;
const pkg = process.env.PLAYWRIGHT_PKG || "C:/Users/kevxn/AppData/Local/ms-playwright-go/1.57.0/package";
try {
  ({ chromium } = require(pkg));
} catch (e) {
  ({ chromium } = require("playwright"));
}

const ROOT = path.resolve(__dirname, "..");
const MEDIA = path.join(ROOT, "media");
fs.mkdirSync(MEDIA, { recursive: true });
const BASE = "http://localhost:8000";
const CHROME = process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const shot = (page, name) => page.screenshot({ path: path.join(MEDIA, name) });
const pause = (ms) => new Promise((r) => setTimeout(r, ms));

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME, headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  page.on("pageerror", (e) => errors.push(String(e)));

  // ---------------- Discover ----------------
  await page.goto(BASE, { waitUntil: "networkidle" });
  await page.waitForSelector("#mission-grid .mission-card");
  await page.waitForFunction(() => document.querySelectorAll("#digest-grid .digest-card").length === 3);
  await pause(600);
  await shot(page, "01-discover.png");
  await page.evaluate(() => document.querySelector("#feed-title").scrollIntoView({ block: "start" }));
  await pause(500);
  await shot(page, "01b-discover-feed.png");
  await page.locator("#mission-grid .mission-card").first().click();
  await pause(800);
  await shot(page, "01c-mission-modal.png");
  await page.keyboard.press("Escape");
  await pause(300);

  // ---------------- Studio: legit ----------------
  await page.click('button[data-tab="studio"]');
  await pause(400);
  await page.click('button[data-preset="legit"]');
  await pause(300);
  await page.click("#btn-analyze");
  await page.waitForFunction(() => document.querySelector("#studio-curve").innerHTML.length > 200, null, { timeout: 20000 });
  await pause(600);
  await page.evaluate(() => document.querySelector("#studio-summary").scrollIntoView({ block: "center" }));
  await pause(400);
  await shot(page, "02-studio-analysis.png");
  await page.click("#btn-publish");
  await page.waitForSelector("#studio-publish-result");
  await pause(600);
  await page.evaluate(() => document.querySelector("#studio-publish-result").scrollIntoView({ block: "center" }));
  await pause(300);
  await shot(page, "02b-studio-published.png");

  // ---------------- Studio: red-flag ----------------
  await page.evaluate(() => window.scrollTo(0, 0));
  await pause(300);
  await page.click('button[data-preset="redflag"]');
  await pause(300);
  await page.click("#btn-analyze");
  await page.waitForFunction(() => document.querySelector("#studio-fraud").innerText.includes("BLOCK"), null, { timeout: 20000 });
  await pause(500);
  await page.evaluate(() => document.querySelector("#studio-fraud").scrollIntoView({ block: "center" }));
  await pause(300);
  await shot(page, "03-studio-redflag.png");
  await page.click("#btn-publish");
  await page.waitForSelector("#studio-publish-result");
  await pause(600);
  await page.evaluate(() => document.querySelector("#studio-publish-result").scrollIntoView({ block: "center" }));
  await pause(300);
  await shot(page, "03b-studio-blocked.png");

  // ---------------- Community ----------------
  await page.click('button[data-tab="community"]');
  await page.waitForSelector("#challenge-grid .card, #challenge-grid .challenge-card");
  await pause(900);
  // submit a verified story so leaderboard/recent actions are populated
  try {
    const form = page.locator('form.challenge-form[data-challenge="CH-STORY"]');
    await form.locator('input[name="actor_name"]').fill("Aisyah Rahman");
    const story =
      "Milo arrived at our porch during a thunderstorm, shivering under a plastic chair and too frightened to eat. " +
      "Over three weeks of patience, hand-feeding and gentle play he learned to trust again. Today he greets every " +
      "visitor at the gate and naps beside our resident senior cat, and his vaccination course is nearly complete.";
    await form.locator('textarea[name="content"]').fill(story);
    await pause(1400); // honour nonce minimum dwell time before submit
    await form.locator('button[type="submit"]').click();
    await pause(1800);
  } catch (e) { errors.push("community story step: " + String(e).slice(0, 200)); }
  await page.evaluate(() => window.scrollTo(0, 0));
  await pause(400);
  await shot(page, "04-community.png");

  // ---------------- FurKeep ----------------
  await page.click('button[data-tab="furkeep"]');
  await page.waitForSelector("#premium-form");
  await pause(500);
  await page.fill("#fu-name", "Nadia Rahman");
  await page.fill("#fu-email", "nadia@example.my");
  await page.fill("#fu-pet", "Coco");
  await pause(400);
  await page.click("#btn-subscribe");
  await page.waitForFunction(() => {
    const el = document.querySelector("#premium-result");
    return el && el.innerText.length > 30;
  }, null, { timeout: 15000 });
  await pause(900);
  await page.evaluate(() => document.querySelector("#premium-result").scrollIntoView({ block: "center" }));
  await pause(400);
  await shot(page, "05-furkeep.png");

  // ---------------- Ops ----------------
  await page.click('button[data-tab="ops"]');
  await page.waitForFunction(() => {
    const el = document.querySelector("#econ-results");
    return el && el.innerText.includes("6,071");
  }, null, { timeout: 60000 });
  await pause(1500);
  await page.evaluate(() => window.scrollTo(0, 0));
  await pause(300);
  await shot(page, "06-ops-top.png");
  await page.evaluate(() => document.querySelector("#econ-results").scrollIntoView({ block: "start" }));
  await pause(700);
  await shot(page, "06b-ops-economics.png");
  await page.evaluate(() => document.querySelector("#ops-applications").scrollIntoView({ block: "center" }));
  await pause(700);
  await shot(page, "06c-ops-fraud-queue.png");

  console.log("console errors:", JSON.stringify(errors.slice(0, 8)));
  await ctx.close();
  await browser.close();
  console.log("saved:", fs.readdirSync(MEDIA).filter((f) => f.endsWith(".png")).sort().join(", "));
})().catch((e) => { console.error(e); process.exit(1); });
