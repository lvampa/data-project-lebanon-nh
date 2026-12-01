import localFont from 'next/font/local'

const plexSans = localFont({
  src: [
    { path: '../brand/fonts/ibm-plex-sans-latin-400-normal.woff2', weight: '400' },
    { path: '../brand/fonts/ibm-plex-sans-latin-500-normal.woff2', weight: '500' },
    { path: '../brand/fonts/ibm-plex-sans-latin-600-normal.woff2', weight: '600' },
    { path: '../brand/fonts/ibm-plex-sans-latin-700-normal.woff2', weight: '700' },
  ],
  variable: '--font-sans',
})

const plexMono = localFont({
  src: [
    { path: '../brand/fonts/ibm-plex-mono-latin-400-normal.woff2', weight: '400' },
    { path: '../brand/fonts/ibm-plex-mono-latin-500-normal.woff2', weight: '500' },
  ],
  variable: '--font-mono',
})

// Goes on <body> so --font-sans and --font-mono are defined and Plex Sans is the default.
export const brandFontClasses = `${plexSans.variable} ${plexMono.variable} ${plexSans.className}`
