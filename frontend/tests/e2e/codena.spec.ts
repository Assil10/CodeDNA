import { expect, test, type APIRequestContext, type Page } from '@playwright/test';

async function startRealRun(request: APIRequestContext): Promise<string> {
  const response = await request.post('/api/v1/analyses', {
    data: { source: { kind: 'local', value: 'e2e-sample' } },
  });
  expect(response.status(), await response.text()).toBe(201);
  const run = (await response.json()) as { id: string; status: string };
  expect(run.status).toBe('succeeded');
  return run.id;
}

async function openPage(page: Page, label: string, hash: string) {
  await page.getByRole('button', { name: label }).click();
  await expect(page).toHaveURL(new RegExp(`#/${hash}$`));
}

test.beforeAll(async ({ request }) => {
  await startRealRun(request);
});

test('submits real analyses, measures evidence, and rejects disallowed sources', async ({
  page,
}) => {
  test.setTimeout(90_000);
  await page.goto('/#/overview');
  await expect(page.getByText('Backend connected')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'CodeDNA' })).toBeVisible();

  const activeRun = page.locator('section', {
    has: page.getByRole('heading', { name: 'Active run' }),
  });
  await expect(activeRun.getByText('succeeded')).toBeVisible({ timeout: 60_000 });
  await expect(activeRun.getByText('Evidence window:', { exact: false })).toBeVisible();
  await expect(activeRun.getByText('29', { exact: true })).toBeVisible();
  await expect(page.getByText('e2e-sample')).toBeVisible();

  // Server-side URL allow-list: error is surfaced in the UI without leaking server paths.
  await page.getByPlaceholder('https://github.com/owner/repo.git').fill('https://evil.example/repo.git');
  await page.getByRole('button', { name: 'Start analysis' }).click();
  await expect(page.getByRole('alert')).toContainText(/host|Allowed/i);

  // Valid local submission through the browser UI.
  await page.getByRole('button', { name: 'local', exact: true }).click();
  await page.getByPlaceholder('repo-name').fill('e2e-sample');
  await page.getByRole('button', { name: 'Start analysis' }).click();
  await expect(page.getByRole('button', { name: 'Re-run pinned commit' })).toBeVisible();
  await page.getByRole('button', { name: 'Re-run pinned commit' }).click();
  await expect
    .poll(async () =>
      page
        .locator('section', { hasText: 'Recent runs' })
        .locator('tbody tr')
        .count(),
    )
    .toBeGreaterThanOrEqual(3);
  await expect(page.locator('body')).not.toContainText('codena-e2e-stack');
});

test('explores rename-aware file metrics, commits, timeline, and typed graphs', async ({ page }) => {
  await page.goto('/#/overview');
  await expect(page.getByText('Backend connected')).toBeVisible();

  await openPage(page, 'Explorer', 'explorer');
  await expect(page.getByText('pkg/mod00.py').first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText('Temporal co-change coupling')).toBeVisible();
  await page.getByRole('button', { name: /change 0/ }).click();
  await expect(page.getByText(/merge=false/)).toBeVisible();

  await openPage(page, 'Timeline', 'timeline');
  await expect(page.getByText('Insertions and deletions per commit')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Cumulative churn' })).toBeVisible();
  await expect(page.getByText('alice@example.com')).toBeVisible();
  await expect(page.getByText('initial commit')).toBeVisible();

  await openPage(page, 'Graph', 'graph');
  await expect(page.getByText(/\d+ nodes · \d+ edges/)).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole('button', { name: 'imports' })).toBeVisible();
  await expect(page.getByText('Edge semantics')).toBeVisible();
  await expect(page.getByText('Highest coupling nodes')).toBeVisible();
  await page.getByRole('button', { name: 'package', exact: true }).click();
  await expect(page.getByRole('button', { name: 'package', exact: true })).toHaveAttribute(
    'aria-pressed',
    'true',
  );
});

test('shows grounded deterministic risk, honest ML results, and checksummed reports', async ({
  page,
}) => {
  await page.goto('/#/overview');
  await expect(page.getByText('Backend connected')).toBeVisible();

  await openPage(page, 'Risk', 'risk');
  await expect(page.getByText('Explainable risk')).toBeVisible();
  await expect(page.getByText(/v1\.0\.0/).first()).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText(/Historical evidence/).first()).toBeVisible();
  await expect(page.getByText(/Suggested investigation/).first()).toBeVisible();

  await openPage(page, 'Predictions', 'predictions');
  await expect(page.getByText('Predictive research')).toBeVisible();
  const insufficient = page.getByText('Insufficient data — no validated model available');
  if (await insufficient.isVisible()) {
    await expect(page.getByText(/No predictions are fabricated/)).toBeVisible();
  } else {
    await expect(page.getByText('Calibration on held-out period')).toBeVisible({ timeout: 30_000 });
    await expect(page.getByText('Candidate models')).toBeVisible();
  }

  await openPage(page, 'Reports', 'reports');
  await expect(
    page.getByRole('cell', { name: 'report_pdf', exact: true }),
  ).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole('cell', { name: 'report_json', exact: true })).toBeVisible();
  await expect(page.getByText(/Checksum \(SHA-256\)/)).toBeVisible();
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download PDF' }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/^codena-report-.*\.pdf$/);
});

test('preserves hash navigation and backend state after reload', async ({ page }) => {
  await page.goto('/#/risk');
  await expect(page.getByRole('heading', { name: 'Explainable risk' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Risk' })).toHaveAttribute('aria-current', 'page');

  await page.reload();
  await expect(page.getByRole('heading', { name: 'Explainable risk' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Risk' })).toHaveAttribute('aria-current', 'page');
  await expect(page.getByText(/v1\.0\.0/).first()).toBeVisible({ timeout: 30_000 });

  await openPage(page, 'Overview', 'overview');
  await expect(page.getByText('Backend connected')).toBeVisible();
});
