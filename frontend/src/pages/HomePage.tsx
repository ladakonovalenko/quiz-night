import { Link } from 'react-router'

import { ApiStatus } from '../components/ApiStatus'
import { LanguageSwitch } from '../components/LanguageSwitch'
import { Spotlit } from '../components/Mascot'
import { ThemeSwitch } from '../components/ThemeSwitch'
import { Accent, ArrowIcon, CtaIcon, ctaLinkClass, Eyebrow } from '../components/ui'
import { t } from '../i18n'

/** Landing: who are you (running the game / a team) and how a quiz night works (design D-78). */
export function HomePage() {
  return (
    <div className="backdrop min-h-screen">
      <main className="mx-auto flex max-w-6xl flex-col gap-16 px-5 py-12 md:px-10 md:py-16">
        <section className="flex flex-wrap items-center gap-12">
          <div className="flex min-w-0 flex-[1_1_30rem] flex-col gap-6">
            <Eyebrow>{t.home.eyebrow}</Eyebrow>
            <h1 className="font-display text-4xl leading-[1.06] font-semibold tracking-tight md:text-6xl">
              {t.home.title} <Accent>{t.home.titleAccent}</Accent>
            </h1>
            <p className="max-w-lg text-lg leading-relaxed text-muted">{t.home.lead}</p>
            <div className="flex max-w-md flex-col gap-3">
              <Link to="/host" className={ctaLinkClass}>
                {t.home.hostLink}
                <CtaIcon />
              </Link>
              <Link
                to="/play"
                className="flex min-h-15 items-center justify-between rounded-full border border-border-strong px-6 font-bold transition hover:border-primary"
              >
                {t.home.playLink}
                <ArrowIcon />
              </Link>
            </div>
            <p className="text-sm text-muted">{t.home.screenHint}</p>
            <div className="flex flex-wrap items-center gap-3">
              <ThemeSwitch />
              <LanguageSwitch />
            </div>
            <ApiStatus wakingCard />
          </div>
          <div className="flex flex-[1_1_20rem] justify-center">
            <Spotlit pose="mic" size={340} />
          </div>
        </section>

        <section className="flex flex-col gap-8">
          <div className="flex items-baseline justify-between gap-4 border-b border-border pb-4">
            <h2 className="font-display text-2xl font-semibold tracking-tight md:text-3xl">
              {t.home.howTitle} <Accent>{t.home.howAccent}</Accent>
            </h2>
            <span className="eyebrow">{t.home.howSteps}</span>
          </div>
          <ol className="grid gap-6 md:grid-cols-3">
            {t.home.steps.map((step, i) => (
              <li key={step.title} className="card-depth flex flex-col gap-5 rounded-card border border-border p-6">
                <Device kind={i} label={step.device} />
                <div className="flex gap-3">
                  <span aria-hidden="true" className="font-display text-2xl font-semibold text-highlight">
                    {i + 1}
                  </span>
                  <div className="flex flex-col gap-1">
                    <h3 className="font-bold">{step.title}</h3>
                    <p className="text-sm leading-relaxed text-muted">{step.text}</p>
                  </div>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </main>
    </div>
  )
}

/** A tiny drawing of the laptop, the phone or the room screen. Decoration: the step's text says it all. */
function Device({ kind, label }: { kind: number; label: string }) {
  const frame = ['h-36 w-full max-w-60 rounded-2xl', 'h-36 w-24 rounded-[1.4rem]', 'h-36 w-full max-w-60 rounded-lg'][kind]
  return (
    <div className="flex flex-col items-center gap-3" aria-hidden="true">
      <div className={`flex flex-col items-center justify-center gap-2 overflow-hidden border-[6px] border-deep bg-bg p-3 shadow-[0_30px_50px_-28px_var(--color-shadow)] ${frame}`}>
        {kind === 0 && (
          <>
            <span className="font-display text-xs font-semibold">{t.appName}</span>
            <span className="rounded-full bg-primary px-3 py-1 text-[0.65rem] font-extrabold text-primary-contrast">▶</span>
          </>
        )}
        {kind === 1 && (
          <>
            <span className="font-mono text-sm font-bold tracking-widest text-primary-text">K7MP</span>
            <span className="h-5 w-16 rounded-md border border-border" />
            <span className="h-4 w-14 rounded-full bg-deep" />
          </>
        )}
        {kind === 2 && (
          <>
            <span className="h-2 w-32 rounded-full bg-text/50" />
            <span className="h-2 w-24 rounded-full bg-text/30" />
            <span className="mt-1 size-10 rounded-full border-4 border-primary border-r-border" />
          </>
        )}
      </div>
      <span className="eyebrow">{label}</span>
    </div>
  )
}
