// Small decorative pieces of the design (D-78) shared by the pages.
import { Accent } from './ui'

/** "Мої квізи" -> "Мої *квізи*": the last word in the italic accent. Works in any language. */
export function AccentLast({ text }: { text: string }) {
  const cut = text.lastIndexOf(' ')
  if (cut < 0) return <Accent>{text}</Accent>
  return (
    <>
      {text.slice(0, cut + 1)}
      <Accent>{text.slice(cut + 1)}</Accent>
    </>
  )
}

const WAVE = Array.from({ length: 56 }, (_, i) => 8 + Math.round(34 * Math.abs(Math.sin(i * 0.37)) * (0.55 + 0.45 * Math.abs(Math.cos(i * 1.7)))))

/** A quiet sound wave: decoration for empty states. */
export function Wave() {
  return (
    <div aria-hidden="true" className="flex h-14 min-w-0 flex-[1_1_18rem] items-center gap-1 overflow-hidden">
      {WAVE.map((height, i) => (
        <span
          key={i}
          className={`w-[3px] shrink-0 rounded-full ${i > 22 && i < 34 ? 'bg-primary' : 'bg-deep-text/20'}`}
          style={{ height }}
        />
      ))}
    </div>
  )
}
