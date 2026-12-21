import { describe, expect, it } from 'vitest'

import { FORMAT_STYLE, initialFormat, isScreenFormat, nextFormat, readFormatParam, SCREEN_FORMATS } from './format'

describe('screen format', () => {
  it('reads the format from the link fragment, next to the token', () => {
    expect(readFormatParam('#t=abc&f=hall')).toBe('hall')
    expect(readFormatParam('#t=abc')).toBeNull()
    expect(readFormatParam('#t=abc&f=cinema')).toBeNull()
  })

  it('prefers the link, then the saved choice, then the projector', () => {
    expect(initialFormat('#t=a&f=tv', 'hall')).toBe('tv')
    expect(initialFormat('#t=a', 'hall')).toBe('hall')
    expect(initialFormat('#t=a', 'garbage')).toBe('projector')
    expect(initialFormat('', null)).toBe('projector')
  })

  it('cycles through all formats with F', () => {
    expect(nextFormat('projector')).toBe('tv')
    expect(nextFormat('tv')).toBe('hall')
    expect(nextFormat('hall')).toBe('projector')
  })

  it('has a style for every format, with bigger text in the hall', () => {
    for (const f of SCREEN_FORMATS) expect(isScreenFormat(f) && FORMAT_STYLE[f].scale > 0).toBe(true)
    expect(FORMAT_STYLE.hall.scale).toBeGreaterThan(FORMAT_STYLE.projector.scale)
  })
})
