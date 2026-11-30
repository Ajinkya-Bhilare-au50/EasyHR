import type { Metadata } from "next";
import { Suspense } from "react";
import { FoodView } from "@/components/features/food";

// Rendered client-side after the session check in the (app) shell, so it cannot be prerendered.
export const instant = false;

export const metadata: Metadata = { title: "Food" };

export default function Page() {
  return (
    <Suspense>
      <FoodView />
    </Suspense>
  );
}
