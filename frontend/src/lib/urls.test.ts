import { describe, expect, it } from 'vitest'

import {
  cleanGameCode,
  gameSocketUrl,
  joinLink,
  normalizeBaseUrl,
  readScreenToken,
  screenLink,
  toWebSocketUrl,
} from './urls'

describe('normalizeBaseUrl', () => {
  it('uses the fallback when the value is missing or blank', () => {
    expect(normalizeBaseUrl(undefined, 'http://localhost:8000')).toBe('http://localhost:8000')
    expect(normalizeBaseUrl('   ', 'http://localhost:8000')).toBe('http://localhost:8000')
  })

  it('strips trailing slashes', () => {
    expect(normalizeBaseUrl('https://api.example.com///', 'x')).toBe('https://api.example.com')
  })
})

describe('toWebSocketUrl', () => {
  it('maps http to ws', () => {
    expect(toWebSocketUrl('http://localhost:8000')).toBe('ws://localhost:8000')
  })

  it('maps https to wss (required on a deployed site)', () => {
    expect(toWebSocketUrl('https://api.example.com')).toBe('wss://api.example.com')
  })

  it('keeps the path', () => {
    expect(toWebSocketUrl('https://example.com/api')).toBe('wss://example.com/api')
  })

  it('rejects other protocols', () => {
    expect(() => toWebSocketUrl('ftp://example.com')).toThrow('Unsupported protocol')
  })
})

describe('game links', () => {
  it('builds the socket URL with the right query parameter', () => {
    expect(gameSocketUrl('wss://api.x', 'K7MP4Q', { team_token: 'a+b/c' })).toBe(
      'wss://api.x/ws/games/K7MP4Q?team_token=a%2Bb%2Fc',
    )
  })

  it('puts the screen token into the fragment and reads it back', () => {
    const link = screenLink('https://quiz.app', 'K7MP4Q', 'tok-en_1')
    expect(link).toBe('https://quiz.app/screen/K7MP4Q#t=tok-en_1')
    expect(readScreenToken(new URL(link).hash)).toBe('tok-en_1')
    expect(readScreenToken('')).toBeNull()
  })

  it('adds the screen format to the fragment when the host chose one', () => {
    const link = screenLink('https://quiz.app', 'K7MP4Q', 'tok', 'hall')
    expect(link).toBe('https://quiz.app/screen/K7MP4Q#t=tok&f=hall')
    expect(readScreenToken(new URL(link).hash)).toBe('tok')
  })

  it('builds the QR join link', () => {
    expect(joinLink('https://quiz.app', 'K7MP4Q')).toBe('https://quiz.app/play/K7MP4Q')
  })

  it('cleans a typed code', () => {
    expect(cleanGameCode(' k7m p4q ')).toBe('K7MP4Q')
  })
})
