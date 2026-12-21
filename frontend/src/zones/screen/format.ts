// Screen formats for the room display. Chosen in the host's screen link (#f=hall)
// or with the F key on the screen itself; the last choice is remembered on that device.

export const SCREEN_FORMATS = ['projector', 'tv', 'hall'] as const
export type ScreenFormat = (typeof SCREEN_FORMATS)[number]

/** `scale` multiplies every vh-based text size; `pad` is the frame padding in vh. */
export const FORMAT_STYLE: Record<ScreenFormat, { scale: number; pad: number }> = {
  projector: { scale: 1, pad: 4 }, // default: dark room, the picture is big
  tv: { scale: 0.92, pad: 2.5 }, // a sharp, closer screen: smaller text, thinner margins
  hall: { scale: 1.2, pad: 3 }, // a long room: bigger text, secondary lines hidden
}

export function isScreenFormat(value: unknown): value is ScreenFormat {
  return typeof value === 'string' && (SCREEN_FORMATS as readonly string[]).includes(value)
}

/** "#t=abc&f=hall" -> "hall"; anything unknown -> null. */
export function readFormatParam(hash: string): ScreenFormat | null {
  const value = new URLSearchParams(hash.replace(/^#/, '')).get('f')
  return isScreenFormat(value) ? value : null
}

export function nextFormat(format: ScreenFormat): ScreenFormat {
  return SCREEN_FORMATS[(SCREEN_FORMATS.indexOf(format) + 1) % SCREEN_FORMATS.length]!
}

/** Link parameter wins (the host chose it), then this device's last choice, then the projector default. */
export function initialFormat(hash: string, saved: unknown): ScreenFormat {
  return readFormatParam(hash) ?? (isScreenFormat(saved) ? saved : 'projector')
}
