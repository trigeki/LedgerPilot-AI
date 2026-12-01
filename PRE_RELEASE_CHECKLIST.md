# Pre-release checklist

**Provenance.** No `PRE_RELEASE_CHECKLIST.md` existed in the repository or the build environment when the audit was
requested. This file was written for that audit, from the project owner's standing 20-point
legal/compliance/accessibility checklist, its "additional safeguards", and the review areas named in the audit
request. The checklist itself should be reviewed by the project owner. Results are recorded in
[`PRE_RELEASE_AUDIT.md`](PRE_RELEASE_AUDIT.md).

**Statuses.** PASS (objective evidence attached) · FAIL (defect open) · NOT TESTED (could not be verified in the
audit environment) · NOT APPLICABLE (reason required). A requirement may not be marked PASS on the basis of code
inspection or generated code alone where a test, scan or measurement is possible.

**Severity** (for failures): Critical · High · Medium · Low.

## Release gate

The initial public release is **blocked** while any of these are true:

1. An open **Critical** defect, or a **High** security vulnerability.
2. A **FAIL** in core functionality (section F).
3. A **FAIL** in an applicable compliance requirement.
4. CI has not passed on the release commit.
5. **Final written approval from the project owner** has not been recorded in `PRE_RELEASE_AUDIT.md`.

Items requiring qualified human (legal, accessibility or security) review are flagged ⚖️ and cannot be closed by
automated testing.

## A. Legal, compliance and accessibility (owner's 20-point checklist)

| ID | Requirement | Pass criterion |
|---|---|---|
| A1 | Privacy policy | Data collection, use, storage and sharing are disclosed to users of the software ⚖️ |
| A2 | Terms & conditions | Usage rights and liability terms exist for the distributed artefact ⚖️ |
| A3 | Cookie policy | Every cookie set is disclosed, or verified that none are set |
| A4 | Cookie consent | Consent obtained for non-essential cookies, or verified that none exist |
| A5 | Refund policy | Present if anything is sold |
| A6 | Form consent | Forms collecting information state the purpose and get appropriate consent |
| A7 | Data minimisation | Only necessary data is stored; verified against the schema |
| A8 | Analytics tracking | Tracking is disclosed with controls, or verified absent |
| A9 | Third-party embeds | Every external service is identified and disclosed |
| A10 | Accessibility | Automated WCAG 2.2 AA scan with 0 violations, and a manual audit with assistive technology ⚖️ |
| A11 | Alt text | Non-text content has text alternatives |
| A12 | Colour contrast | Text and UI contrast meets AA, verified by tool |
| A13 | Keyboard-friendly forms | All controls are operable by keyboard, verified by test |
| A14 | Clear button labels | All controls have an accessible name that describes the action |
| A15 | No fake reviews | No fabricated testimonials or ratings |
| A16 | No unsupported claims | Every performance or capability claim is backed by a reproducible artefact |
| A17 | Business details | Required business/contact information is present where applicable |
| A18 | Image copyright | Every image, icon and font is licensed for redistribution |
| A19 | Applicable local laws | Jurisdictional obligations identified ⚖️ |
| A20 | Other legal risks | Industry-specific exposure identified and mitigated ⚖️ |

## B. Additional safeguards

| ID | Requirement | Pass criterion |
|---|---|---|
| B1 | Cybersecurity | Authentication available; secrets handled safely; dependency scan clean; adversarial probes pass |
| B2 | Payment security | Payment processing secured, if any |
| B3 | Subscription compliance | Renewal disclosures and cancellation, if any |
| B4 | AI compliance | AI use is disclosed; outputs are reviewable; generated-content rights considered |
| B5 | Intellectual property | Licence present; dependency licences compatible; trademarks used appropriately ⚖️ |
| B6 | User data rights | Export and deletion work end to end, verified by test |
| B7 | Children's privacy | Age restrictions / COPPA where applicable |
| B8 | Regulatory compliance | Financial/tax-specific obligations identified ⚖️ |

## C. Engineering review areas

| ID | Area | Pass criterion |
|---|---|---|
| F1 | Functionality: core flows | All 12 core requirements are exercised by automated tests that pass |
| F2 | Functionality: end to end | Browser E2E against the real stack passes |
| F3 | Functionality: error handling | Malformed input and service failures produce clear errors, never 500s or silent data loss |
| S1 | Security: dependencies | 0 known vulnerabilities (pip-audit, npm audit) |
| S2 | Security: secrets | No secrets in the tree or git history; secrets never returned or logged |
| S3 | Security: input handling | Upload limits, type sniffing, parser bombs, ReDoS, formula injection probed |
| S4 | Security: access control | Network deployments can be protected; verified by test |
| S5 | Security: integrity | Audit chain detects tampering and stays valid under concurrent load |
| S6 | Security: transport/headers | CSP and security headers present; TLS documented |
| P1 | Privacy | Data flows to third parties disclosed; no tracking; data rights implemented |
| U1 | UX | Empty, loading and error states present; mobile layout without horizontal scroll; large data paginated |
| PF1 | Performance | Measured import throughput, API latency and page-load metrics recorded with targets |
| AI1 | AI: structured output | Schema validation and allowlists enforced; malformed output handled |
| AI2 | AI: no authoritative maths | Totals computed deterministically; extracted amounts verified |
| AI3 | AI: injection resistance | Detection + defence in depth, including against a compromised model |
| AI4 | AI: evaluation | ≥100 labelled items; targets set in advance; results reported honestly |
| AI5 | AI: real-provider validation | Real providers exercised end to end |
| M1 | Monetisation | Pricing, billing, tax and consumer law, if monetised |
| D1 | Deployment: CI | CI passes on the release commit |
| D2 | Deployment: containers | Docker images build and run |
| D3 | Deployment: configuration | Environment template complete; secure defaults; production docs |
| D4 | Deployment: backup/recovery | Data backup and restore procedure documented |
