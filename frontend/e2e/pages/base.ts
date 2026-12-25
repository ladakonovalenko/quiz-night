/**
 * Page Object Model: each screen of the app is a class with the actions a person does
 * there (join, answer, start the game) and the things they look at. Tests read like the
 * story of a game; selectors live in one place, so a renamed button is fixed once.
 *
 * Every action is a Playwright step (`test.step`): the HTML and Allure reports show
 * "Team Owls answers “Kyiv”" instead of a list of clicks.
 */
import { test, type Page } from '@playwright/test'

export abstract class BasePage {
  readonly page: Page

  constructor(page: Page) {
    this.page = page
  }

  protected step<T>(title: string, body: () => Promise<T>): Promise<T> {
    return test.step(title, body, { box: true })
  }

  /** A screenshot attached to the report (Allure shows it under the step). */
  async attachScreenshot(name: string): Promise<void> {
    await test.info().attach(name, { body: await this.page.screenshot(), contentType: 'image/png' })
  }
}
