import type { Metadata } from "next";
import { IBM_Plex_Mono, Outfit } from "next/font/google";
import "./globals.css";

const outfit = Outfit({
  variable: "--font-outfit",
  subsets: ["latin"],
});

const plex = IBM_Plex_Mono({
  variable: "--font-plex",
  subsets: ["latin"],
  weight: ["400", "500"],
});

export const metadata: Metadata = {
  title: "CX Insights — Customer Experience Intelligence Platform",
  description:
    "A recruiter case study: Qualtrics surveys joined to retail transactions in a PostgreSQL and dbt warehouse, with comment themes, a temporal churn model, and five dashboards.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className={`${outfit.variable} ${plex.variable} antialiased`}>{children}</body>
    </html>
  );
}
