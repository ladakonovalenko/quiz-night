// @vitest-environment jsdom
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { t } from '../i18n/uk'
import { JoinQr } from './game'

describe('JoinQr', () => {
  it('is an image with a name screen readers can say (axe svg-img-alt, audit U-01)', () => {
    render(<JoinQr url="https://quiz.example.com/play/K7MP4Q" />)
    const qr = screen.getByRole('img', { name: t.game.joinQr })
    expect(qr.tagName.toLowerCase()).toBe('svg')
  })
})
