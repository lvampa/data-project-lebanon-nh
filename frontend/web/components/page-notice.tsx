import Link from 'next/link'
import { buttonVariants } from '@project/ui/components/ui/button'
import { cn } from '@project/ui/lib/utils'

interface Props {
  eyebrow: string
  title: string
  body: string
}

export function PageNotice({ eyebrow, title, body }: Props) {
  return (
    <section className="flex flex-col items-start gap-6 py-16 md:py-24">
      <p className="eyebrow">{eyebrow}</p>
      <h1 className="max-w-4xl text-pretty text-display-2">{title}</h1>
      <p className="max-w-2xl text-base leading-6.5 text-muted-foreground md:text-lg md:leading-7">
        {body}
      </p>
      <Link href="/" className={cn(buttonVariants({ size: 'pill' }))}>
        Back to the homepage
      </Link>
    </section>
  )
}
