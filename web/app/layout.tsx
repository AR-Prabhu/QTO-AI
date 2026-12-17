import "./globals.css";
import type { ReactNode } from "react";

export const metadata = { title: "QTO-AI | Civil Quantity Intelligence", description: "AI measures, engine calculates, QS verifies" };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (<html lang="en"><body>{children}</body></html>);
}
