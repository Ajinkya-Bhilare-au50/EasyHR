import type { Metadata } from "next";
import { Suspense } from "react";
import { PayrollView } from "@/components/features/payroll";

// Rendered client-side after the session check in the (app) shell, so it cannot be prerendered.
export const instant = false;

export const metadata: Metadata = { title: "Payroll" };

export default function Page() {
  return (
    <Suspense>
      <PayrollView />
    </Suspense>
  );
}
