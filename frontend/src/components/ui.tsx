// Small building blocks. All colors come from theme.css, so a redesign
// changes the tokens there, not these components.

import { useId, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type TextareaHTMLAttributes } from 'react'

import { t } from '../i18n/uk'

type Variant = 'primary' | 'secondary' | 'danger' | 'ghost'

const variants: Record<Variant, string> = {
  primary: 'bg-primary text-primary-contrast hover:brightness-110',
  secondary: 'border border-border-strong bg-surface-raised text-text hover:border-primary',
  danger: 'border border-danger/60 text-danger hover:bg-danger/10',
  ghost: 'text-muted hover:text-text',
}

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      type="button"
      className={`rounded-card px-4 py-2.5 font-semibold transition disabled:cursor-not-allowed disabled:opacity-40 ${variants[variant]} ${className}`}
      {...props}
    />
  )
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-card bg-surface p-5 ${className}`}>{children}</section>
}

export function Field({
  label,
  hint,
  ...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string; hint?: string }) {
  const id = useId()
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <input
        id={id}
        // The hint is read after the label, but is not part of the field's name.
        aria-describedby={hint ? `${id}-hint` : undefined}
        className="rounded-card border border-border-strong bg-bg px-3 py-2.5 text-text focus:border-primary"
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
    <label className="flex flex-col gap-1.5">
      <span className="text-sm text-muted">{label}</span>
      <textarea
        className="min-h-20 rounded-card border border-border-strong bg-bg px-3 py-2.5 text-text focus:border-primary"
        {...props}
      />
    </label>
  )
}

export function ErrorText({ children }: { children: ReactNode }) {
  if (!children) return null
  return (
    <p role="alert" className="rounded-card border border-danger/50 bg-danger/10 px-3 py-2 text-sm text-danger">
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
    primary: 'border-primary/60 text-primary',
  }
  return <span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs ${tones[tone]}`}>{children}</span>
}
