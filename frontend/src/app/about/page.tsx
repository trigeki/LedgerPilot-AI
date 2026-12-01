import type { Metadata } from "next";

import { Card, PageHeader } from "@/components/ui";

export const metadata: Metadata = { title: "Privacy & AI notice" };

export default function AboutPage() {
  return (
    <>
      <PageHeader
        title="Privacy & AI notice"
        description="How this LedgerPilot AI installation handles your data and uses artificial intelligence."
      />
      <div className="grid max-w-4xl grid-cols-1 gap-4 text-sm leading-relaxed text-slate-800">
        <Card title="Who is responsible for your data">
          <p>
            LedgerPilot AI is open-source software that you or your organisation run yourselves. The operator of this
            installation (not the LedgerPilot project contributors) decides what data is processed and is responsible for
            complying with applicable privacy, data-protection and record-keeping laws. Operators publishing this software
            for other people must replace this notice with their own privacy policy, terms of use and contact details.
          </p>
        </Card>
        <Card title="What is stored">
          <ul className="list-disc space-y-1 pl-5">
            <li>Uploaded files, their extracted text and the fields extracted from them.</li>
            <li>Bank transactions you import, their categories and review decisions.</li>
            <li>An audit trail of AI suggestions, human corrections and processing events.</li>
            <li>AI usage metadata: token counts, latency and estimated cost (never prompts or API keys).</li>
          </ul>
          <p className="mt-2">
            Data is stored in a local database and upload folder on the server running LedgerPilot. You can export
            everything or permanently delete it from the Settings page. LedgerPilot sets no cookies, includes no
            analytics or tracking scripts, and loads no third-party resources in the browser.
          </p>
        </Card>
        <Card title="How AI is used">
          <ul className="list-disc space-y-1 pl-5">
            <li>
              AI reads documents and transaction descriptions to <strong>suggest</strong> extracted fields and account
              categories, with a confidence score and an explanation.
            </li>
            <li>
              AI never calculates authoritative totals. All totals, reports and reconciliation results are computed by
              deterministic code from stored amounts, and extracted amounts are checked against the source document.
            </li>
            <li>
              Uncertain, inconsistent or suspicious items are sent to a human review queue and are excluded from reports
              until a person approves them.
            </li>
            <li>
              When a cloud provider (OpenAI or Anthropic) is configured, document text, images and transaction descriptions
              are sent to that provider for processing under its terms. The default <em>mock</em> provider and the{" "}
              <em>local</em> provider keep data on your infrastructure.
            </li>
          </ul>
        </Card>
        <Card title="Limitations">
          <p>
            AI suggestions can be wrong. LedgerPilot AI is a bookkeeping aid, not a substitute for a qualified accountant,
            and does not provide tax, legal or financial advice. Published evaluation results describe performance on
            synthetic data only. Review all records before relying on them for filings or decisions.
          </p>
        </Card>
      </div>
    </>
  );
}
