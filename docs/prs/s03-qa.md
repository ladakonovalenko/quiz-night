# stack/03-qa — Page Objects, Allure, Postman/Newman, test plan

- **Page Object Model:** `frontend/e2e/pages` — `LoginPage`, `HostHomePage`,
  `HostGamePage`, `TeamPhonePage`, `ScreenPage` on a `BasePage` with boxed steps and
  screenshot attachments. All 5 spec files use them; the old UI helpers in `support.ts`
  are gone (API setup and browser contexts stay there). 11/11 scenarios pass.
- **Allure:** `allure-playwright` (CI, or `ALLURE=1`): named steps, WebSocket frames of
  the room screen and the final screen as attachments. `allure-pytest`: each API call
  of the test client is a step; on failure the call list is attached. HTML via
  `npx allure@3.34.1 generate`; uploaded as artifacts `qa-reports` and `allure-backend`.
- **Postman/Newman:** `qa/postman` — 25 requests in 5 folders, 99 assertions: cookie
  session with automatic CSRF, negative cases (wrong password, missing CSRF, typo field,
  duplicate team, unknown code, after logout), refresh rotation. Every response is checked
  for time < 2 s, JSON and the common error shape. Newman (JUnit) runs in the e2e workflow.
- **Docs:** `docs/qa/TEST_PLAN.md` (scope, risks, levels, environments, entry/exit
  criteria, severities), `docs/qa/TEST_CASES.md` (20 cases → the tests that run them).
- **Tests on the artifacts:** the collection equals its builder's output, 15–25
  requests, no JWT; every test file and test name a case cites exists.
- D-74.
