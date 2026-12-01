import type { Metadata } from "next";
import { Suspense } from "react";
import { PayslipsView } from "@/components/features/payroll";

// Rendered client-side after the session check in the (app) shell, so it cannot be prerendered.
export const instant = false;

export const metadata: Metadata = { title: "Payslips" };

export default function Page() {
  return (
    <Suspense>
      <PayslipsView />
    </Suspense>
  );
}
