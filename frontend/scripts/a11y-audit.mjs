// Automated accessibility audit with axe-core (WCAG 2.0/2.1/2.2 A + AA rules) on every page,
// at desktop and mobile widths, with demo data loaded. Also checks for horizontal overflow on mobile.
//
//   BASE_URL=http://localhost:3000 node scripts/a11y-audit.mjs [--json out.json]
//
// Automated checks find roughly a third to a half of WCAG issues; a manual audit is still required.
import { readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const { chromium } = require("playwright");
const axeSource = readFileSync(require.resolve("axe-core/axe.min.js"), "utf8");

const BASE = process.env.BASE_URL ?? "http://localhost:3000";
const PAGES = ["/", "/upload", "/review", "/transactions", "/documents", "/reconciliation", "/reports", "/audit", "/settings", "/about"];
const VIEWPORTS = { desktop: { width: 1440, height: 1000 }, mobile: { width: 390, height: 844 } };
const jsonIdx = process.argv.indexOf("--json");

const browser = await chromium.launch();
await (await browser.newPage()).request.post(`${BASE}/api/demo/load`);
const results = [];
let violations = 0;
for (const [vpName, viewport] of Object.entries(VIEWPORTS)) {
  const page = await browser.newPage({ viewport });
  for (const path of PAGES) {
    await page.goto(`${BASE}${path}`, { waitUntil: "networkidle" });
    await page.addScriptTag({ content: axeSource });
    const r = await page.evaluate(async () =>
      axe.run(document, { runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] } }),
    );
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
    const v = r.violations.map((x) => ({ id: x.id, impact: x.impact, nodes: x.nodes.length, help: x.help, sample: x.nodes[0]?.target?.join(" ") }));
    violations += v.length + (overflow ? 1 : 0);
    results.push({ viewport: vpName, path, violations: v, passes: r.passes.length, horizontalOverflow: overflow });
    console.log(`${vpName.padEnd(7)} ${path.padEnd(16)} passes=${String(r.passes.length).padStart(3)} violations=${v.length}${overflow ? " HORIZONTAL-OVERFLOW" : ""}`);
    for (const x of v) console.log(`          - [${x.impact}] ${x.id} (${x.nodes}): ${x.help} :: ${x.sample}`);
  }
  await page.close();
}
await browser.close();
if (jsonIdx > -1) writeFileSync(process.argv[jsonIdx + 1], JSON.stringify(results, null, 1));
console.log(violations ? `\n${violations} issue(s) found` : "\nNo automated accessibility violations found");
process.exit(violations ? 1 : 0);
