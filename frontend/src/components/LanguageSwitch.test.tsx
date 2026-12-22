// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'

import { lang, setLang } from '../i18n'
import { savedLang } from '../lib/storage'
import { LanguageSwitch } from './LanguageSwitch'

afterEach(() => {
  cleanup()
  setLang('uk')
  localStorage.clear()
})

describe('LanguageSwitch', () => {
  it('switches to English, remembers it and marks the pressed button', async () => {
    render(<LanguageSwitch />)
    await userEvent.click(screen.getByRole('button', { name: 'EN' }))
    expect(lang).toBe('en')
    expect(savedLang.get()).toBe('en')
    expect(screen.getByRole('button', { name: 'EN' }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByRole('group').getAttribute('aria-label')).toBe('Interface language')
  })
})
