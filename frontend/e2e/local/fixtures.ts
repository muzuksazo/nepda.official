import { execFile, execFileSync, spawn, type ChildProcess } from 'node:child_process';
import { cpSync, mkdtempSync, rmSync } from 'node:fs';
import { createServer, type Server } from 'node:http';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { promisify } from 'node:util';
import { test as base, expect, type BrowserContext, type Page } from '@playwright/test';

const execFileAsync = promisify(execFile);

const PLANNER_PORT = 18791;
const BACKEND_PORT = 18086;
const FRONTEND_PORT = 15179;

const PLANNER_URL = `http://127.0.0.1:${PLANNER_PORT}`;
const BACKEND_URL = `http://127.0.0.1:${BACKEND_PORT}`;
const FRONTEND_URL = `http://127.0.0.1:${FRONTEND_PORT}`;

const SESSION_SECRET = 'napda-e2e-local-session-secret-32bytes!';
const PADDLE_WEBHOOK_SECRET = 'whsec_napda_e2e_local_test_secret';

const FRONTEND_DIR = path.resolve(import.meta.dirname, '../..');
const REPO_ROOT = path.resolve(FRONTEND_DIR, '..');
const SEED_SCRIPT = path.resolve(import.meta.dirname, 'seed_local_e2e.py');
const PYTHON_BIN = path.join(REPO_ROOT, '.venv/bin/python');

export interface LocalEnvInfo {
  backendUrl: string;
  frontendUrl: string;
  dbPath: string;
  tempRoot: string;
  userId: string;
  userToken: string;
  adminUserId: string;
  adminToken: string;
  inProgressId: string;
  completedId: string;
  validMp4: string;
  shortMp4: string;
  adminTplMp4: string;
}

function startMockPlannerServer(): Promise<Server> {
  const server = createServer((req, res) => {
    if (req.method === 'POST' && req.url === '/v1/plan') {
      let body = '';
      req.on('data', (chunk) => {
        body += chunk;
      });
      req.on('end', () => {
        let parsed: { request?: { projectId?: string } } = {};
        try {
          parsed = JSON.parse(body || '{}');
        } catch {
          parsed = {};
        }
        const pid = parsed?.request?.projectId || 'prj_e2e-A';
        const safeStem = pid.replace(/[^a-zA-Z0-9_-]/g, '_');
        const spec = {
          project_id: pid,
          output_stem: `napda_${safeStem}`,
          title: '50층 거대 도미노 물리 실험',
          mode: 'narrative_master',
          track_archetype: 'A_bgrade_reversal',
          a_genre_archetype: 'mock_documentary',
          track_a_template_id: 'a_domino_docu_3d',
          hook_window_sec: 9.88,
          framing_mode: 'full-bleed',
          disclosure: 'ai_assisted',
          source_video: 'source/pending_upload.mp4',
          source_duration: 16.6,
          allow_static_intro: true,
          product_taboo_keywords: ['스펀지', '물걸레', '물기'],
          usps: [{ title: '물기 즉시 흡수', fact_ids: ['F01'] }],
          timeline: [
            {
              id: 'hook_01',
              type: 'video',
              src_start: 0.0,
              duration: 3.3,
              framing: 'full-bleed',
              audio_owner: 'vo',
              flow_ref_prompt: '사막 위 1cm 회색 3D 도미노가 2배씩 커지며 연쇄적으로 쓰러지는 장면',
            },
            {
              id: 'hook_02',
              type: 'video',
              src_start: 3.3,
              duration: 3.3,
              framing: 'full-bleed',
              audio_owner: 'vo',
              flow_ref_prompt: '아파트 50층 높이 거대 3D 도미노 기둥이 모래먼지를 일으키며 기울어지는 장면',
            },
            {
              id: 'hook_03',
              type: 'video',
              src_start: 6.6,
              duration: 3.28,
              framing: 'full-bleed',
              audio_owner: 'vo',
              flow_ref_prompt: '거대 3D 도미노가 사막 지면에 닿으며 반경 1km 흙먼지 충격파가 퍼지는 클라이맥스',
            },
            {
              id: 'twist_gap',
              type: 'silence_gap',
              duration: 0.25,
              audio_owner: 'silence',
              framing: 'full-bleed',
            },
            {
              id: 'payoff_1',
              type: 'source',
              src_start: 0.0,
              src_end: 6.5,
              framing: 'full-bleed',
              audio_owner: 'vo',
              fact_ids: ['F01'],
            },
          ],
          captions: [
            { start: 0.1, end: 3.2, text: '1cm 도미노를 2배씩 키워\n스무 개만 세우면,' },
            { start: 3.4, end: 6.5, text: '마지막 조각은 아파트 50층\n높이가 됩니다' },
            { start: 6.7, end: 9.8, text: '지면에 닿는 순간, 반경 1km\n지반이 흔들립니다' },
            { start: 10.2, end: 16.5, text: '물기 즉시 흡수, 댓글로 링크 받기', is_cta: true },
          ],
          cta: { type: 'comment_dm', copy: '댓글로 링크 받기', fact_ids: ['F01'] },
        };
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ spec }));
      });
      return;
    }
    res.writeHead(404);
    res.end();
  });

  return new Promise((resolve) => {
    server.listen(PLANNER_PORT, '127.0.0.1', () => resolve(server));
  });
}

async function waitForHttp(url: string, timeoutMs = 45_000): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch {
      // Server still booting
    }
    await new Promise((r) => setTimeout(r, 400));
  }
  throw new Error(`Timed out waiting for ${url}`);
}

function killTree(proc: ChildProcess | undefined): void {
  if (!proc?.pid) return;
  try {
    process.kill(-proc.pid, 'SIGTERM');
  } catch {
    try {
      proc.kill('SIGTERM');
    } catch {
      // Ignore already exited
    }
  }
}

export async function addLocalSessionCookie(context: BrowserContext, token: string): Promise<void> {
  await context.addCookies([
    {
      name: 'napda_session',
      value: token,
      url: FRONTEND_URL,
      httpOnly: true,
      sameSite: 'Lax',
    },
  ]);
}

export function mintIsolatedUser(
  localEnv: LocalEnvInfo,
  opts?: { userId?: string; email?: string; name?: string; credits?: number },
): { userId: string; email: string; token: string } {
  const suffix = `${Date.now()}_${Math.floor(Math.random() * 10000)}`;
  const userId = opts?.userId ?? `e2e-iso-${suffix}`;
  const email = opts?.email ?? `${userId}@napda.kr`;
  const name = opts?.name ?? '냅다 격리 테스터';
  const credits = opts?.credits ?? 0;

  const out = execFileSync(
    PYTHON_BIN,
    [
      SEED_SCRIPT,
      'mint-user',
      '--db-path',
      localEnv.dbPath,
      '--session-secret',
      SESSION_SECRET,
      '--user-id',
      userId,
      '--email',
      email,
      '--name',
      name,
      '--credits',
      String(credits),
    ],
    { cwd: REPO_ROOT, encoding: 'utf8' },
  );
  const parsed = JSON.parse(out) as { user_id: string; email: string; token: string };
  if (!parsed.user_id) {
    throw new Error(`mint-user returned empty user_id: ${out}`);
  }
  return { userId: parsed.user_id, email: parsed.email, token: parsed.token };
}

export function sendSignedWebhook(
  localEnv: LocalEnvInfo,
  params: {
    eventId: string;
    orderId: string;
    transactionId: string;
    userId: string;
    packageId?: string;
    tampered?: boolean;
  },
): { status: number; body: Record<string, unknown> } {
  const args = [
    SEED_SCRIPT,
    'webhook',
    '--backend-url',
    localEnv.backendUrl,
    '--webhook-secret',
    PADDLE_WEBHOOK_SECRET,
    '--event-id',
    params.eventId,
    '--order-id',
    params.orderId,
    '--transaction-id',
    params.transactionId,
    '--user-id',
    params.userId,
    '--package-id',
    params.packageId ?? 'c100',
  ];
  if (params.tampered) {
    args.push('--tampered');
  }
  const out = execFileSync(PYTHON_BIN, args, { cwd: REPO_ROOT, encoding: 'utf8' });
  return JSON.parse(out) as { status: number; body: Record<string, unknown> };
}

export function createOrderAndCreditViaWebhook(
  localEnv: LocalEnvInfo,
  params: { eventId: string; userId: string },
): { status: number; body: Record<string, unknown> } {
  const out = execFileSync(
    PYTHON_BIN,
    [
      SEED_SCRIPT,
      'create-order-and-credit',
      '--db-path',
      localEnv.dbPath,
      '--backend-url',
      localEnv.backendUrl,
      '--webhook-secret',
      PADDLE_WEBHOOK_SECRET,
      '--event-id',
      params.eventId,
      '--user-id',
      params.userId,
    ],
    { cwd: REPO_ROOT, encoding: 'utf8' },
  );
  return JSON.parse(out) as { status: number; body: Record<string, unknown> };
}

export async function completeLocalWizardToUpload(
  page: Page,
  opts: { productName: string; intro: string },
): Promise<string> {
  await page.getByRole('button', { name: '영상 만들기' }).first().click();
  await page.getByRole('heading', { name: '제품 정보' }).waitFor({ state: 'visible' });
  await page.getByLabel('제품 이름').fill(opts.productName);
  await page.getByLabel('한 줄 소개').fill(opts.intro);
  await page.getByRole('radio', { name: '자취' }).click();
  await page.getByRole('button', { name: '다음' }).click();

  await page.getByRole('heading', { name: '유형 선택' }).waitFor({ state: 'visible' });
  const scnPromise = page.waitForResponse(
    (r) => r.url().includes('/scenarios') && r.request().method() === 'POST',
    { timeout: 30_000 },
  );
  await page.getByRole('button', { name: '시나리오 글 보기' }).click();
  const scnRes = await scnPromise;
  expect(scnRes.status()).toBe(200);
  const pidMatch = scnRes.url().match(/\/v1\/projects\/([^/]+)\/scenarios/);
  const projectId = pidMatch?.[1] || '';

  await page.getByRole('heading', { name: '시나리오 글' }).waitFor({ state: 'visible' });
  await page.getByText(/50층 거대 도미노 물리 실험/).waitFor({ state: 'visible', timeout: 15_000 });

  const sbPromise = page.waitForResponse(
    (r) => r.url().includes('/storyboard') && r.request().method() === 'POST',
    { timeout: 40_000 },
  );
  await page.getByRole('button', { name: '그림으로 보기' }).click();
  expect((await sbPromise).status()).toBe(200);

  await page.getByRole('heading', { name: '그림 콘티' }).waitFor({ state: 'visible' });
  await page.waitForFunction(
    () => {
      const imgs = [...document.querySelectorAll('ol img')] as HTMLImageElement[];
      return imgs.length === 4 && imgs.every((x) => x.complete && x.naturalWidth > 0);
    },
    { timeout: 20_000 },
  );

  const guidePromise = page.waitForResponse(
    (r) => r.url().includes('/filming-guide') && r.request().method() === 'POST',
    { timeout: 20_000 },
  );
  await page.getByRole('button', { name: '촬영 가이드 받기' }).click();
  expect((await guidePromise).status()).toBe(200);

  await page.getByRole('heading', { name: '촬영 가이드' }).waitFor({ state: 'visible' });
  await page.waitForFunction(() => document.querySelectorAll('.n-shimmer').length === 0, {
    timeout: 10_000,
  });
  await page.getByRole('button', { name: '찍은 영상 올리기' }).click();
  await page.getByRole('heading', { name: '영상 올리기' }).waitFor({ state: 'visible' });

  return projectId;
}

export async function waitRenderReviewReady(page: Page): Promise<void> {
  const viewBtn = page.getByRole('button', { name: '영상 보러 가기' });
  await viewBtn.waitFor({ state: 'visible', timeout: 120_000 });
  await viewBtn.click();
  await page.getByRole('heading', { name: '짜잔, 영상 나왔어요' }).waitFor({ state: 'visible', timeout: 15_000 });
  await page.locator('video').first().waitFor({ state: 'visible', timeout: 15_000 });
}

export async function payInPaddleSandboxOrWebhook(
  page: Page,
  localEnv: LocalEnvInfo,
  checkoutBody: { order_id: string; paddle_transaction_id: string },
  userId: string,
  eventId: string,
): Promise<void> {
  const iframeSelector = 'iframe[name^="paddle"], iframe[src*="paddle"]';
  const iframeVisible = await page
    .locator(iframeSelector)
    .first()
    .isVisible({ timeout: 20_000 })
    .catch(() => false);

  if (iframeVisible) {
    const f = page.frameLocator(iframeSelector).first();
    const tid = (id: string) => f.locator(`[data-testid="${id}"]`);
    try {
      await f.locator('input, button').first().waitFor({ state: 'visible', timeout: 20_000 });
      const email = tid('authenticationEmailInput');
      if (await email.isVisible({ timeout: 3_000 }).catch(() => false)) {
        if (!(await email.inputValue())) await email.fill('e2e@napda.kr');
        const zip = tid('postcodeInput');
        if (await zip.isVisible().catch(() => false)) await zip.fill('06236');
        await tid('combinedAuthenticationLocationFormSubmitButton').click();
      }
      await tid('cardNumberInput').waitFor({ state: 'visible', timeout: 20_000 });
      await tid('cardNumberInput').fill('4242 4242 4242 4242');
      await tid('cardholderNameInput').fill('NAPDA E2E');
      await tid('expiryDateField').fill('12/30');
      await tid('cardVerificationValueInput').fill('100');
      await tid('cardPaymentFormSubmitButton').click();
    } catch {
      // Fall back to closing Paddle overlay after webhook crediting below
    }
  }

  const wh = sendSignedWebhook(localEnv, {
    eventId,
    orderId: checkoutBody.order_id,
    transactionId: checkoutBody.paddle_transaction_id,
    userId,
    packageId: 'c100',
  });
  expect(wh.status).toBe(200);
  expect((wh.body as { received?: boolean }).received).toBe(true);

  const doneHeading = page.getByRole('heading', { name: '충전 완료!' });
  if (!(await doneHeading.isVisible({ timeout: 8_000 }).catch(() => false))) {
    const overlay = page.locator('iframe.paddle-frame-overlay');
    if (await overlay.isVisible().catch(() => false)) {
      const pf = page.frameLocator('iframe.paddle-frame-overlay');
      const closeBtn = pf
        .locator('[data-testid*="lose" i], button[aria-label*="lose" i], button[aria-label*="닫"]')
        .first();
      await closeBtn.click({ timeout: 5_000 }).catch(() => {});
    }
  }
}

export const test = base.extend<{}, { localEnv: LocalEnvInfo }>({
  localEnv: [
    async ({}, use) => {
      const tempRoot = mkdtempSync(path.join(tmpdir(), 'napda-pw-local-'));
      const workRoot = path.join(tempRoot, 'jobs');
      const outputDir = path.join(tempRoot, 'outputs');
      const dbPath = path.join(tempRoot, 'jobs.db');
      const templateCopyDir = path.join(tempRoot, 'track_a_templates');

      cpSync(path.join(REPO_ROOT, 'backend/data/templates/track_a'), templateCopyDir, {
        recursive: true,
      });

      let plannerServer: Server | undefined;
      let backendProc: ChildProcess | undefined;
      let frontendProc: ChildProcess | undefined;

      try {
        plannerServer = await startMockPlannerServer();

        backendProc = spawn(
          PYTHON_BIN,
          [
            '-m',
            'uvicorn',
            'app.server:app',
            '--app-dir',
            'backend',
            '--host',
            '127.0.0.1',
            '--port',
            String(BACKEND_PORT),
            '--timeout-keep-alive',
            '60',
          ],
          {
            cwd: REPO_ROOT,
            detached: true,
            stdio: ['ignore', 'pipe', 'pipe'],
            env: {
              ...process.env,
              STORAGE_BACKEND: 'local',
              WORK_ROOT: workRoot,
              OUTPUT_DIR: outputDir,
              DB_PATH: dbPath,
              PLANNER_BASE_URL: PLANNER_URL,
              HOOK_WORKER_MODE: 'off',
              TRACK_A_TEMPLATE_DIR: templateCopyDir,
              SESSION_SECRET,
              SESSION_COOKIE_SECURE: 'false',
              ADMIN_EMAILS: 'e2e-admin@napda.kr',
              PADDLE_WEBHOOK_SECRET,
              CORS_ORIGINS: `${FRONTEND_URL},http://localhost:${FRONTEND_PORT}`,
            },
          },
        );
        backendProc.stdout?.resume();
        backendProc.stderr?.resume();

        frontendProc = spawn(
          'npm',
          [
            '--prefix',
            'frontend',
            'run',
            'dev',
            '--',
            '--host',
            '127.0.0.1',
            '--port',
            String(FRONTEND_PORT),
            '--strictPort',
          ],
          {
            cwd: REPO_ROOT,
            detached: true,
            stdio: ['ignore', 'pipe', 'pipe'],
            env: {
              ...process.env,
              VITE_PROXY_TARGET: BACKEND_URL,
              VITE_API_BASE_URL: '',
            },
          },
        );
        frontendProc.stdout?.resume();
        frontendProc.stderr?.resume();

        await waitForHttp(`${BACKEND_URL}/health`, 45_000);
        await waitForHttp(`${FRONTEND_URL}/health`, 45_000);

        const { stdout: seedOut } = await execFileAsync(
          PYTHON_BIN,
          [
            SEED_SCRIPT,
            'init',
            '--temp-root',
            tempRoot,
            '--db-path',
            dbPath,
            '--backend-url',
            BACKEND_URL,
            '--session-secret',
            SESSION_SECRET,
          ],
          { cwd: REPO_ROOT, encoding: 'utf8' },
        );
        const seeded = JSON.parse(seedOut) as {
          user_id: string;
          user_token: string;
          admin_user_id: string;
          admin_token: string;
          in_progress_id: string;
          completed_id: string;
          valid_mp4: string;
          short_mp4: string;
          admin_tpl_mp4: string;
        };

        await use({
          backendUrl: BACKEND_URL,
          frontendUrl: FRONTEND_URL,
          dbPath,
          tempRoot,
          userId: seeded.user_id,
          userToken: seeded.user_token,
          adminUserId: seeded.admin_user_id,
          adminToken: seeded.admin_token,
          inProgressId: seeded.in_progress_id,
          completedId: seeded.completed_id,
          validMp4: seeded.valid_mp4,
          shortMp4: seeded.short_mp4,
          adminTplMp4: seeded.admin_tpl_mp4,
        });
      } finally {
        plannerServer?.close();
        killTree(frontendProc);
        killTree(backendProc);
        rmSync(tempRoot, { recursive: true, force: true });
      }
    },
    { scope: 'worker', timeout: 120_000 },
  ],
});

export { expect };
