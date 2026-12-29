// True only under `bun run dev:sample`, which sets the variable. A built site never has it, so
// a page that labels made-up data can rely on it.
export const SAMPLE_MODE = process.env.NEXT_PUBLIC_SAMPLE_MODE === '1'
