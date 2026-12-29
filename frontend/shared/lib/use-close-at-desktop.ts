import { useEffect } from 'react'

const DESKTOP = '(min-width: 768px)'

// A sheet is for phones. When the window grows to the desktop layout, which hides the sheet,
// close it, so its backdrop, scroll lock and focus trap do not stay behind a hidden panel.
// `desktop` is for a sheet that hides at another width than the site header's.
export function useCloseAtDesktop(open: boolean, close: () => void, desktop = DESKTOP): void {
  useEffect(() => {
    if (!open || typeof window.matchMedia !== 'function') return
    const query = window.matchMedia(desktop)
    const onChange = (event: MediaQueryListEvent) => event.matches && close()
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [open, close, desktop])
}
