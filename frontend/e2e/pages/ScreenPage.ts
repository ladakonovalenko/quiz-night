import { expect, type BrowserContext } from '@playwright/test'

import type { GameSetup } from '../support'
import { BasePage } from './base'

/** The room screen / projector (/screen/:code#t=<token>). */
export class ScreenPage extends BasePage {
  readonly noToken = this.page.getByText('Open the screen link the host shows you.')
  readonly winners = this.page.getByText('Winners')

  static async create(ctx: BrowserContext): Promise<ScreenPage> {
    return new ScreenPage(await ctx.newPage())
  }

  url(setup: GameSetup): string {
    return `/screen/${setup.code}#t=${encodeURIComponent(setup.screenToken)}&f=projector`
  }

  async open(setup: GameSetup, { wait = true } = {}): Promise<this> {
    await this.step(`Room screen opens ${setup.code}`, async () => {
      await this.page.goto(this.url(setup))
      if (wait) await expect(this.page.getByText(setup.code).first()).toBeVisible()
    })
    return this
  }

  async openWithoutToken(code: string): Promise<this> {
    await this.step(`Room screen opens ${code} without its token`, () => this.page.goto(`/screen/${code}`))
    return this
  }

  async expectText(text: string, exact = false): Promise<void> {
    await expect(this.page.getByText(text, { exact }).first()).toBeVisible()
  }
}
