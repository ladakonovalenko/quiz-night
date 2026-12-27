// Small building blocks. All colours come from the theme tokens (theme.css), so a theme or
// a redesign changes the tokens, not these components. Look: "Style 3" (D-78): capsule
// buttons, rounded cards with depth, a bold display font with an italic serif accent word.

import { useId, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type TextareaHTMLAttributes } from 'react'

import { t } from '../i18n'

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost' | 'cta'

const variants: Record<Variant, string> = {
  primary: 'glow-button bg-primary text-primary-contrast hover:brightness-110',
  secondary: 'border border-border-strong bg-transparent text-text hover:border-primary hover:bg-surface-raised',
  danger: 'border border-danger/70 text-danger hover:bg-danger/10',
  ghost: 'text-muted hover:text-text',
  // The dark capsule with a round amber icon on the right: the page's main action.
  cta: 'glow-panel justify-between bg-deep py-2 pr-2 pl-6 text-deep-text hover:-translate-y-0.5',
}

export function Button({
  variant = 'primary',
  className = '',
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type="button"
      className={`inline-flex min-h-12 items-center justify-center gap-3 rounded-full px-5 font-bold transition disabled:cursor-not-allowed disabled:opacity-40 ${variants[variant]} ${className}`}
      {...props}
    >
      {children}
      {variant === 'cta' && <CtaIcon />}
    </button>
  )
}

/** The round icon at the end of a CTA capsule (also used by CTA links). */
export function CtaIcon() {
  return (
    <span className="glow-button inline-flex size-11 shrink-0 items-center justify-center rounded-full bg-primary text-primary-contrast" aria-hidden="true">
      <ArrowIcon />
    </span>
  )
}

/** Classes for a <Link> that looks like a CTA capsule; put <CtaIcon /> inside. */
export const ctaLinkClass =
  'glow-panel inline-flex min-h-15 items-center justify-between gap-4 rounded-full bg-deep py-2 pr-2 pl-6 font-bold text-deep-text transition hover:-translate-y-0.5'

export function ArrowIcon({ className = 'size-[18px]' }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 12h14M13 6l6 6-6 6" />
    </svg>
  )
}

export function Card({ children, className = '', tone = 'raised' }: { children: ReactNode; className?: string; tone?: 'raised' | 'deep' }) {
  const look = tone === 'deep' ? 'glow-panel bg-deep text-deep-text' : 'card-depth border border-border'
  return <section className={`rounded-card p-6 ${look} ${className}`}>{children}</section>
}

/** Monospace caps above a heading: "НЕДІЛЯ, 27 ГРУДНЯ · ЛАДА". */
export function Eyebrow({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <p className={`eyebrow ${className}`}>{children}</p>
}

/** The italic serif word of a heading. Decoration only: the heading reads the same without it. */
export function Accent({ children }: { children: ReactNode }) {
  return <span className="accent-word glow-text">{children}</span>
}

export function Field({
  label,
  hint,
  className = '',
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  const id = useId()
  return (
    <div className="flex flex-col gap-2">
      <label htmlFor={id} className="text-sm font-bold">
        {label}
      </label>
      <input
        id={id}
        // The hint is read after the label, but is not part of the field's name.
        aria-describedby={hint ? `${id}-hint` : undefined}
        className={className || 'min-h-13 rounded-field border border-border-strong bg-bg px-4 text-base text-text focus:border-primary'}
        {...props}
      />
      {hint && (
        <span id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </span>
      )}
    </div>
  )
}

export function TextArea({
  label,
  ...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string }) {
  return (
    <label className="flex flex-col gap-2">
      <span className="text-sm font-bold">{label}</span>
      <textarea
        className="min-h-24 rounded-field border border-border-strong bg-bg px-4 py-3 text-text focus:border-primary"
        {...props}
      />
    </label>
  )
}

export function ErrorText({ children }: { children: ReactNode }) {
  if (!children) return null
  return (
    <p role="alert" className="rounded-field border border-danger/60 bg-danger/10 px-4 py-3 text-sm text-danger">
      {children}
    </p>
  )
}

export function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <Button
      variant="secondary"
      onClick={() => {
        void navigator.clipboard?.writeText(text).then(() => {
          setCopied(true)
          setTimeout(() => setCopied(false), 1500)
        })
      }}
    >
      {copied ? t.common.copied : t.common.copy}
    </Button>
  )
}

export function Badge({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'success' | 'danger' | 'primary' }) {
  const tones = {
    muted: 'border-border text-muted',
    success: 'border-success/60 text-success',
    danger: 'border-danger/60 text-danger',
    primary: 'border-primary/60 text-primary-text',
  }
  return <span className={`inline-flex items-center rounded-full border px-3 py-1 text-xs font-bold ${tones[tone]}`}>{children}</span>
}

/** A team name or a short fact in a pill. */
export function Chip({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2 rounded-full border border-border bg-text/5 px-3.5 py-2 text-sm font-bold ${className}`}>{children}</span>
  )
}

/** Three bouncing dots: "something is happening, wait". */
export function Dots() {
  return (
    <span className="dots" aria-hidden="true">
      <span />
      <span />
      <span />
    </span>
  )
}
