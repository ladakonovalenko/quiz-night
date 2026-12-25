import { expect, type BrowserContext } from '@playwright/test'

import { signInContext, type GameSetup } from '../support'
import { BasePage } from './base'

/** The host's control panel of one game (/host/games/:id). */
export class HostGamePage extends BasePage {
  readonly startGame = this.page.getByRole('button', { name: /Start game/ })
  readonly closeQuestion = this.page.getByRole('button', { name: 'Close question' })
  readonly reviewAnswers = this.page.getByRole('button', { name: 'Review answers' })
  readonly showAnswer = this.page.getByRole('button', { name: 'Show answer' })
  readonly showScoreboard = this.page.getByRole('button', { name: 'Show scoreboard' })
  readonly toFinal = this.page.getByRole('button', { name: 'To the final →' })
  readonly downloadResults = this.page.getByRole('button', { name: 'Download results (CSV)' })
  readonly signOut = this.page.getByRole('button', { name: 'Sign out' })
  readonly correctAnswerHint = this.page.getByText('Correct answer (only you see it)')

  /** Signs the context in with the host's cookies and opens the game. */
  static async open(ctx: BrowserContext, setup: GameSetup): Promise<HostGamePage> {
    await signInContext(ctx, setup.hostCookies)
    await ctx.addInitScript(
      ([gameId, screenToken]) => {
        localStorage.setItem(`quiz-night:screen-token:${gameId}`, JSON.stringify(screenToken))
      },
      [setup.gameId, setup.screenToken] as const,
    )
    const host = new HostGamePage(await ctx.newPage())
    await host.step(`Host opens game ${setup.code}`, async () => {
      await host.page.goto(`/host/games/${setup.gameId}`)
      await expect(host.page.getByText(setup.code).first()).toBeVisible()
    })
    return host
  }

  async expectTeam(name: string): Promise<void> {
    await expect(this.page.getByText(name).first()).toBeVisible()
  }

  async expectAnswered(count: number, of: number): Promise<void> {
    await expect(this.page.getByText(`${count} of ${of} answered`)).toBeVisible()
  }

  async start(): Promise<void> {
    await this.step('Host starts the game', () => this.startGame.click())
  }

  async closeAndReview(): Promise<void> {
    await this.step('Host closes the question and opens the review', async () => {
      await this.closeQuestion.click()
      await this.reviewAnswers.click()
    })
  }

  acceptButton(text: string) {
    return this.page.getByRole('button', { name: `Accept: “${text}”`, exact: true })
  }

  /** Review: accept the groups whose answer is in `accepted`, reject the others. */
  async judge(accepted: string[], rejected: string[]): Promise<void> {
    await this.step(`Host accepts ${accepted.join(', ') || 'nothing'}, rejects ${rejected.join(', ') || 'nothing'}`, async () => {
      for (const text of accepted) await this.acceptButton(text).click()
      for (const text of rejected) {
        await this.page.getByRole('button', { name: `Reject: “${text}”`, exact: true }).click()
      }
      await expect(this.page.getByText('All groups reviewed')).toBeVisible()
    })
  }

  async reveal(): Promise<void> {
    await this.step('Host reveals the answer', () => this.showAnswer.click())
  }

  async finish(): Promise<void> {
    await this.step('Host shows the scoreboard and the final', async () => {
      await this.showScoreboard.click()
      await this.toFinal.click()
    })
  }

  /** Downloads the results table and returns the file name. */
  async downloadCsv(): Promise<string> {
    return this.step('Host downloads the results (CSV)', async () => {
      const download = this.page.waitForEvent('download')
      await this.downloadResults.click()
      return (await download).suggestedFilename()
    })
  }
}
