import { describe, expect, it } from 'vitest'

import { plural } from '../i18n/uk'
import { moveId, parseVariants } from './editor'

describe('moveId', () => {
  it('moves an item up and down', () => {
    expect(moveId([1, 2, 3], 1, -1)).toEqual([2, 1, 3])
    expect(moveId([1, 2, 3], 1, 1)).toEqual([1, 3, 2])
  })

  it('does nothing at the edges', () => {
    expect(moveId([1, 2, 3], 0, -1)).toEqual([1, 2, 3])
    expect(moveId([1, 2, 3], 2, 1)).toEqual([1, 2, 3])
  })
})

describe('parseVariants', () => {
  it('splits lines, trims and drops empty ones', () => {
    expect(parseVariants('Франко\n  І. Франко \n\n')).toEqual(['Франко', 'І. Франко'])
    expect(parseVariants('')).toEqual([])
  })
})

describe('plural (Ukrainian)', () => {
  it.each([
    [1, 'бал'],
    [2, 'бали'],
    [4, 'бали'],
    [5, 'балів'],
    [11, 'балів'],
    [12, 'балів'],
    [21, 'бал'],
    [22, 'бали'],
    [111, 'балів'],
  ])('%i -> %s', (n, word) => {
    expect(plural(n, 'бал', 'бали', 'балів')).toBe(word)
  })
})
