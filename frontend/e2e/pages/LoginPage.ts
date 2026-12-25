import { expect } from '@playwright/test'

import { BasePage } from './base'

export class LoginPage extends BasePage {
  readonly email = this.page.getByLabel('Email')
  readonly password = this.page.getByLabel('Password')
  readonly submit = this.page.getByRole('button', { name: 'Sign in' })
  readonly signOut = this.page.getByRole('button', { name: 'Sign out' })
  readonly error = this.page.getByRole('alert')

  async open(): Promise<this> {
    await this.step('Open the sign-in page', () => this.page.goto('/host/login'))
    return this
  }

  async signIn(email: string, password: string): Promise<void> {
    await this.step(`Sign in as ${email}`, async () => {
      await this.email.fill(email)
      await this.password.fill(password)
      await this.submit.click()
    })
  }

  async expectSignedIn(): Promise<void> {
    await expect(this.signOut).toBeVisible()
  }
}
