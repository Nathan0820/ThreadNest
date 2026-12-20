import { ThemeProvider } from "next-themes";
import type { Metadata } from "next";
import "@fontsource-variable/manrope";
import "./globals.css";
import { AppShell } from "@/components/app-shell";
import { Toaster } from "@/components/ui/sonner";
import { getSession } from "@/lib/server/api";
export const metadata: Metadata = {
  title: {
    default: "Threadnest — A little more human",
    template: "%s · Threadnest",
  },
  description:
    "Little thoughts. Fresh perspectives. A place for real conversations.",
};
export default async function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  const session = await getSession();
  return (
    <html lang="en" suppressHydrationWarning>
      <body>
        <ThemeProvider
          attribute="class"
          defaultTheme="system"
          enableSystem
          disableTransitionOnChange
        >
          <AppShell session={session} promptDay={new Date().getUTCDate()}>
            {children}
          </AppShell>
          <Toaster position="bottom-right" closeButton />
        </ThemeProvider>
      </body>
    </html>
  );
}
