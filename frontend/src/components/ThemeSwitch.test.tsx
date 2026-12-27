// @vitest-environment jsdom
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'

import { t } from '../i18n'
import { savedTheme } from '../lib/storage'
import { setTheme, theme } from '../lib/theme'
import { ThemeSwitch } from './ThemeSwitch'

afterEach(() => {
  cleanup()
  setTheme('savanna')
  localStorage.clear()
})

describe('ThemeSwitch', () => {
  it('switches the theme on <html>, remembers it and marks the pressed swatch', async () => {
    render(<ThemeSwitch />)
    expect(screen.getByRole('group').getAttribute('aria-label')).toBe(t.common.themeLabel)
    await userEvent.click(screen.getByRole('button', { name: t.common.themes.club }))
    expect(theme).toBe('club')
    expect(document.documentElement.dataset.theme).toBe('club')
    expect(savedTheme.get()).toBe('club')
    expect(screen.getByRole('button', { name: t.common.themes.club }).getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByRole('button', { name: t.common.themes.savanna }).getAttribute('aria-pressed')).toBe('false')
  })
})
