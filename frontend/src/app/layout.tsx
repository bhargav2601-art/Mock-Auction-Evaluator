import type { Metadata } from "next";
import { Inter, Space_Grotesk } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/layout/AppShell";
import { CurtainIntro } from "@/components/intro/CurtainIntro";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });
const space = Space_Grotesk({ subsets: ["latin"], variable: "--font-space" });

export const metadata: Metadata = {
  title: "IPL Squad Intelligence — Cricket Analytics & Mock Auction Evaluator",
  description:
    "Research-backed, reproducible IPL squad intelligence platform powered by Cricsheet ODC-By ball-by-ball data, Google OR-Tools Playing XI optimization, and Monte Carlo tournament simulation.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <body className={`${inter.variable} ${space.variable} font-sans antialiased`}>
        <CurtainIntro />
        <AppShell>{children}</AppShell>
      </body>
    </html>
  );
}
