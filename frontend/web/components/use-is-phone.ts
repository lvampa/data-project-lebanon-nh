import { useSyncExternalStore } from 'react'

// Under Tailwind's `sm` breakpoint. For what CSS alone can't change, such as a chart's margin.
const PHONE = '(max-width: 639px)'

function subscribe(onChange: () => void) {
  const query = window.matchMedia?.(PHONE)
  query?.addEventListener('change', onChange)
  return () => query?.removeEventListener('change', onChange)
}

export function useIsPhone(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => !!window.matchMedia?.(PHONE).matches,
    () => false,
  )
}
