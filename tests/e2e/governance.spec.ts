import { expect, test, type Page } from '@playwright/test'

// One serial story against a freshly wiped database: seed → decide → blocked gates → owner workflow → incidents → audit.
test.describe.configure({ mode: 'serial' })

async function as(page: Page, persona: string) {
  await page.getByTestId('persona').selectOption(persona)
  await expect(page.getByTestId('whoami')).not.toHaveText('—')
}
async function openSystem(page: Page, ref: string) {
  await page.goto('/systems')
  await page.getByTestId(`row-${ref}`).getByRole('link').click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText(ref)
}

test('empty state, demo label and seeding the fictional scenario', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByTestId('demo-banner')).toContainText(/demo/i)
  await expect(page.getByTestId('mode-label')).toHaveText('demo')
  await expect(page.getByTestId('empty-state')).toBeVisible()
  await as(page, 'u-sofia')
  await expect(page.getByTestId('seed-button')).toBeDisabled()
  await as(page, 'u-avery')
  await page.getByTestId('seed-button').click()
  await expect(page.getByTestId('metric-control_coverage')).toContainText('81.0%', { timeout: 30_000 })
  await expect(page.getByTestId('metric-evidence_completeness')).toContainText('70.4%')
  await expect(page.getByTestId('metric-assessment_completion')).toContainText('86.7%')
  await expect(page.getByTestId('metric-overdue_reviews')).toContainText('5')
  await expect(page.getByTestId('reminders')).toContainText('SYS-001')
  await expect(page.getByTestId('tier-chart')).toBeVisible()
})

test('approval is blocked with the failing gates listed', async ({ page }) => {
  await page.goto('/reviews')
  await as(page, 'u-sofia')
  const card = page.getByTestId('review-SYS-002')
  await expect(card.getByTestId('review-gates')).toBeVisible()
  await card.getByTestId('approve').click()
  await expect(card.getByTestId('decision-error')).toContainText(/gate/i)
  await expect(card.getByTestId('blocked-gates').locator('li')).toHaveCount(3)
  await expect(card.getByTestId('review-status')).toHaveText('requested')
})

test('separation of duties: only reviewers see decision buttons', async ({ page }) => {
  await page.goto('/reviews')
  await as(page, 'u-avery')
  const card = page.getByTestId('review-SYS-012')
  await expect(card).toContainText('Only reviewers can decide')
  await expect(card.getByTestId('approve')).toHaveCount(0)
})

test('reviewer approves a system whose gates all pass', async ({ page }) => {
  await page.goto('/reviews')
  await as(page, 'u-sofia')
  const card = page.getByTestId('review-SYS-012')
  await card.getByLabel('Decision note').fill('All controls evidenced; approve for internal use.')
  await card.getByTestId('approve').click()
  await expect(card).toHaveCount(0) // leaves the open queue
  await openSystem(page, 'SYS-012')
  await expect(page.getByTestId('system-status')).toHaveText('approved')
})

test('owner registers a system, assesses it with a live score and registers evidence; reviewer accepts it', async ({ page }) => {
  await page.goto('/systems')
  await as(page, 'u-lena')
  await page.getByTestId('new-system').click()
  await page.getByLabel('Name').fill('E2E Broker Email Triage')
  await page.getByLabel('Business unit').fill('Broker Services')
  await page.getByLabel('Description').fill('Classifies incoming broker emails by topic and urgency.')
  await page.getByLabel('Intended purpose').fill('Route emails to the right queue; staff read every email.')
  await page.getByLabel('Model type').fill('Fine-tuned text classifier')
  await page.getByTestId('create-system').click()
  await expect(page.getByRole('heading', { level: 1 })).toContainText('E2E Broker Email Triage')
  await expect(page.getByTestId('system-tier')).toHaveText('unassessed')
  await page.getByTestId('tab-assessment').click()
  const answers: Record<string, string> = {
    q_decision: 'internal_productivity', q_autonomy: 'human_every', q_affected: 'internal', q_scale: 'medium',
    q_personal_data: 'personal', q_model_type: 'ml', q_explainability: 'partial', q_third_party: 'in_house',
    q_untrusted_input: 'yes', q_reversibility: 'easy', q_biometric: 'none', q_manipulation: 'no',
  }
  for (const [q, v] of Object.entries(answers)) await page.locator(`input[name="${q}"][value="${v}"]`).check()
  await expect(page.getByTestId('score-preview')).toContainText('12/12 answered')
  await page.getByTestId('submit-assessment').click()
  await expect(page.getByTestId('system-tier')).not.toHaveText('unassessed')
  await page.getByTestId('tab-controls').click()
  const first = page.locator('[data-testid^="control-C-"]').first()
  await first.getByTestId('mark-implemented').click()
  await expect(first.getByTestId('control-status')).toHaveText('implemented')
  await first.getByLabel('Evidence title').fill('Design review record')
  await first.getByLabel('Evidence location').fill('https://docs.example.invalid/review-42')
  await first.getByTestId('submit-evidence').click()
  await expect(first).toContainText('Design review record')
  await as(page, 'u-tomas')
  await first.getByTestId('accept-evidence').click()
  await expect(first.locator('.badge', { hasText: 'accepted' })).toBeVisible()
})

test('incident reported against an approved system and resolved', async ({ page }) => {
  await page.goto('/incidents')
  await as(page, 'u-avery')
  await page.getByLabel('System').selectOption({ label: 'SYS-012 · Internal Knowledge Search' })
  await page.getByLabel('Severity').selectOption('high')
  await page.getByLabel('Incident title').fill('Answer cited a withdrawn procedure')
  await page.getByLabel('Incident description').fill('An employee received a citation to a procedure withdrawn last month.')
  await page.getByTestId('report-incident').click()
  const card = page.locator('[data-testid^="incident-INC-"]', { hasText: 'withdrawn procedure' })
  await expect(card.getByTestId('incident-status')).toHaveText('open')
  await card.getByLabel(/Resolution for/).fill('Re-indexed the wiki and removed withdrawn pages from the corpus.')
  await card.getByTestId('resolve-incident').click()
  await expect(card.getByTestId('incident-status')).toHaveText('resolved')
})

test('auditor verifies the hash chain and downloads the export', async ({ page }) => {
  await page.goto('/audit')
  await as(page, 'u-jordan')
  await expect(page.getByTestId('new-system')).toHaveCount(0)
  await page.getByTestId('verify-audit').click()
  await expect(page.getByTestId('verify-result')).toContainText('Chain valid')
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByTestId('export-jsonl').click()])
  expect(download.suggestedFilename()).toBe('audit-log.jsonl')
  await expect(page.getByTestId('export-result')).toContainText('SHA-256')
  await expect(page.getByTestId('audit-table')).toContainText('review.approved')
})

test('policy template renders with system data and a disclaimer', async ({ page }) => {
  await page.goto('/policies')
  await page.locator('[data-testid^="policy-"]').first().click()
  await page.getByLabel('System for policy').selectOption({ label: 'SYS-012 · Internal Knowledge Search' })
  await page.getByTestId('render-policy').click()
  await expect(page.getByTestId('policy-output')).toContainText('Internal Knowledge Search')
  await expect(page.getByText(/not legal advice/i).first()).toBeVisible()
})

test('mobile layout: menu opens navigation', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await page.getByTestId('menu-button').click()
  await page.getByTestId('nav-systems').last().click()
  await expect(page.getByTestId('systems-table')).toBeVisible()
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(1)
})
