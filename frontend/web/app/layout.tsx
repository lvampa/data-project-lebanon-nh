import type { Metadata, Viewport } from 'next'
import './globals.css'
import { SiteHeader } from '@project/ui/components/site/site-header'
import { SiteFooter } from '@project/ui/components/site/site-footer'
import { brandFontClasses } from '@project/ui/lib/fonts'

export const metadata: Metadata = {
  title: 'Lebanon Data Project',
  description:
    'Elections, public safety, population, properties and city government in Lebanon, NH.',
  icons: {
    icon: [
      { url: '/favicon.ico', sizes: '48x48' },
      { url: '/favicon.svg', type: 'image/svg+xml' },
    ],
    apple: '/apple-touch-icon.png',
  },
  manifest: '/site.webmanifest',
}

export const viewport: Viewport = {
  themeColor: '#14233c',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={`${brandFontClasses} flex min-h-dvh flex-col overflow-x-clip`}>
        <SiteHeader />
        <main className="max-w-7xl w-full mx-auto px-5 py-6 flex-1 md:px-8">{children}</main>
        <SiteFooter />
      </body>
    </html>
  )
}
