import { expect } from '@playwright/test'

import { BasePage } from './base'

/** The host's list of quizzes and games (/host). */
export class HostHomePage extends BasePage {
  readonly signOut = this.page.getByRole('button', { name: 'Sign out' })

  async open(): Promise<this> {
    await this.step('Open the host home page', () => this.page.goto('/host'))
    return this
  }

  async expectGame(code: string): Promise<void> {
    await expect(this.page.getByText(code).first()).toBeVisible()
  }

  async logOut(): Promise<void> {
    await this.step('Host signs out', () => this.signOut.click())
  }
}
