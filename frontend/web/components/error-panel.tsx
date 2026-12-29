import { Button } from '@project/ui/components/ui/button'

// An error with a way to try again. As a whole page it is a heading and an alert. `inline`
// stands where one body goes: it is compact and silent, since a page can show several and
// announces the failure once.
export function ErrorPanel({
  title,
  message,
  onRetry,
  inline = false,
}: {
  title: string
  message: string
  onRetry: () => void
  inline?: boolean
}) {
  const retry = (
    <Button variant="outline" onClick={onRetry}>
      Try again
    </Button>
  )
  if (inline) {
    return (
      <div className="flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-center text-sm">
        <p className="font-semibold">{title}</p>
        <p className="text-muted-foreground">{message}</p>
        {retry}
      </div>
    )
  }
  return (
    <div role="alert" className="flex flex-col items-center justify-center gap-4 py-20 text-center">
      <h2 className="text-xl font-semibold">{title}</h2>
      <p className="text-muted-foreground">{message}</p>
      {retry}
    </div>
  )
}
