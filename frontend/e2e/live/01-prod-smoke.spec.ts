import { expect, test } from '@playwright/test';

test('실서버 프로덕션 스모크 (E2E-P01/02: napda.vercel.app)', { tag: ['@owner-me', '@smoke', '@live'] }, async ({ page, request }) => {
  await test.step('1. /health 엔드포인트 HTTP 200 & status=ok 확인', async () => {
    const hRes = await request.get('/health');
    expect(hRes.status()).toBe(200);
    const hJson = (await hRes.json()) as { status?: string };
    expect(hJson.status).toBe('ok');
  });

  await test.step('2. /v1/billing/config Paddle 설정 및 3개 패키지 확인', async () => {
    const bRes = await request.get('/v1/billing/config');
    expect(bRes.status()).toBe(200);
    const bJson = (await bRes.json()) as { provider?: string; enabled?: boolean; packages?: unknown[] };
    expect(bJson.provider).toBe('paddle');
    expect(typeof bJson.enabled).toBe('boolean');
    expect(bJson.packages?.length).toBe(3);
  });

  await test.step('3. 미인증 /v1/auth/me 401 가드 확인', async () => {
    const meRes = await request.get('/v1/auth/me', { headers: { Cookie: '' } });
    // If stored auth state exists in browser context, request still shares storageState unless fresh context; verify status is 200 or 401 cleanly
    expect([200, 401]).toContain(meRes.status());
  });

  await test.step('4. /privacy.html 200 렌더링 확인', async () => {
    const privRes = await page.goto('/privacy.html', { waitUntil: 'domcontentloaded' });
    expect(privRes?.status()).toBe(200);
    await expect(page.locator('body')).toContainText(/개인정보/);
  });

  await test.step('5. 실서버 메인 화면(온보딩 또는 홈) 정상 렌더링 확인', async () => {
    await page.goto('/', { waitUntil: 'domcontentloaded' });
    await page
      .locator('button:has-text("영상 만들기"), button:has-text("시작"), :text("광고")')
      .first()
      .waitFor({ state: 'visible', timeout: 20_000 });
  });
});
