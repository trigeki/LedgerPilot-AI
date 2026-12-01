import type { Metadata } from "next";

import { AuditView } from "@/components/views/AuditView";

export const metadata: Metadata = { title: "Audit trail" };

export default function Page() {
  return <AuditView />;
}
