import { Link } from 'react-router'

import { Spotlit } from '../components/Mascot'
import { AccentLast } from '../components/decor'
import { CtaIcon, ctaLinkClass, Eyebrow } from '../components/ui'
import { t } from '../i18n'

export function NotFoundPage() {
  return (
    <main className="backdrop flex min-h-screen flex-wrap items-center justify-center gap-14 p-8">
      <Spotlit pose="ok" size={300}>
        {/* The lion holds up a sign: "Question #404 — not found". */}
        <div aria-hidden="true" className="bob absolute top-10 -left-24 -rotate-6">
          <div className="flex flex-col items-center gap-0.5 rounded-2xl bg-[#f7f3ec] px-5 py-4 text-center text-[#2a1606] shadow-[0_20px_30px_-16px_var(--color-shadow)]">
            <span className="font-mono text-[0.7rem] tracking-wider uppercase">{t.notFound.sign}</span>
            <span className="font-display text-lg font-semibold">{t.notFound.signText}</span>
          </div>
          <div className="mx-auto h-12 w-1.5 rounded-full bg-[#8a5a2a]" />
        </div>
      </Spotlit>
      <div className="flex max-w-md flex-col gap-5">
        <Eyebrow>{t.notFound.eyebrow}</Eyebrow>
        <h1 className="font-display text-4xl font-semibold">
          <AccentLast text={t.notFound.title} />
        </h1>
        <p className="text-lg leading-relaxed text-muted">{t.notFound.joke}</p>
        <Link to="/" className={`${ctaLinkClass} self-start`}>
          {t.notFound.backHome}
          <CtaIcon />
        </Link>
      </div>
    </main>
  )
}
