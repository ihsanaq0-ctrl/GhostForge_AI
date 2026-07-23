import type { Metadata, Viewport } from 'next';
import Header from '@/components/Header';
import Footer from '@/components/Footer';
import { ErrorBoundary } from '@/components/ErrorBoundary';
import { ThemeProvider } from '@/components/ThemeProvider';
import '../styles/globals.css';
import { APP_NAME } from '@/lib/constants';

export const metadata: Metadata = {
  title: APP_NAME,
  description:
    'GhostForge AI - Purple-team cybersecurity platform for comprehensive security assessment and penetration testing',
  keywords: [
    'cybersecurity',
    'penetration testing',
    'security assessment',
    'purple team',
    'AI',
  ],
  authors: [{ name: 'GhostForge Team' }],
  openGraph: {
    type: 'website',
    locale: 'en_US',
    url: 'https://ghostforge.ai',
    siteName: APP_NAME,
    title: APP_NAME,
    description:
      'Purple-team cybersecurity platform for comprehensive security assessment',
    images: [
      {
        url: 'https://ghostforge.ai/og-image.png',
        width: 1200,
        height: 630,
        alt: APP_NAME,
      },
    ],
  },
  robots: {
    index: true,
    follow: true,
  },
};

export const viewport: Viewport = {
  width: 'device-width',
  initialScale: 1,
  maximumScale: 5,
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <meta charSet="utf-8" />
        <meta httpEquiv="x-ua-compatible" content="ie=edge" />
        <link
          rel="icon"
          type="image/svg+xml"
          href="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 100 100'><text y='75' font-size='75'>👻</text></svg>"
        />
      </head>
      <body className="flex flex-col min-h-screen bg-white dark:bg-dark-base text-cyberdark-900 dark:text-dark-primary transition-colors duration-200">
        <ThemeProvider>
          <Header />
          <ErrorBoundary>
            <main className="flex-1">{children}</main>
          </ErrorBoundary>
          <Footer />
        </ThemeProvider>
      </body>
    </html>
  );
}
