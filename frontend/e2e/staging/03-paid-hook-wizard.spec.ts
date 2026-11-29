import fs from 'node:fs';
import { COST_CAP_USD, PAID_ALLOWED, expect, test } from './fixtures';

// 과금 스펙: 실제 Gemini(시나리오·콘티·영상)와 Inworld 음성을 호출한다.
// 기본은 건너뛴다. 돌리려면:
//   E2E_ALLOW_PAID=1 E2E_UPLOAD_CLIP=/경로/8초이상.mp4 npm --prefix frontend run test:e2e:staging -- --grep @paid
// 로그인 계정은 내부 테스트 계정이어야 크레딧이 모자라지 않는다(E2E_STAGING_USER_ID / E2E_STAGING_EMAIL).
const CASES = [
  { hookType: 'B', caseId: 'E2E-ABC-B', owner: '@owner-siwoo' },
  { hookType: 'C', caseId: 'E2E-ABC-C', owner: '@owner-sangyoon' },
] as const;

for (const { hookType, caseId, owner } of CASES) {
  test(
    `${caseId}: ${hookType}안 훅 실제 생성 1/8 → 7/8 (staging, 과금)`,
    { tag: [owner, '@wizard', '@paid', '@staging'] },
    async ({ page, request, stagingUser }) => {
      test.skip(!PAID_ALLOWED, '과금 스펙: E2E_ALLOW_PAID=1 일 때만 실행');
      test.setTimeout(20 * 60_000);

      const clip = process.env.E2E_UPLOAD_CLIP || '';
      expect(fs.existsSync(clip), 'E2E_UPLOAD_CLIP 에 8초 이상 본편 영상 경로가 필요합니다').toBe(true);

      await test.step('0. 사전 점검: 라운드로빈 계정 2개 이상 · 작업자 준비', async () => {
        const health = (await (await request.get('/health')).json()) as {
          hookpipe: { ready: boolean; workers: Record<string, boolean>; config: { vertex_profiles?: unknown[] } };
        };
        expect(health.hookpipe.ready).toBe(true);
        expect(health.hookpipe.workers[hookType.toLowerCase()]).toBe(true);
        expect((health.hookpipe.config.vertex_profiles ?? []).length).toBeGreaterThanOrEqual(2);
      });

      let projectId = '';

      await test.step('1/8 제품 정보 입력', async () => {
        await page.goto('/', { waitUntil: 'domcontentloaded' });
        await page.getByRole('button', { name: '영상 만들기' }).first().click();
        await page.getByRole('heading', { name: '제품 정보' }).waitFor({ state: 'visible' });
        await page.getByLabel('제품 이름').fill(process.env.E2E_PRODUCT_NAME || '초흡수 PVA 물걸레 스펀지');
        await page.getByLabel('한 줄 소개').fill('3초 만에 물기 순삭, 자취방 필수템');
        await page.getByRole('radio', { name: '자취' }).click();
        await page.getByRole('button', { name: '다음' }).click();
      });

      await test.step(`2/8 ${hookType} 유형 선택 → 시나리오 생성`, async () => {
        await page.getByRole('heading', { name: '유형 선택' }).waitFor({ state: 'visible' });
        await page.getByLabel(`${hookType} 유형`).check({ force: true });
        await expect(page.getByText(`${hookType} 유형을 골랐어요`)).toBeVisible();
        const scn = page.waitForResponse(
          (r) => r.url().includes('/scenarios') && r.request().method() === 'POST',
          { timeout: 240_000 },
        );
        await page.getByRole('button', { name: '시나리오 글 보기' }).click();
        const scnRes = await scn;
        expect(scnRes.status()).toBe(200);
        projectId = scnRes.url().match(/\/v1\/projects\/([^/]+)\/scenarios/)?.[1] ?? '';
        expect(projectId).not.toBe('');
      });

      await test.step('3/8 시나리오 글 → 그림 콘티 생성', async () => {
        await page.getByRole('heading', { name: '시나리오 글' }).waitFor({ state: 'visible' });
        const btn = page.getByRole('button', { name: '그림으로 보기' });
        await expect(btn).toBeEnabled({ timeout: 60_000 });
        const sb = page.waitForResponse(
          (r) => r.url().includes('/storyboard') && r.request().method() === 'POST',
          { timeout: 300_000 },
        );
        await btn.click();
        expect((await sb).status()).toBe(200);
      });

      await test.step('4/8 그림 콘티 이미지 로드 → 촬영 가이드', async () => {
        await page.getByRole('heading', { name: '그림 콘티' }).waitFor({ state: 'visible' });
        await page.waitForFunction(
          () => {
            const imgs = [...document.querySelectorAll('ol img')] as HTMLImageElement[];
            return imgs.length > 0 && imgs.every((img) => img.complete && img.naturalWidth > 0);
          },
          { timeout: 120_000 },
        );
        const guide = page.waitForResponse(
          (r) => r.url().includes('/filming-guide') && r.request().method() === 'POST',
          { timeout: 120_000 },
        );
        await page.getByRole('button', { name: '촬영 가이드 받기' }).click();
        expect((await guide).status()).toBe(200);
      });

      await test.step('5/8 촬영 가이드 → 6/8 영상 올리기', async () => {
        await page.getByRole('heading', { name: '촬영 가이드' }).waitFor({ state: 'visible' });
        await page.waitForFunction(() => document.querySelectorAll('.n-shimmer').length === 0, { timeout: 60_000 });
        await page.getByRole('button', { name: '찍은 영상 올리기' }).click();
        await page.getByRole('heading', { name: '영상 올리기' }).waitFor({ state: 'visible' });
      });

      await test.step('6/8 본편 업로드 → 훅 붙여서 만들기 → 7/8 영상 확인', async () => {
        await page.locator('input[type="file"]').setInputFiles(clip);
        const renderBtn = page.getByRole('button', { name: '훅 붙여서 만들기' });
        await expect(renderBtn).toBeEnabled({ timeout: 60_000 });
        const render = page.waitForResponse(
          (r) => r.url().includes('/renders') && r.request().method() === 'POST',
          { timeout: 60_000 },
        );
        await renderBtn.click();
        expect((await render).status()).toBe(202);

        const viewBtn = page.getByRole('button', { name: '영상 보러 가기' });
        await viewBtn.waitFor({ state: 'visible', timeout: 15 * 60_000 });
        await viewBtn.click();
        await page.getByRole('heading', { name: '짜잔, 영상 나왔어요' }).waitFor({ state: 'visible' });
        const video = page.locator('video').first();
        await video.waitFor({ state: 'visible' });
        await expect
          .poll(async () => video.evaluate((v: HTMLVideoElement) => v.videoWidth), { timeout: 60_000 })
          .toBeGreaterThan(0);
      });

      await test.step(`원가 기록 (상한 $${COST_CAP_USD})`, async () => {
        const bearer = process.env.NAPDA_ADMIN_BEARER;
        test.info().annotations.push({ type: 'project_id', description: projectId });
        test.info().annotations.push({ type: 'user_id', description: stagingUser.userId });
        if (!bearer) {
          test.info().annotations.push({ type: 'cost', description: 'NAPDA_ADMIN_BEARER 없음: 원가 미확인' });
          return;
        }
        const usage = await request.get(`/v1/admin/usage/projects/${projectId}`, {
          headers: { Authorization: `Bearer ${bearer}` },
        });
        expect(usage.status()).toBe(200);
        const body = (await usage.json()) as { total_cost_usd?: number; totals?: { cost_usd?: number } };
        const cost = body.total_cost_usd ?? body.totals?.cost_usd;
        test.info().annotations.push({ type: 'cost_usd', description: String(cost) });
        expect(typeof cost).toBe('number');
        expect(cost as number).toBeLessThanOrEqual(COST_CAP_USD);
      });
    },
  );
}
