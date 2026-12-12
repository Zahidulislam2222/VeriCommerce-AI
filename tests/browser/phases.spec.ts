import { test, expect } from '@playwright/test';
import type { Page, Route } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import fixture from '../../src/data/demo.json' with { type: 'json' };
import registry from '../../backend/data/model_registry.json' with { type: 'json' };

test.setTimeout(90000);

// Contract fixtures exercise UI boundaries only. Real PostgreSQL/provider flows
// remain separate integration gates and are never inferred from these responses.
function account(tenant = 'tenant-a', capabilities = ['read', 'edit', 'approve', 'manage_members', 'shopify']) {
  return { authenticated: true, user: { id: 'account-a', email: 'owner@example.test' }, memberships: [{ tenant_id: 'tenant-a', name: 'First workspace', role: 'owner' }, { tenant_id: 'tenant-b', name: 'Second workspace', role: 'viewer' }], active_tenant_id: tenant, capabilities };
}
async function mock(page: Page, authenticated = true) {
  let identity = authenticated ? account() : { authenticated: false, memberships: [], capabilities: ['read', 'edit', 'approve'] };
  const calls: { path: string; method: string; body: unknown }[] = [];
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname.replace('/api', '');
    const body: unknown = request.postDataJSON();
    calls.push({ path, method: request.method(), body });
    let data: unknown;
    if (path === '/session') data = { tenant_id: identity.authenticated && 'active_tenant_id' in identity ? identity.active_tenant_id : 'demo' };
    else if (path === '/auth/me') data = identity;
    else if (path === '/auth/verify') data = { status: 'verified' };
    else if (path === '/auth/tenant/select') { identity = account('tenant-b', ['read']); data = identity; }
    else if (path === '/auth/logout') { identity = { authenticated: false, memberships: [], capabilities: ['read', 'edit', 'approve'] }; data = identity; }
    else if (path === '/capabilities') data = { uploads: { max_bytes: 64, media_types: ['text/csv', 'image/png'], csv_columns: ['product_id', 'passage'] }, retrieval: { methods: ['keyword', 'dense', 'hybrid', 'rerank'], context_max_chars: 4000 }, benchmark: { review_status: 'pending' } };
    else if (path === '/overview') data = { products: 3, sources: 4, passages: 8, drafts: 0, approved_drafts: 0, queued_jobs: 0, retrieval: { status: 'dense_available', method: 'hybrid_rrf', model: null, revision: null } };
    else if (path === '/products') data = { products: identity.authenticated && 'active_tenant_id' in identity && identity.active_tenant_id === 'tenant-b' ? [] : fixture.products };
    else if (path === '/sources') data = { sources: fixture.sources };
    else if (path === '/drafts') data = { drafts: [] };
    else if (path === '/audit') data = { events: [] };
    else if (path === '/evaluations') data = { evaluations: [] };
    else if (path === '/graph') data = { nodes: [], edges: [], impact: { stale_drafts: 0, current_source_revisions: 0 } };
    else if (path === '/shopify') data = { configured: false, connection: null, syncs: [], webhooks: { total: 0, latest: null } };
    else if (path === '/jobs') data = { jobs: [{ id: 'job-a', kind: 'upload', status: 'dead_letter', error: 'Parser limit exceeded' }] };
    else if (path === '/context') data = { method: 'dense', available: false, results: [], context: { selected: [], excluded: [{ passage_id: 'passage-a', reason: 'method unavailable' }], budget_chars: 4000, used_chars: 0, snapshot_hash: 'snapshot-a', authority: 'current tenant sources' }, retrieval: { status: 'unavailable' } };
    else if (path === '/benchmark-dataset') data = { version: 'test-corpus', hash: 'a'.repeat(64), review_status: 'pending', license: 'original synthetic fixtures', products: [], questions: [{ id: 'question-a', product_id: 'forma', split: 'test', query: 'Which source proves battery life?', expected_source_id: 'forma-manual', expected_abstain: false, reviewed: false }], images: [], reviews: [] };
    else if (path === '/benchmark-reviews') data = { review: { id: 'review-a' } };
    else if (path === '/model-registry') data = { ...registry, production: { retrieval: 'hybrid', embedding_model: 'BAAI/bge-small-en-v1.5', answering: 'extractive, evidence-cited' } };
    else if (path.startsWith('/intelligence/')) data = { product_id: path.split('/').pop(), contradictions: [], blocked_claims: [], relations: [], image_reviews: [], drafts: [], json_ld: { available: false, document: null, blocked: ['Missing evidence for price'], provenance: {} } };
    else { await route.fulfill({ status: 503, contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ detail: 'Test service unavailable' }) }); return; }
    await route.fulfill({ status: 200, contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify(data) });
  });
  return calls;
}
async function open(page: Page, view: string) { await page.goto(`/engine#${view}`); await expect(page.locator('.core-loading')).toHaveCount(0); await expect(page.locator('.core-alert')).toHaveCount(0); await expect(page.locator('#core-main')).toHaveAttribute('aria-busy', 'false'); }

test('contract UI clears tenant data and disables forbidden writes', async ({ page }) => {
  const calls = await mock(page);
  await open(page, 'account');
  await page.getByLabel('Active workspace').selectOption('tenant-b');
  await expect(page.getByLabel('Active workspace')).toHaveValue('tenant-b');
  await page.goto('/engine#drafts');
  await expect(page.getByRole('button', { name: 'Forma One', exact: true })).toHaveCount(0);
  await page.goto('/engine#import');
  await expect(page.getByRole('button', { name: 'Upload and process', exact: true })).toBeDisabled();
  expect(calls.filter((call) => call.path === '/auth/tenant/select')).toHaveLength(1);
  expect(await page.evaluate(() => Object.keys(localStorage).filter((key) => /auth|password|token|account/i.test(key)))).toEqual([]);
});

test('contract UI rejects oversized uploads before reading or sending content', async ({ page }) => {
  const calls = await mock(page);
  await open(page, 'import');
  await page.getByLabel('Catalog or source file').setInputFiles({ name: 'catalog.csv', mimeType: 'text/csv', buffer: Buffer.alloc(65, 'a') });
  await page.getByLabel('Related product').selectOption(fixture.products[0].id);
  await page.getByLabel('Stable source ID').fill('test-source');
  await page.getByLabel('Source revision', { exact: true }).fill('v1');
  await page.getByRole('button', { name: 'Upload and process', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('exceeds');
  expect(calls.filter((call) => call.path === '/uploads' && call.method === 'POST')).toHaveLength(0);
});

test('contract UI shows unavailable retrieval and unconfigured Shopify honestly', async ({ page }) => {
  await mock(page);
  await open(page, 'compare');
  await page.getByRole('textbox', { name: 'Question or constraints', exact: true }).fill('Battery life');
  await page.getByLabel('Retrieval method').selectOption('dense');
  await page.getByRole('button', { name: 'Inspect context', exact: true }).click();
  await expect(page.getByText('This method is unavailable.', { exact: false })).toBeVisible();
  await expect(page.getByText('snapshot-a', { exact: false })).toBeVisible();
  await page.goto('/engine#connections');
  await page.getByRole('button', { name: 'Refresh records', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Connect read-only store', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Synchronize catalog', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Retire imported evidence', exact: true })).toBeDisabled();
});

test('contract human-review UI requires inspected IDs, notes and explicit confirmation', async ({ page }) => {
  const calls = await mock(page);
  await open(page, 'lab');
  await page.getByRole('button', { name: 'Inspect the review dataset', exact: true }).click();
  const submit = page.getByRole('button', { name: 'Record human review', exact: true });
  await expect(submit).toBeDisabled();
  await page.getByText('Question labels (1)', { exact: true }).click();
  await page.getByRole('checkbox', { name: 'Which source proves battery life?', exact: false }).check();
  await page.getByLabel('Review notes and corrections').fill('Reviewed against source; label needs human source verification.');
  await expect(submit).toBeDisabled();
  await page.getByRole('checkbox', { name: 'I inspected every selected', exact: false }).check();
  await submit.click();
  await expect(page.getByRole('status').filter({ hasText: 'Human review record saved.' })).toBeVisible();
  expect(calls.find((call) => call.path === '/benchmark-reviews')?.body).toMatchObject({ question_ids: ['question-a'], image_ids: [], decision: 'needs_changes' });
});

test('contract phase views remain accessible and wrap at desktop and mobile widths', async ({ page }, testInfo) => {
  await mock(page);
  for (const view of ['account', 'connections', 'compare', 'review', 'import', 'activity', 'lab', 'evidence']) {
    await open(page, view);
    if (view === 'review') { await page.getByLabel('Product to inspect').selectOption(fixture.products[0].id); await page.getByRole('button', { name: 'Inspect current evidence', exact: true }).click(); }
    const violations = (await new AxeBuilder({ page }).analyze()).violations.filter((item) => ['critical', 'serious'].includes(item.impact || ''));
    expect(violations, view).toEqual([]);
    for (const width of [360, 375, 768, 1440]) { await page.setViewportSize({ width, height: 900 }); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${view} @ ${width}`).toBe(true); }
  }
  await page.setViewportSize(testInfo.project.use.viewport!);
  await page.goto('/engine#compare');
  await page.getByRole('textbox', { name: 'Question or constraints', exact: true }).fill('Battery life');
  await page.getByRole('button', { name: 'Inspect context', exact: true }).click();
  await page.locator('.core-title h1').focus();
  await page.evaluate(() => scrollTo(0, 0));
  await page.screenshot({ path: `memory/screenshots/phase-contract-${testInfo.project.name}.png`, fullPage: true });
});

test('contract accounts without a membership can create or select a workspace', async ({ page }) => {
  const calls = await mock(page);
  await page.route('**/api/auth/me', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ authenticated: true, user: { id: 'orphan', email: 'orphan@example.test' }, active_tenant_id: 'revoked-membership', memberships: [], capabilities: [] }) }));
  await open(page, 'account');
  await expect(page.getByRole('button', { name: 'Create workspace', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Sign out', exact: true })).toBeVisible();
  expect(calls.filter((call) => call.path === '/overview')).toHaveLength(0);
});

test('contract connector rejects an authorization URL outside the permitted Shopify host', async ({ page }) => {
  await mock(page);
  await page.route('**/api/shopify', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ configured: true, connection: null, syncs: [], webhooks: { total: 0, latest: null } }) }));
  await page.route('**/api/shopify/connect', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ authorization_url: 'https://merchant.myshopify.com.evil.example/admin/oauth/authorize' }) }));
  await open(page, 'connections');
  await page.getByRole('button', { name: 'Refresh records', exact: true }).click();
  await page.getByLabel('Shop domain').fill('merchant.myshopify.com');
  await page.getByRole('button', { name: 'Connect read-only store', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('invalid authorization destination');
  await expect(page).toHaveURL(/\/engine#connections$/);
});


test('contract expired account cookie is cleared once and login controls recover', async ({ page }) => {
  await mock(page, false);
  let expired = true;
  let revoked = 0;
  await page.route('**/api/auth/me', (route) => route.fulfill({ status: expired ? 401 : 200, contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify(expired ? { detail: 'Account session expired' } : { authenticated: false, memberships: [], capabilities: ['read', 'edit', 'approve'] }) }));
  await page.route('**/api/auth/logout', (route) => { expired = false; revoked++; return route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: '{}' }); });
  await open(page, 'account');
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
  expect(revoked).toBe(1);
});

test('contract delayed intelligence cannot be reviewed under a different product', async ({ page }) => {
  await mock(page);
  let release: () => void = () => undefined;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  await page.route('**/api/intelligence/**', async (route) => {
    await pending;
    await route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ product_id: fixture.products[0].id, contradictions: [], blocked_claims: [], relations: [], image_reviews: [], drafts: [], json_ld: { available: false, document: null, blocked: ['First product only'], provenance: {} } }) });
  });
  await open(page, 'review');
  const selection = page.getByLabel('Product to inspect');
  await selection.selectOption(fixture.products[0].id);
  await page.getByRole('button', { name: 'Inspect current evidence', exact: true }).click();
  await expect(selection).toBeDisabled();
  release();
  await expect(page.locator('#core-main')).toHaveAttribute('aria-busy', 'false');
  await expect(page.getByText('First product only', { exact: false })).toBeVisible();
  await selection.selectOption(fixture.products[1].id);
  await expect(page.getByText('First product only', { exact: false })).toHaveCount(0);
  await page.getByRole('button', { name: 'Inspect current evidence', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('different product');
  await expect(page.getByText('First product only', { exact: false })).toHaveCount(0);
});

test('contract source history and retrieval controls are stable during delayed requests', async ({ page }) => {
  await mock(page);
  let releaseVersions: () => void = () => undefined;
  const versions = new Promise<void>((resolve) => { releaseVersions = resolve; });
  await page.route('**/api/sources/*/versions', async (route) => { await versions; await route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ versions: [{ revision_id: 'revision-a', metadata: { version: 'a' }, created_at: '2026-10-18T00:00:00Z', current: true, content_hash: 'abc', passages: [{ passage_id: 'a', label: 'Battery', value: '40 hours', text: 'First source only', page: '1' }] }] }) }); });
  await open(page, 'evidence');
  const source = page.getByLabel('Source', { exact: false }).first();
  await source.selectOption(fixture.sources[0].id);
  await page.getByRole('button', { name: 'Inspect source history', exact: true }).click();
  await expect(source).toBeDisabled();
  releaseVersions();
  await expect(page.locator('#core-main')).toHaveAttribute('aria-busy', 'false');
  await source.selectOption(fixture.sources[1].id);
  await expect(page.getByText('First source only', { exact: false })).toHaveCount(0);

  let releaseContext: () => void = () => undefined;
  const context = new Promise<void>((resolve) => { releaseContext = resolve; });
  await page.route('**/api/context', async (route) => { await context; await route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ method: 'keyword', available: true, results: [], context: { selected: [], excluded: [], budget_chars: 4000, used_chars: 0, snapshot_hash: 'current', authority: 'current tenant' }, retrieval: {} }) }); });
  await page.goto('/engine#compare');
  const query = page.getByRole('textbox', { name: 'Question or constraints', exact: true });
  await query.fill('Battery life');
  await page.getByRole('button', { name: 'Inspect context', exact: true }).click();
  await expect(query).toBeDisabled();
  await expect(page.getByLabel('Retrieval method')).toBeDisabled();
  await expect(page.getByLabel('First product')).toBeDisabled();
  releaseContext();
  await expect(query).toBeEnabled();
});

test('contract viewer cannot run legacy or expanded evaluations', async ({ page }) => {
  await mock(page);
  await page.route('**/api/auth/me', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify(account('tenant-a', ['read'])) }));
  await open(page, 'lab');
  await expect(page.getByRole('button', { name: 'Run measured checks', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Run benchmark', exact: true })).toBeDisabled();
});

test('contract cross-tab cursor change retries reads with the verified workspace scope', async ({ page }) => {
  const calls = await mock(page);
  let cursor = 'tenant-a';
  await page.route('**/api/auth/me', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify(account(cursor)) }));
  await page.route('**/api/session', (route) => { cursor = 'tenant-b'; return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ tenant_id: cursor }) }); });
  await open(page, 'account');
  await expect(page.getByLabel('Active workspace')).toHaveValue('tenant-b');
  expect(calls.filter((call) => call.path === '/products')).toHaveLength(1);
});

test('contract observed authorization loss clears private panel data and old role controls', async ({ page }) => {
  await mock(page);
  let revoked = false;
  await page.route('**/api/auth/me', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify(account('tenant-a', revoked ? ['read'] : ['read', 'edit', 'approve', 'manage_members', 'shopify'])) }));
  await page.route('**/api/context', (route) => { revoked = true; return route.fulfill({ status: 403, contentType: 'application/json', body: JSON.stringify({ detail: 'Workspace membership changed' }) }); });
  await open(page, 'compare');
  await page.getByRole('textbox', { name: 'Question or constraints', exact: true }).fill('Private previous query');
  await page.getByRole('button', { name: 'Inspect context', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Workspace membership changed');
  await expect(page.getByRole('textbox', { name: 'Question or constraints', exact: true })).toHaveValue('');
  await page.goto('/engine#lab');
  await expect(page.getByRole('button', { name: 'Run measured checks', exact: true })).toBeDisabled();
});

test('contract functional corpus images open actual facts without leaving the evaluation route', async ({ page }) => {
  await mock(page);
  const product = fixture.products[0];
  await page.route('**/api/benchmark-dataset', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ version: 'purpose-test', hash: 'a'.repeat(64), review_status: 'agent_reviewed', agent_review_status: 'agent_reviewed', human_review_status: 'pending', license: 'original fixtures', products: [{ id: product.id, name: product.name, family: 'Forma', split: 'test' }], catalog: { products: [product], sources: [] }, questions: [], images: [{ id: 'decorative-image', product_id: product.id, path: '/images/hero-headphones.webp', purpose: 'decorative', expected_alt: '', usage_context: 'Decorative separator beside the named product.', function: '', destination: '', reviewed: false }, { id: 'functional-image', product_id: product.id, path: '/images/hero-headphones.webp', purpose: 'functional', expected_alt: 'Open Forma One source facts', usage_context: 'Link to the product source facts.', function: 'Open Forma One source facts', destination: `#benchmark-product-${product.id}`, reviewed: false }], reviews: [] }) }));
  await open(page, 'lab');
  await page.getByRole('button', { name: 'Inspect the review dataset', exact: true }).click();
  await page.getByText('Image labels and purpose (2)', { exact: true }).click();
  await expect(page.locator('article').filter({ hasText: 'decorative-image' }).locator('img')).toHaveAttribute('alt', '');
  await page.getByRole('link', { name: 'Open Forma One source facts', exact: true }).click();
  await expect(page).toHaveURL(/#lab$/);
  await expect(page.locator(`#benchmark-product-${product.id}`)).toBeVisible();
  await expect(page.locator(`#benchmark-product-${product.id}`)).toBeFocused();
  await expect(page.locator(`#benchmark-product-${product.id}`)).toContainText('40 hours');
  await expect(page.getByText('Human review state: pending', { exact: false })).toBeVisible();
});

test('contract anonymous capacity exhaustion preserves account access without fake catalog data', async ({ page }) => {
  const calls = await mock(page, false);
  await page.route('**/api/session', (route) => route.fulfill({ status: 429, contentType: 'application/json', body: JSON.stringify({ detail: 'Temporary workspace capacity reached' }) }));
  await open(page, 'account');
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'New here? Switch to creating an account', exact: true })).toBeVisible();
  await expect(page.getByText('Temporary workspace capacity reached', { exact: true })).toBeVisible();
  expect(calls.filter((call) => ['/products', '/sources', '/overview'].includes(call.path))).toHaveLength(0);
});

test('contract leaving during file reading prevents a write to a cleared workspace', async ({ page }) => {
  await page.addInitScript(() => {
    const NativeReader = window.FileReader;
    window.FileReader = class extends NativeReader {
      override readAsDataURL(blob: Blob) {
        Reflect.set(window, 'releasePhaseFile', () => { this.addEventListener('loadend', () => Reflect.set(window, 'phaseFileFinished', true), { once: true }); super.readAsDataURL(blob); });
      }
    };
  });
  const calls = await mock(page);
  await open(page, 'import');
  await page.getByLabel('Catalog or source file').setInputFiles({ name: 'catalog.csv', mimeType: 'text/csv', buffer: Buffer.from('name\npermitted\n') });
  await page.getByLabel('Stable source ID').fill('delayed-source');
  await page.getByLabel('Source revision', { exact: true }).fill('1');
  await page.getByRole('button', { name: 'Upload and process', exact: true }).click();
  await expect(page.locator('#core-main')).toHaveAttribute('aria-busy', 'true');
  await page.locator('.core-brand:visible, .core-mobile-home:visible').click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Real evidence.');
  await page.evaluate(() => Reflect.get(window, 'releasePhaseFile')());
  await expect.poll(() => page.evaluate(() => Reflect.get(window, 'phaseFileFinished'))).toBe(true);
  expect(calls.filter((call) => call.path === '/uploads' && call.method === 'POST')).toHaveLength(0);
});

test('contract a late OAuth response cannot redirect after leaving its workspace', async ({ page }) => {
  await mock(page);
  let release: () => void = () => undefined;
  const pending = new Promise<void>((resolve) => { release = resolve; });
  let externalRequests = 0;
  await page.route('https://**/*', (route) => { externalRequests++; return route.abort(); });
  await page.route('**/api/shopify', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ configured: true, connection: null, syncs: [], webhooks: { total: 0, latest: null } }) }));
  await page.route('**/api/shopify/connect', async (route) => { await pending; await route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ authorization_url: 'https://merchant.myshopify.com/admin/oauth/authorize' }) }); });
  await open(page, 'connections');
  await page.getByLabel('Shop domain').fill('merchant.myshopify.com');
  await page.getByRole('button', { name: 'Connect read-only store', exact: true }).click();
  await page.locator('.core-brand:visible, .core-mobile-home:visible').click();
  const response = page.waitForResponse((item) => item.url().endsWith('/api/shopify/connect'));
  release();
  await response;
  await page.evaluate(() => new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve()))));
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Real evidence.');
  expect(externalRequests).toBe(0);
});

test('a write retried after a lost response reuses its idempotency key', async ({ page }) => {
  await mock(page);
  const keys: string[] = [];
  await page.route('**/api/evaluations', async (route) => {
    if (route.request().method() !== 'POST') { await route.fallback(); return; }
    keys.push(route.request().headers()['idempotency-key'] ?? '');
    if (keys.length === 1) { await route.abort('connectionfailed'); return; }
    await route.fulfill({ status: 200, contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: '{}' });
  });
  await open(page, 'lab');
  const run = page.getByRole('button', { name: 'Run measured checks' });
  await run.click();
  await expect(page.getByText('The evidence service is unavailable.').first()).toBeVisible();
  await run.click();
  await expect.poll(() => keys.length).toBe(2);
  await expect(run).toBeEnabled();
  await run.click();
  await expect.poll(() => keys.length).toBe(3);
  expect(keys[0]).toMatch(/^[0-9a-f-]{36}$/);
  expect(keys[1]).toBe(keys[0]);
  expect(keys[2]).not.toBe(keys[0]);
});

test('a write retried after a gateway timeout reuses its idempotency key', async ({ page }) => {
  await mock(page);
  const keys: string[] = [];
  await page.route('**/api/evaluations', async (route) => {
    if (route.request().method() !== 'POST') { await route.fallback(); return; }
    keys.push(route.request().headers()['idempotency-key'] ?? '');
    const status = keys.length === 1 ? 504 : 200;
    await route.fulfill({ status, contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: status === 200 ? '{}' : '{"detail":"Gateway timeout"}' });
  });
  await open(page, 'lab');
  const run = page.getByRole('button', { name: 'Run measured checks' });
  await run.click();
  await expect.poll(() => keys.length).toBe(1);
  await expect(run).toBeEnabled();
  await run.click();
  await expect.poll(() => keys.length).toBe(2);
  expect(keys[1]).toBe(keys[0]);
});

test('contract recovery codes stay on screen after activation until the user saves them', async ({ page }) => {
  const calls = await mock(page);
  const codes = Array.from({ length: 10 }, (_, index) => `abcd${index}-efgh${index}`.replace(/[01]/g, '2'));
  await page.route('**/api/auth/mfa/enroll', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ secret: 'JBSWY3DPEHPK3PXP', uri: 'otpauth://totp/test' }) }));
  await page.route('**/api/auth/mfa/activate', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...account(), recovery_codes: codes }) }));
  await open(page, 'account');
  const security = page.locator('section', { has: page.getByRole('heading', { name: 'Sign-in security' }) });
  // The card also holds the delete-account password field; the enrolment field comes first.
  await security.getByLabel('Current password').first().fill('not-a-real-password');
  await security.getByRole('button', { name: 'Turn on two-step verification' }).click();
  await security.getByLabel('6-digit code').fill('123456');
  await security.getByRole('button', { name: 'Turn on', exact: true }).click();
  const list = page.getByRole('list', { name: 'Recovery codes' });
  await expect(list.getByRole('listitem')).toHaveCount(10);
  await expect(list).toContainText(codes[9]);
  // Identity was refreshed after activation, and the codes survive a view switch.
  expect(calls.filter((call) => call.path === '/auth/me').length).toBeGreaterThan(1);
  await page.goto('/engine#overview');
  await page.goto('/engine#account');
  await expect(list.getByRole('listitem')).toHaveCount(10);
  await page.getByRole('button', { name: 'I have saved them' }).click();
  await expect(list).toHaveCount(0);
});

test('contract cancelling an invitation carries the selected workspace scope', async ({ page }) => {
  await mock(page);
  const scopes: string[] = [];
  const listing = { members: [{ account_id: 'account-a', email: 'owner@example.test', role: 'owner' }], invitations: [{ email: 'invitee@example.test', role: 'viewer', created_at: '2026-12-10T00:00:00Z' }] };
  await page.route('**/api/auth/members', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify(listing) }));
  await page.route('**/api/auth/invitations', (route) => { scopes.push(route.request().headers()['x-workspace-id'] || ''); return route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ ...listing, invitations: [] }) }); });
  await open(page, 'account');
  const members = page.locator('section', { has: page.getByRole('heading', { name: 'Workspace members' }) });
  await members.getByRole('button', { name: 'Refresh records' }).click();
  await expect(members.getByText('invitee@example.test')).toBeVisible();
  await members.getByRole('button', { name: 'Cancel invitation' }).click();
  await expect(members.getByText('invitee@example.test')).toHaveCount(0);
  expect(scopes).toEqual(['tenant-a']);
});

test('contract a mistyped activation code keeps the pending enrolment', async ({ page }) => {
  await mock(page);
  let attempts = 0;
  await page.route('**/api/auth/mfa/enroll', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ secret: 'JBSWY3DPEHPK3PXP', uri: 'otpauth://totp/test' }) }));
  await page.route('**/api/auth/mfa/activate', (route) => { attempts++; return attempts === 1
    ? route.fulfill({ status: 400, contentType: 'application/json', body: JSON.stringify({ detail: 'That code did not match; check the time on your device and retry' }) })
    : route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...account(), recovery_codes: Array.from({ length: 10 }, (_, i) => `abcd${i + 2}-efgh${i + 2}`) }) }); });
  await open(page, 'account');
  const security = page.locator('section', { has: page.getByRole('heading', { name: 'Sign-in security' }) });
  await security.getByLabel('Current password').first().fill('not-a-real-password');
  await security.getByRole('button', { name: 'Turn on two-step verification' }).click();
  await security.getByLabel('6-digit code').fill('000000');
  await security.getByRole('button', { name: 'Turn on', exact: true }).click();
  await expect(page.getByText('That code did not match')).toBeVisible();
  await expect(security.getByText('JBSW Y3DP EHPK 3PXP')).toBeVisible();
  await security.getByLabel('6-digit code').fill('123456');
  await security.getByRole('button', { name: 'Turn on', exact: true }).click();
  await expect(page.getByRole('list', { name: 'Recovery codes' }).getByRole('listitem')).toHaveCount(10);
});

test('contract new recovery codes replace lost ones after a current code', async ({ page }) => {
  await mock(page);
  const fresh = Array.from({ length: 10 }, (_, i) => `mnpq${i + 2}-rstu${i + 2}`);
  await page.route('**/api/auth/me', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ ...account(), mfa: { enabled: true, recent: true } }) }));
  await page.route('**/api/auth/mfa/recovery-codes', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ recovery_codes: fresh }) }));
  await open(page, 'account');
  const security = page.locator('section', { has: page.getByRole('heading', { name: 'Sign-in security' }) });
  await security.getByText('New recovery codes').first().click();
  await security.getByLabel('Six-digit code or a recovery code').first().fill('123456');
  await security.getByRole('button', { name: 'New recovery codes' }).click();
  await expect(page.getByRole('list', { name: 'Recovery codes' })).toContainText(fresh[0]);
});

test('contract signing out removes one-time recovery codes from the page', async ({ page }) => {
  await mock(page);
  await page.route('**/api/auth/mfa/enroll', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ secret: 'JBSWY3DPEHPK3PXP', uri: 'otpauth://totp/test' }) }));
  await page.route('**/api/auth/mfa/activate', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ ...account(), recovery_codes: Array.from({ length: 10 }, (_, i) => `vwxy${i + 2}-zabc${i + 2}`) }) }));
  await open(page, 'account');
  const security = page.locator('section', { has: page.getByRole('heading', { name: 'Sign-in security' }) });
  await security.getByLabel('Current password').first().fill('not-a-real-password');
  await security.getByRole('button', { name: 'Turn on two-step verification' }).click();
  await security.getByLabel('6-digit code').fill('123456');
  await security.getByRole('button', { name: 'Turn on', exact: true }).click();
  const list = page.getByRole('list', { name: 'Recovery codes' });
  await expect(list.getByRole('listitem')).toHaveCount(10);
  await page.getByRole('button', { name: 'Sign out', exact: true }).first().click();
  await expect(list).toHaveCount(0);
  await expect(page.getByText('vwxy2-zabc2')).toHaveCount(0);
});

test('contract publishing shows the exact change, confirms its binding and reports conflicts', async ({ page }) => {
  await mock(page);
  const workspace = (route: Route) => ({ 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' });
  const draft = { id: 'draft-publish-1', product_id: 'shopify_777', product_name: 'Fixture lamp', text: 'Fixture lamp\nVerified description', status: 'approved', citations: [], created_at: '2026-12-11T00:00:00Z', approved_at: '2026-12-11T00:00:00Z' };
  let publications: unknown[] = [];
  let imported = false;
  const confirms: unknown[] = [];
  const base = { id: 'publication-1', draft_id: draft.id, product_id: 'shopify_777', shop: 'fixture-store.myshopify.com', remote_id: 'gid://shopify/Product/777', field: 'description', before_value: '<p>Old <b>store</b> text <a href="https://example.test/care">care guide</a></p>', target_value: '<p>Fixture lamp<br>Verified description</p><strong>Features:</strong><ul><li>Warm light</li></ul>', error: null, expires_at: new Date(Date.now() + 600000).toISOString(), created_at: '2026-12-11T00:00:00Z', confirmed_at: null, completed_at: null, reversed_at: null };
  await page.route('**/api/drafts', (route) => route.fulfill({ contentType: 'application/json', headers: workspace(route), body: JSON.stringify({ drafts: [draft] }) }));
  await page.route('**/api/publishing', (route) => route.fulfill({ contentType: 'application/json', headers: workspace(route), body: JSON.stringify({ enabled: true, paused: false, store: 'fixture-store.myshopify.com', preview_seconds: 900, target: imported ? { shop: 'fixture-store.myshopify.com', imported_at: '2026-12-11T00:00:00Z', products: 1 } : null, publications }) }));
  await page.route('**/api/publishing/import', (route) => { imported = true; return route.fulfill({ contentType: 'application/json', headers: workspace(route), body: JSON.stringify({ store: 'fixture-store.myshopify.com', products: 1 }) }); });
  await page.route('**/api/publishing/previews', (route) => route.fulfill({ status: 201, contentType: 'application/json', headers: workspace(route), body: JSON.stringify({ publication: { ...base, status: 'preview' }, binding: 'b'.repeat(64), citations: [{ passage_id: 'p1', product_id: 'shopify_777', product_name: 'Fixture lamp', source_id: 's1', source_name: 'Lamp manual', source_version: 'v2', page: '3', text: 'Verified description' }], unchanged: false }) }));
  await page.route('**/api/publishing/publication-1/confirm', (route) => { confirms.push(route.request().postDataJSON()); publications = [{ ...base, status: 'conflict', error: 'The store value changed since review; nothing was written. Reconcile it manually.' }]; return route.fulfill({ contentType: 'application/json', headers: workspace(route), body: JSON.stringify({ publication: { ...base, status: 'queued' } }) }); });
  await open(page, 'publishing');
  await page.getByRole('button', { name: 'Import the store catalog' }).click();
  await expect(page.getByText('fixture-store.myshopify.com · 1 products imported')).toBeVisible();
  await page.getByLabel('Approved draft').selectOption(draft.id);
  await page.getByRole('button', { name: 'Review the change' }).click();
  await expect(page.getByRole('heading', { name: 'Current store description' })).toBeVisible();
  await expect(page.locator('.phase-diff pre').first()).toHaveText('Old store text care guide');
  expect(await page.locator('.phase-diff pre').nth(1).textContent(), 'line and paragraph breaks stay visible in the review').toBe('Fixture lamp\nVerified description\n\nFeatures:\n\nWarm light');
  await expect(page.getByRole('alert').filter({ hasText: 'images, links or embedded content' })).toBeVisible();
  await expect(page.locator('.phase-diff a')).toHaveCount(0);
  await expect(page.locator('.phase-diff b')).toHaveCount(0);
  await expect(page.getByText('Lamp manual · v2 · 3')).toBeVisible();
  await expect(page.getByRole('timer')).toContainText('Confirm within');
  const previewScan = (await new AxeBuilder({ page }).analyze()).violations.filter((item) => ['critical', 'serious'].includes(item.impact || ''));
  expect(previewScan, 'publishing preview').toEqual([]);
  await page.getByRole('button', { name: 'Publish this exact change' }).click();
  expect(confirms).toEqual([{ binding: 'b'.repeat(64) }]);
  await expect(page.getByRole('alert').filter({ hasText: 'store value changed' })).toBeVisible();
  await expect(page.getByText('Stopped: store changed')).toBeVisible();
  const resultScan = (await new AxeBuilder({ page }).analyze()).violations.filter((item) => ['critical', 'serious'].includes(item.impact || ''));
  expect(resultScan, 'publishing conflict result').toEqual([]);
});

test('contract publishing is closed to temporary browser workspaces', async ({ page }) => {
  await mock(page, false);
  await open(page, 'publishing');
  await expect(page.getByText('Temporary browser workspaces cannot write to a store.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Import the store catalog' })).toHaveCount(0);
});

test('contract model lab shows base against candidate, the card and an unpromoted state', async ({ page }) => {
  await mock(page);
  const experiment = { id: 'probe-embedding', kind: 'embedding', title: 'Retrieval model fine-tuned with hard negatives', base: { repository: 'BAAI/bge-small-en-v1.5', revision: 'a'.repeat(40), licence: 'mit' }, dataset: registry.datasets[0].id, seed: 1, configuration: {}, train_seconds: 600, environment: { cuda: false }, evaluation_split: 'retrieval-test (held-out families)', base_metrics: { recall_at_1: 0.5, mrr_at_10: 0.6 }, candidate_metrics: { recall_at_1: 0.4, mrr_at_10: 0.55 }, artifact_files: [{ path: 'model.safetensors', sha256: 'c'.repeat(64) }], promotion: 'unpromoted', promotion_reason: 'Does not beat base without a regression; kept as a recorded result.', card: { intended_use: 'Candidate retrieval model, not used unless promoted.', data: 'Generated training families.', limits: ['Templated English only.'] } };
  await page.route('**/api/model-registry', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ ...registry, datasets: [{ ...registry.datasets[0], leakage: { decisions_families_in_several_splits: 0 }, template_overlap: { decisions_test_templates: 44, decisions_test_templates_also_in_train: 44 } }], experiments: [experiment, { ...experiment, id: 'probe-ranking', kind: 'ranking', title: 'Simple versus learned product ranking', seed: null, train_seconds: null }], not_run: ['Preference-tuned decision adapter'], production: { retrieval: 'hybrid', embedding_model: 'BAAI/bge-small-en-v1.5', answering: 'extractive, evidence-cited' } }) }));
  await open(page, 'lab');
  const lab = page.getByRole('region', { name: 'Model lab' });
  await expect(lab).toBeVisible();
  await expect(lab.getByText('Not promoted').first()).toBeVisible();
  const row = lab.getByRole('row', { name: /mrr at 10/ }).first();
  await expect(row.getByRole('cell')).toHaveText(['0.6', '0.55']);
  await expect(lab.getByText(/no product family or passage appears in two splits/)).toBeVisible();
  await expect(lab.getByText(/shared by the standard test and training: 44 of 44 templates/)).toBeVisible();
  await expect(lab.getByText(/evaluation only, nothing trained/)).toBeVisible();
  await expect(lab.getByRole('heading', { name: 'Not run yet' })).toBeVisible();
  await expect(lab.getByText('Preference-tuned decision adapter')).toBeVisible();
  await lab.getByText('Model card').first().click();
  await expect(lab.getByText('Templated English only.').first()).toBeVisible();
  const results = await new AxeBuilder({ page }).include('[aria-labelledby="model-lab-title"]').analyze();
  expect(results.violations).toEqual([]);
});

test('contract recommendations show cited reasons, constraints and the disabled state', async ({ page }) => {
  await mock(page);
  let enabled = false;
  const bodies: unknown[] = [];
  await page.route('**/api/recommendations', (route) => {
    bodies.push(route.request().postDataJSON());
    const headers = { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' };
    if (!enabled) return route.fulfill({ status: 503, contentType: 'application/json', headers, body: JSON.stringify({ detail: 'Recommendations are not enabled on this server' }) });
    return route.fulfill({ contentType: 'application/json', headers, body: JSON.stringify({ method: 'keyword', dense_available: false, diversity: 0.7, considered: 3, excluded: { category: 0, required_terms: 1, excluded: 0, no_matching_evidence: 1 }, results: [{ product_id: 'forma-one', name: 'Forma One', category: 'Audio', relevance: 0.67, mmr: 0.47, parts: { lexical: 0.67, dense: 0 }, constraints: { bluetooth: true }, explanation: [{ passage_id: 'p1', product_id: 'forma-one', product_name: 'Forma One', source_id: 'forma-spec', source_name: 'Forma spec sheet', source_version: 'v2', page: '1', text: 'Connectivity: Bluetooth 5.3', matched_terms: ['bluetooth'] }] }] }) });
  });
  await open(page, 'recommend');
  const panel = page.getByRole('region', { name: 'Evidence-ranked recommendations' });
  await panel.getByLabel('What is the shopper looking for?').fill('wireless bluetooth listening');
  await panel.getByRole('button', { name: 'Recommend', exact: true }).click();
  await expect(panel.getByText('Recommendations are not enabled on this server.')).toBeVisible();
  enabled = true;
  await panel.getByLabel('Must mention').fill('bluetooth');
  await panel.getByRole('button', { name: 'Recommend', exact: true }).click();
  await expect(panel.getByRole('heading', { name: 'Forma One' })).toBeVisible();
  await expect(panel.getByText('Connectivity: Bluetooth 5.3')).toBeVisible();
  await expect(panel.getByText(/missing a required term 1/)).toBeVisible();
  expect(bodies.at(-1)).toMatchObject({ query: 'wireless bluetooth listening', required_terms: ['bluetooth'], category: null });
  const results = await new AxeBuilder({ page }).include('[aria-labelledby="recommendations-title"]').analyze();
  expect(results.violations).toEqual([]);
});

test('contract recommendations work from the keyboard alone', async ({ page }) => {
  await mock(page);
  await page.route('**/api/recommendations', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify({ method: 'keyword', dense_available: false, diversity: 0.7, considered: 3, excluded: { category: 0, required_terms: 0, excluded: 0, no_matching_evidence: 2 }, results: [{ product_id: 'arc-light', name: 'Arc Light', category: 'Objects', relevance: 0.5, mmr: 0.35, parts: { lexical: 0.5, dense: 0 }, constraints: {}, explanation: [{ passage_id: 'p9', product_id: 'arc-light', product_name: 'Arc Light', source_id: 'arc-spec', source_name: 'Arc spec', source_version: 'v1', page: '', text: 'Material: Brushed aluminum', matched_terms: ['aluminum'] }] }] }) }));
  await open(page, 'recommend');
  const query = page.getByLabel('What is the shopper looking for?');
  await query.focus();
  await page.keyboard.type('brushed aluminum');
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Category')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Must mention')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Recommend', exact: true })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Arc Light' })).toBeVisible();
  await expect(page.getByRole('status').filter({ hasText: 'products ranked' })).toBeVisible();
});

test('contract model lab tables and card are reachable by keyboard', async ({ page }) => {
  await mock(page);
  await open(page, 'lab');
  const lab = page.getByRole('region', { name: 'Model lab' });
  await expect(lab).toBeVisible();
  const splits = lab.getByRole('region', { name: 'Dataset splits' });
  await splits.focus();
  await expect(splits).toBeFocused();
});

test('contract readable text meets the design minimum and draft buttons name their product', async ({ page }) => {
  await mock(page);
  // Text inside aria-hidden illustrations is decorative; everything else must be at least --text-min (12px).
  const small = () => page.evaluate(() => {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const found = new Set<string>();
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const element = node.parentElement;
      if (!node.textContent?.trim() || !element || !element.getClientRects().length) continue;
      const style = getComputedStyle(element);
      if (style.visibility === 'hidden' || element.closest('[aria-hidden="true"]')) continue;
      if (parseFloat(style.fontSize) < 12) found.add(`${style.fontSize} ${element.className || element.tagName}`);
    }
    return [...found];
  });
  const publicPages = ['/', '/platform', '/pricing', '/about', '/contact', '/docs', '/changelog', '/security', '/legal', '/privacy',
    '/terms', '/cookies', '/accessibility', '/legal/us', '/legal/eu'];
  for (const path of publicPages) {
    await page.goto(path);
    await expect(page.locator('main h1')).toBeVisible();
    expect(await small(), path).toEqual([]);
  }
  // The sample workspace has its own stylesheet rules; it must also fit a 320px screen with the larger text.
  const original = page.viewportSize()!;
  for (const view of ['overview', 'catalog', 'evidence', 'drafts', 'lab']) {
    await page.goto(`/workspace#${view}`);
    await expect(page.locator('.workspace-header')).toBeVisible();
    expect(await small(), `/workspace#${view}`).toEqual([]);
    await page.setViewportSize({ width: 320, height: 800 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `/workspace#${view} at 320`).toBe(true);
    await page.setViewportSize(original);
  }
  for (const view of ['overview', 'ask', 'evidence', 'drafts', 'import', 'lab', 'activity', 'compare', 'review', 'connections', 'recommend', 'publishing', 'account']) {
    await open(page, view);
    expect(await small(), view).toEqual([]);
  }
  await open(page, 'overview');
  for (const product of fixture.products) await expect(page.getByRole('button', { name: `Prepare draft: ${product.name}`, exact: true })).toBeVisible();
});


test('contract email links open the account view and use their token once', async ({ page }) => {
  // Escaped 2026-12-12: the confirmation link opened the overview, so the token was never sent.
  const token = 'fake_email_link_token_0123456789';
  const calls = await mock(page, false);
  await page.goto(`/engine#verify=${token}`);
  await expect(page.getByText('Email confirmed. You can sign in now.')).toBeVisible();
  expect(calls.filter((call) => call.path === '/auth/verify')).toEqual([{ path: '/auth/verify', method: 'POST', body: { token } }]);
  expect(new URL(page.url()).hash).toBe('');
  await page.goto('about:blank'); // an email link opens a fresh page, as a real click does
  await page.goto(`/engine#reset=${token}`);
  await expect(page.getByRole('heading', { name: 'Choose a new password' })).toBeVisible();
  expect(new URL(page.url()).hash).toBe('');
});

test('contract switching to account creation keeps the typed password and names the mode', async ({ page }) => {
  // Found 2026-12-12: the switch looked like a link, kept no heading and erased the password.
  await mock(page, false);
  await open(page, 'account');
  await expect(page.getByRole('heading', { name: 'Sign in to your account', exact: true })).toBeVisible();
  await page.getByLabel('Email address', { exact: true }).fill('new-person@example.test');
  await page.getByLabel('Password', { exact: true }).fill('example-password-123');
  await page.getByRole('button', { name: 'New here? Switch to creating an account', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Create a new account', exact: true })).toBeVisible();
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('example-password-123');
  await expect(page.getByRole('button', { name: 'Create account', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Already have an account? Switch to sign in', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Sign in to your account', exact: true })).toBeVisible();
});

test('contract a second-factor refusal keeps the signed-in workspace on screen', async ({ page }) => {
  // Found 2026-12-12: a 403 asking for two-step verification reloaded everything and flashed the temporary-workspace banner.
  const calls = await mock(page);
  await page.route('**/api/context', (route) => route.fulfill({ status: 403, contentType: 'application/json', headers: { 'X-MFA-Required': 'enrol' }, body: JSON.stringify({ detail: 'Turn on two-step verification to use owner actions' }) }));
  await open(page, 'compare');
  const identityChecks = calls.filter((call) => call.path === '/auth/me').length;
  await page.getByRole('textbox', { name: 'Question or constraints', exact: true }).fill('Kept question');
  await page.getByRole('button', { name: 'Inspect context', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Turn on two-step verification to use owner actions');
  await expect(page.getByRole('textbox', { name: 'Question or constraints', exact: true })).toHaveValue('Kept question');
  expect(calls.filter((call) => call.path === '/auth/me').length).toBe(identityChecks);
  await expect(page.locator('.core-banner')).not.toContainText('Temporary isolated workspace');
});

test('contract a sign-in waiting for its second factor shows the code form, not a dead end', async ({ page }) => {
  // Escaped 2026-12-12: the session route refused the pending sign-in, so the page showed only an error and no code field.
  // The /auth/me body is the backend's pending shape (account_output; asserted in tests/backend/test_gate_identity.py).
  const calls = await mock(page);
  let verified = false;
  let pendingSessionCalls = 0;
  const owner = { authenticated: true, user: { id: 'owner', email: 'owner@example.test' }, email_verified: true, mfa: { enabled: true, recent: true }, active_tenant_id: 'tenant-a', memberships: [{ tenant_id: 'tenant-a', name: 'Workspace A', role: 'owner' }], capabilities: ['read', 'edit', 'approve', 'manage_members', 'shopify'] };
  await page.route('**/api/auth/me', (route) => route.fulfill({ contentType: 'application/json', headers: { 'X-Workspace-ID': route.request().headers()['x-workspace-id'] || '' }, body: JSON.stringify(verified ? owner : { authenticated: false, mfa_pending: true, user: { email: 'owner@example.test' }, memberships: [], capabilities: [] }) }));
  await page.route('**/api/session', (route) => { if (verified) return route.fallback(); pendingSessionCalls += 1; return route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ detail: 'Enter your two-step verification code to continue' }) }); });
  await page.route('**/api/auth/mfa/verify', (route) => { verified = true; return route.fulfill({ contentType: 'application/json', body: JSON.stringify({ status: 'verified' }) }); });
  await page.goto('/engine#account');
  await expect(page.getByRole('heading', { name: 'Two-step verification', exact: true })).toBeVisible();
  expect(pendingSessionCalls).toBe(0);
  expect(calls.filter((call) => ['/products', '/sources', '/overview'].includes(call.path))).toHaveLength(0);
  await page.getByLabel(/code/i).first().fill('123456');
  await page.getByLabel(/code/i).first().press('Enter');
  await expect(page.getByRole('heading', { name: 'owner@example.test', exact: true })).toBeVisible();
  await expect(page.locator('.core-banner')).not.toContainText('Finish signing in');
});

test('contract a pending second factor points other views to the code form', async ({ page }) => {
  await mock(page);
  await page.route('**/api/auth/me', (route) => route.fulfill({ contentType: 'application/json', body: JSON.stringify({ authenticated: false, mfa_pending: true, user: { email: 'owner@example.test' }, memberships: [], capabilities: [] }) }));
  await page.route('**/api/session', (route) => route.fulfill({ status: 401, contentType: 'application/json', body: JSON.stringify({ detail: 'Enter your two-step verification code to continue' }) }));
  await page.goto('/engine#overview');
  await expect(page.getByRole('status').filter({ hasText: 'Finish signing in: enter your two-step verification code in Account & team.' })).toBeVisible();
});
