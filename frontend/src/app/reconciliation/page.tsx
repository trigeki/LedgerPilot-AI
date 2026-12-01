import type { Metadata } from "next";

import { ReconciliationView } from "@/components/views/ReconciliationView";

export const metadata: Metadata = { title: "Reconciliation" };

export default function Page() {
  return <ReconciliationView />;
}
