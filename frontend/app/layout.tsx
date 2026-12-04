import type { Metadata } from "next";
import { Plus_Jakarta_Sans, Syne } from "next/font/google";
import AppShell from "@/components/AppShell";
import "./globals.css";

const syne = Syne({
  subsets: ["latin"],
  weight: ["600", "700", "800"],
  variable: "--font-syne",
  display: "swap",
});

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-jakarta",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Resolve — AI Return Resolution",
  description: "Reason-vs-evidence return triage workbench",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={`${syne.variable} ${jakarta.variable}`}>
      <body>
        <main>
          <AppShell>{children}</AppShell>
        </main>
      </body>
    </html>
  );
}
