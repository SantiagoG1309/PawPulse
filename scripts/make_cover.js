/*
 * Render the 1200x630 PawPulse cover image (Media Gallery thumbnail) with local Chrome.
 * Usage: node scripts/make_cover.js
 */
const path = require("path");
// Uses a global/dev Playwright install (node package); override PLAYWRIGHT_PKG to point at one.
let chromium;
const pkg = process.env.PLAYWRIGHT_PKG || "C:/Users/kevxn/AppData/Local/ms-playwright-go/1.57.0/package";
try {
  ({ chromium } = require(pkg));
} catch (e) {
  ({ chromium } = require("playwright"));
}
const ROOT = path.resolve(__dirname, "..");
const CHROME = process.env.CHROME_PATH || "C:/Program Files/Google/Chrome/Application/chrome.exe";

const html = `<!doctype html><html><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; }
  body { width: 1200px; height: 630px; overflow: hidden; font-family: "Segoe UI", Arial, sans-serif;
    background: radial-gradient(1100px 620px at 88% -12%, #1f7a64 0%, #10483c 46%, #0b2f28 100%); color: #f6f1e4; position: relative; }
  .grain { position: absolute; inset: 0; opacity: .07;
    background-image: radial-gradient(#fff 1px, transparent 1px); background-size: 26px 26px; }
  .glow { position: absolute; width: 640px; height: 640px; right: -180px; bottom: -320px; border-radius: 50%;
    background: radial-gradient(circle, rgba(245,166,35,.34), transparent 62%); }
  .wrap { position: relative; padding: 56px 64px; height: 100%; display: flex; flex-direction: column; }
  .brand { display: flex; align-items: center; gap: 14px; }
  .logo { width: 46px; height: 46px; border-radius: 13px; background: #f6f1e4; display: grid; place-items: center; }
  .brand b { font-family: Georgia, "Times New Roman", serif; font-size: 30px; letter-spacing: -.3px; font-weight: 600; }
  .brand span { font-size: 11px; letter-spacing: 2.4px; text-transform: uppercase; color: #a9d6c8; display: block; margin-top: 2px; }
  .kicker { margin-top: 42px; color: #f5a623; font-size: 14px; letter-spacing: 2.6px; text-transform: uppercase; font-weight: 700; }
  h1 { font-family: Georgia, "Times New Roman", serif; font-weight: 500; font-size: 64px; line-height: 1.04; letter-spacing: -1.6px;
    margin-top: 14px; max-width: 760px; }
  h1 em { color: #ffcf7a; font-style: italic; }
  .sub { margin-top: 20px; font-size: 21px; line-height: 1.45; color: #d6e8e1; max-width: 640px; }
  .chips { display: flex; gap: 14px; margin-top: auto; }
  .chip { background: rgba(255,255,255,.09); border: 1px solid rgba(255,255,255,.18); border-radius: 16px; padding: 14px 20px; min-width: 0; }
  .chip b { display: block; font-family: Georgia, serif; font-size: 28px; font-weight: 500; color: #fff; letter-spacing: -.4px; }
  .chip span { font-size: 12.5px; color: #b9d8ce; letter-spacing: .3px; }
  .panel { position: absolute; right: 56px; top: 122px; width: 332px; background: rgba(7, 32, 27, .72);
    border: 1px solid rgba(255,255,255,.14); border-radius: 22px; padding: 24px 24px 20px; backdrop-filter: blur(4px); }
  .panel h4 { font-size: 11.5px; letter-spacing: 1.9px; color: #9fd2c2; text-transform: uppercase; font-weight: 700; }
  .panel .goal { font-family: Georgia, serif; font-size: 40px; margin-top: 8px; color: #fff; letter-spacing: -.6px; }
  .panel .goal small { font-size: 14px; color: #a9d6c8; font-family: "Segoe UI", sans-serif; letter-spacing: 0; white-space: nowrap; }
  .bars { margin-top: 18px; display: grid; gap: 12px; }
  .bar-row { display: flex; justify-content: space-between; font-size: 13px; color: #d6e8e1; margin-bottom: 6px; }
  .bar-row b { color: #fff; font-weight: 600; }
  .track { height: 8px; border-radius: 99px; background: rgba(255,255,255,.12); overflow: hidden; }
  .fill { height: 100%; border-radius: 99px; background: linear-gradient(90deg, #34b393, #7fe0c4); }
  .fill.amber { background: linear-gradient(90deg, #f5a623, #ffcf7a); }
  .foot { position: absolute; right: 56px; bottom: 40px; width: 332px; font-size: 12.5px; color: #a9d6c8; line-height: 1.5; }
  .foot b { color: #f6f1e4; font-weight: 600; }
</style></head><body>
  <div class="grain"></div><div class="glow"></div>
  <div class="wrap">
    <div class="brand">
      <div class="logo">
        <svg width="28" height="28" viewBox="0 0 64 64" fill="none">
          <ellipse cx="20" cy="22" rx="7" ry="9" fill="#0f463a"/><ellipse cx="32" cy="15" rx="7" ry="9.5" fill="#0f463a"/>
          <ellipse cx="44" cy="22" rx="7" ry="9" fill="#0f463a"/><ellipse cx="52" cy="35" rx="6" ry="7.5" fill="#0f463a"/>
          <path d="M15 44c0-10 8-17 17-17s17 7 17 17c0 7-5 10-11 10-3 0-4-2-6-2s-3 2-6 2c-6 0-11-3-11-10Z" fill="#0f463a"/>
        </svg>
      </div>
      <div><b>PawPulse</b><span>AI-guided micro-fundraising</span></div>
    </div>
    <div class="kicker">PetFinder.my · AI Fur Good</div>
    <h1>Every ringgit reaches a rescue <em>before</em> the deadline.</h1>
    <p class="sub">Four calibrated ML models price each rescue goal, match it to the donors most likely to complete it, and block fraud before donors ever see it.</p>
    <div class="chips">
      <div class="chip"><b>RM 6,071</b><span>raised / 1,000 active users / month</span></div>
      <div class="chip"><b>RM 0.072</b><span>infra cost per active user</span></div>
      <div class="chip"><b>88.7%</b><span>net contribution margin</span></div>
    </div>
  </div>
  <div class="panel">
    <h4>Rescuer Studio · AI goal</h4>
    <div class="goal">RM 300 <small>vs RM 450 asked</small></div>
    <div class="bars">
      <div>
        <div class="bar-row"><span>P(funded) at AI goal</span><b>70.3%</b></div>
        <div class="track"><div class="fill" style="width:70.3%"></div></div>
      </div>
      <div>
        <div class="bar-row"><span>P(funded) at requested goal</span><b>42.1%</b></div>
        <div class="track"><div class="fill amber" style="width:42.1%"></div></div>
      </div>
      <div>
        <div class="bar-row"><span>Fraud Shield risk score</span><b>6 / 100 ✓</b></div>
        <div class="track"><div class="fill" style="width:6%"></div></div>
      </div>
    </div>
  </div>
  <div class="foot"><b>Main Track + Budget Deployment · Community Engagement · Premium Feature</b><br/>Synthetic data · simulated payments · MIT licence · reproducible notebook</div>
</body></html>`;

(async () => {
  const browser = await chromium.launch({ executablePath: CHROME, headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1200, height: 630 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  await page.setContent(html, { waitUntil: "load" });
  await page.waitForTimeout(400);
  await page.screenshot({ path: path.join(ROOT, "media", "cover.png") });
  await ctx.close();
  await browser.close();
  console.log("saved media/cover.png");
})().catch((e) => { console.error(e); process.exit(1); });
