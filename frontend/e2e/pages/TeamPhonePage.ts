import { expect, type BrowserContext } from '@playwright/test'

import { BasePage } from './base'

/** A team's phone (/play/:code): join form, the question, results. */
export class TeamPhonePage extends BasePage {
  name = ''
  readonly teamName = this.page.getByLabel('Team name')
  readonly joinButton = this.page.getByRole('button', { name: 'Join' })
  readonly answerField = this.page.getByLabel('Your answer')
  readonly sendButton = this.page.getByRole('button', { name: 'Send' })
  readonly waiting = this.page.getByText("You're in! Waiting for the start…")
  readonly received = this.page.getByText('Answer received ✓')
  readonly offline = this.page.getByText('No connection. Reconnecting…')
  readonly queued = this.page.getByText(/is queued and will be sent/)
  readonly timeUp = this.page.getByText("Time's up!")
  readonly correct = this.page.getByText('Correct!')
  readonly wrong = this.page.getByText('Not this time')
  readonly thanks = this.page.getByText('Thanks for playing!')

  static async create(ctx: BrowserContext): Promise<TeamPhonePage> {
    return new TeamPhonePage(await ctx.newPage())
  }

  async openJoin(code: string): Promise<this> {
    await this.step(`Open the join page of ${code}`, async () => {
      await this.page.goto(`/play/${code}`)
      await expect(this.teamName).toBeVisible()
    })
    return this
  }

  async join(code: string, name: string): Promise<this> {
    this.name = name
    await this.openJoin(code)
    await this.step(`Team ${name} joins`, async () => {
      await this.teamName.fill(name)
      await this.joinButton.click()
      await expect(this.waiting).toBeVisible()
    })
    return this
  }

  /** Sends an answer and waits for the server's confirmation. */
  async answer(text: string): Promise<void> {
    await this.step(`Team ${this.name} answers “${text}”`, async () => {
      await this.type(text)
      await expect(this.received).toBeVisible()
    })
  }

  /** Types and sends without waiting for the confirmation (offline queue). */
  async type(text: string): Promise<void> {
    await this.answerField.fill(text)
    await this.sendButton.click()
  }

  async expectQuestion(): Promise<void> {
    await expect(this.answerField).toBeVisible()
  }

  async expectPlace(text: string): Promise<void> {
    await expect(this.page.getByText(text)).toBeVisible()
  }
}
