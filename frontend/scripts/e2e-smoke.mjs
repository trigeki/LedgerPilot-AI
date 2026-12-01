// End-to-end smoke test + screenshot capture against a running stack.
//
//   BASE_URL=http://localhost:3000 node scripts/e2e-smoke.mjs [--screenshots ../docs/screenshots]
//
// Requires the `playwright` package and a Chromium build (`npx playwright install chromium`).
// The test loads demo data, walks every page, resolves a review item and checks exports.
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");

const BASE = process.env.BASE_URL ?? "http://localhost:3000";
const shotsIdx = process.argv.indexOf("--screenshots");
const SHOTS = shotsIdx > -1 ? process.argv[shotsIdx + 1] : null;
if (SHOTS) mkdirSync(SHOTS, { recursive: true });

let failures = 0;
function check(cond, msg) {
  if (cond) console.log(`  ✓ ${msg}`);
  else {
    failures++;
    console.error(`  ✗ ${msg}`);
  }
}

const browser = await chromium.launch();
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: SHOTS ? 2 : 1 });
const page = await context.newPage();
const consoleErrors = [];
page.on("console", (m) => m.type() === "error" && consoleErrors.push(m.text()));

async function nav(name) {
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name, exact: true }).click();
}

async function shot(name) {
  if (SHOTS) await page.screenshot({ path: join(SHOTS, `${name}.png`), fullPage: false });
}

try {
  console.log("Dashboard + demo load");
  await page.goto(`${BASE}/`);
  await page.getByRole("button", { name: "Load demo data" }).first().click();
  await page.getByText(/Demo loaded/).waitFor({ timeout: 30000 });
  await page.getByText("Net income").first().waitFor();
  check(await page.getByText("Open review items").isVisible(), "KPI cards rendered");
  check(await page.getByRole("img", { name: /Monthly revenue/ }).isVisible(), "monthly chart rendered");
  await shot("01-dashboard");

  console.log("Review queue");
  await nav("Review queue");
  await page.getByRole("heading", { name: "Review queue" }).waitFor();
  const cards = page.getByRole("article");
  await cards.first().waitFor();
  const before = await cards.count();
  check(before > 0, `review queue has items (${before})`);
  check(await page.getByText("Possible prompt-injection content detected").first().isVisible(), "injection flag shown");
  await shot("02-review-queue");
  const card = cards.filter({ hasText: "CHECK 1043" });
  await card.getByLabel("Account").selectOption({ label: "6800 Professional Fees (expense)" });
  await card.getByRole("button", { name: "Save correction & approve" }).click();
  await page.getByText(/resolved this session/).waitFor();
  check((await cards.count()) === before - 1, "correction removes item from queue");

  console.log("Transactions");
  await nav("Transactions");
  // Role locators skip hidden DOM: Cache Components keeps visited pages mounted (React <Activity>).
  const table = page.getByRole("table", { name: "Transactions" });
  await table.getByRole("row").nth(1).waitFor();
  check((await table.getByRole("row").count()) > 50, "transactions table populated");
  await shot("03-transactions");

  console.log("Documents");
  await nav("Documents");
  await page.getByText("totals inconsistent").first().waitFor();
  check(true, "validation issue badge visible");
  await shot("04-documents");

  console.log("Reconciliation");
  await nav("Reconciliation");
  await page.getByRole("button", { name: "Run reconciliation" }).click();
  await page.getByRole("tab", { name: /Unresolved/ }).waitFor();
  check(await page.getByText(/amount differs by/).first().isVisible(), "unresolved amount difference explained");
  await shot("05-reconciliation");

  console.log("Reports");
  await nav("Reports & export");
  await page.getByText("Net income").last().waitFor();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("link", { name: /Excel export of Profit & loss/ }).click(),
  ]);
  check(download.suggestedFilename() === "ledgerpilot-pnl.xlsx", "P&L Excel export downloads");
  await shot("06-reports");

  console.log("Audit trail");
  await nav("Audit trail");
  await page.getByText(/Chain verified/).waitFor();
  check(true, "audit chain verifies");
  await shot("07-audit");

  console.log("Settings + upload + notice");
  await nav("Settings");
  await page.getByRole("heading", { name: "Chart of accounts" }).waitFor();
  await shot("08-settings");
  await nav("Upload");
  await page.getByLabel("Choose files").setInputFiles({
    name: "bad.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("Acme Ltd\nINVOICE\nInvoice Number: Z-9\nDate: 2026-03-04\nSubtotal: 100.00\nTax: 8.00\nTotal: 118.00\n"),
  });
  await page.getByText(/subtotal 100.00 \+ tax 8.00 = 108.00, but total is 118.00/).waitFor();
  check(true, "uploaded inconsistent invoice is flagged");
  await shot("09-upload");
  await nav("Privacy & AI notice");
  await page.getByRole("heading", { name: "How AI is used" }).waitFor();

  console.log("Keyboard access");
  await page.goto(`${BASE}/`);
  await page.keyboard.press("Tab");
  check(await page.getByRole("link", { name: "Skip to main content" }).evaluate((el) => el === document.activeElement),
    "skip link is first focusable element");

  check(consoleErrors.length === 0, `no browser console errors${consoleErrors.length ? `: ${consoleErrors.join(" | ")}` : ""}`);
} catch (e) {
  failures++;
  console.error(e);
} finally {
  await browser.close();
}
console.log(failures ? `\n${failures} check(s) failed` : "\nAll e2e checks passed");
process.exit(failures ? 1 : 0);
