import { expect, test } from './fixtures';

test('온보딩 & 개인정보 처리방침 (E2E-L01)', { tag: ['@owner-me', '@auth', '@local'] }, async ({ page, localEnv }) => {
  await test.step('1. /privacy.html 개인정보 처리방침 200 렌더링 확인', async () => {
    const res = await page.goto(`${localEnv.frontendUrl}/privacy.html`, {
      waitUntil: 'domcontentloaded',
    });
    expect(res?.status()).toBe(200);
    await expect(page.locator('body')).toContainText(/개인정보/);
  });

  await test.step('2. 비로그인 첫 화면 온보딩 렌더링 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    await page.locator('text=광고').first().waitFor({ state: 'visible', timeout: 10_000 });
    await expect(page.getByRole('button', { name: /시작/ }).first()).toBeVisible();
  });
});
