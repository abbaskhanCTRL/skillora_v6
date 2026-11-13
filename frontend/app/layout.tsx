import type { Metadata, Viewport } from "next";
import { Bebas_Neue, Inter, JetBrains_Mono } from "next/font/google";
import { Providers } from "@/components/providers";
import { AmbientEffects } from "@/components/layout/ambient-effects";
import { LenisProvider } from "@/components/layout/lenis-provider";
import { GlassDistortionFilter } from "@/components/ui/glass-effect";
import "./design-system.css";
import "./globals.css";

const bebas = Bebas_Neue({
  weight: "400",
  subsets: ["latin"],
  display: "swap",
  variable: "--font-bebas",
});

const inter = Inter({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-inter",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-mono",
});

export const metadata: Metadata = {
  title: {
    default: "Skillora — Career Intelligence",
    template: "%s · Skillora",
  },
  description:
    "See the jobs that fit, why they fit, your biggest gaps, and what to learn first.",
  icons: { icon: "/favicon.svg" },
};

export const viewport: Viewport = {
  themeColor: "#0A0A0C",
  colorScheme: "dark",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html
      lang="en"
      className={`${bebas.variable} ${inter.variable} ${jetbrainsMono.variable}`}
    >
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="anonymous" />
        <link
          href="https://fonts.googleapis.com/css2?family=Bebas+Neue&display=swap"
          rel="stylesheet"
        />
        <link
          rel="stylesheet"
          href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.2/css/all.min.css"
          integrity="sha512-SnH5WK+bZxgPHs44uWIX+LLJAJ9/2PkPKZ5QiAj6Ta86w+fsb2TkcmfRyVX3pBnMFcV7oQPJkl9QevSCWr3W6A=="
          crossOrigin="anonymous"
          referrerPolicy="no-referrer"
        />
      </head>
      <body className="bg-[#0A0A0C] text-[#E5E1E4] min-h-screen antialiased selection:bg-[#00DFC1]/30 selection:text-white">
        <a className="skip-link" href="#main-content">
          Skip to content
        </a>
        <GlassDistortionFilter />
        <Providers>
          <AmbientEffects />
          <LenisProvider />
          <div className="site-layer">{children}</div>
        </Providers>
      </body>
    </html>
  );
}

