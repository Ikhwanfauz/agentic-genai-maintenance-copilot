import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Maintenance Copilot V2", template: "%s | Maintenance Copilot V2" },
  description: "Explore an evidence-grounded industrial maintenance investigation and human-approved work-order workflow.",
};

export default function Layout({ children }: { children: ReactNode }) {
  return <html lang="en"><body>{children}</body></html>;
}
