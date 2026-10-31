import type { Metadata } from 'next'
import { brandFontClasses } from '@project/ui/lib/fonts'
import './globals.css'
import { Sidebar } from '@/components/sidebar'

export const metadata: Metadata = {
  title: 'Lebanon NH — Admin',
  description: 'Internal admin dashboard',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className={`${brandFontClasses} flex h-screen overflow-hidden bg-background`}>
        <Sidebar />
        <main className="flex flex-1 flex-col min-w-0 overflow-auto">
          <div className="flex-1 px-6 py-6">{children}</div>
        </main>
      </body>
    </html>
  )
}
