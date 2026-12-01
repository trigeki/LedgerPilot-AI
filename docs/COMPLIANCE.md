# Compliance, accessibility and legal review

Pre-launch review of LedgerPilot AI v0.1 against a 20-point legal, compliance and accessibility checklist.

> **Superseded by the pre-release audit.** The authoritative per-item status and evidence is in
> [`PRE_RELEASE_AUDIT.md`](../PRE_RELEASE_AUDIT.md). This page keeps the explanatory notes and was updated with the
> audit's findings.

**Context.** LedgerPilot is open-source, self-hosted software, not a hosted service. The project collects no data
from anyone. Whoever **deploys** it becomes the data controller and is responsible for the items marked
*Operator*. This review reduces risk; it is **not legal advice** and does not guarantee compliance.
Items marked ⚖️ should be reviewed by a qualified professional before any public or commercial deployment.

Status key: ✅ implemented · 🟡 partial / operator action needed · ⬜ outstanding · N/A not applicable

| # | Requirement | Status | Notes |
|---|---|---|---|
| 1 | Privacy policy | 🟡 ⚖️ | The in-app *Privacy & AI notice* (`/about`) describes what is stored, AI processing and data rights. It is a template, not a privacy policy. Operators serving others must publish their own. |
| 2 | Terms & conditions | 🟡 ⚖️ | The MIT licence covers the software. Operators offering a service must write their own terms. |
| 3 | Cookie policy | N/A | No cookies are set by the app; verified by design (no auth, analytics or third-party scripts). |
| 4 | Cookie consent | N/A | No non-essential cookies or trackers. Revisit if auth or analytics are added. |
| 5 | Refund policy | N/A | Free software with no payments. |
| 6 | Form consent | ✅ | No personal-data forms. The upload page states that users should only upload documents they are authorised to process, and that cloud providers receive document content. |
| 7 | Data minimisation | ✅ | Stores only uploaded documents, derived fields and processing metadata. AI usage logs keep counts and latency, not prompts. Document text is capped at `MAX_DOCUMENT_CHARS`. |
| 8 | Analytics tracking | ✅ | None. AI usage metering is local and visible to the user. |
| 9 | Third-party embeds | ✅ | None in the browser (no CDN fonts or scripts; CSP `default-src 'self'`). Server-side, the optional OpenAI/Anthropic providers receive document text. This is disclosed in the UI and README. |
| 10 | Accessibility | 🟡 | Built towards WCAG 2.2 AA: semantic landmarks, a skip link, labelled controls, focus rings, `aria-live` status, chart data tables, and meaning not carried by colour alone. axe-core reports 0 violations on all 10 pages at desktop and mobile widths (after fixing one serious issue and a mobile overflow during the audit). A full manual audit with assistive technology has **not** been done. |
| 11 | Alt text | ✅ | No content images. The chart has an SVG `<title>` and a screen-reader table. Decorative elements are `aria-hidden`. Screenshots in the README have descriptive alt text. |
| 12 | Colour contrast | ✅ | Text uses slate-600 or darker on white/slate-50 (≥ 4.5:1); badges use 800/900-weight text on 50-weight backgrounds; buttons use indigo/red-700 with white text. axe-core `color-contrast` passes on every page at both viewports. |
| 13 | Keyboard-friendly forms | ✅ | Native inputs, selects and buttons; visible focus; the review form submits with Enter; covered by Testing Library `userEvent` tests and the E2E skip-link check. |
| 14 | Clear button labels | ✅ | Action-specific labels ("Save correction & approve", "Reject (exclude from books)"); repeated links carry screen-reader context ("CSV export of Transactions"). |
| 15 | Fake reviews | ✅ | No testimonials or ratings. |
| 16 | Unsupported claims | ✅ | Evaluation numbers come from real runs and are labelled as synthetic and mock-provider results, including the failing metric. No real-LLM performance is claimed. Screenshots are real captures. |
| 17 | Business details | 🟡 Operator | Not applicable to the open-source project. Operators must add their own legal entity and contact details. |
| 18 | Image copyright | ✅ | No third-party images, fonts or icons. The scaffold's sample SVGs were removed. Screenshots are of this app with synthetic data. |
| 19 | Applicable local laws | ⬜ ⚖️ Operator | Depends on the deployment: GDPR/UK GDPR, CCPA/CPRA, financial record-retention rules (e.g. IRS guidance in the US, HMRC in the UK), and AI rules such as the EU AI Act's transparency obligations. Note that **deleting all data may conflict with statutory record-retention duties**. Export before deleting. |
| 20 | Other legal risks | 🟡 ⚖️ | Bookkeeping output could be relied on for tax filings. The UI and README state that this is not tax, legal or accounting advice, and that suggestions require review. Professional-liability considerations apply to anyone offering this as a service. |

## Additional safeguards

| Area | Status | Notes |
|---|---|---|
| Cybersecurity | 🟡 | See [SECURITY_REPORT.md](../SECURITY_REPORT.md). Optional single shared login (HTTP Basic, HTTPS required); no multi-user auth yet (roadmap v0.2). |
| Payment security | N/A | No payments. |
| Subscription compliance | N/A | No subscriptions. |
| AI compliance | ✅ | AI use is disclosed in the UI (notice page, provider shown on the dashboard, "AI suggestion" labels, explanations, confidence). Humans approve uncertain items. Every AI output is audited. |
| Intellectual property | 🟡 ⚖️ | MIT licence. Licence scan in the audit: Python deps permissive plus MPL-2.0 (`certifi`); the frontend Docker image contains **LGPL-3.0 libvips** binaries via Next.js's optional `sharp`. Redistribution obligations need review. Brand names are used descriptively only. |
| User data rights | ✅ | Full JSON export (`/api/data/export`) and permanent deletion (`/api/data/reset`, with typed confirmation), both in Settings. Per-record deletion is not implemented. |
| Children's privacy | N/A | A business tool not directed at children; no accounts. |
| Regulatory (financial/tax) | 🟡 ⚖️ | Not a regulated financial product. Outputs are informational. Audit trail and exports support, but do not replace, record-keeping obligations. |

## Release recommendation

**Suitable for public GitHub publication as open-source software.** **Not ready** to be offered as a hosted
service to third parties until items 1, 2, 17 and 19, multi-user authentication, and a manual accessibility audit
are completed, and the ⚖️ items have had professional review.
