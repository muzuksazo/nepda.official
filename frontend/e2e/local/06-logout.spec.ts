import { addLocalSessionCookie, expect, mintIsolatedUser, test } from './fixtures';

test('로그아웃 & 세션 쿠키 만료 (E2E-L07)', { tag: ['@owner-me', '@auth', '@local'] }, async ({ context, page, localEnv }) => {
  const iso = mintIsolatedUser(localEnv, { credits: 0, name: '로그아웃 테스터' });
  await addLocalSessionCookie(context, iso.token);

  await test.step('1. 프로필 진입 및 로그아웃 확인 시트 열기', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: '프로필', exact: true }).click();
    await page.getByRole('heading', { name: '로그아웃 테스터' }).waitFor({ state: 'visible' });

    const logoutRow = page.getByRole('button', { name: '로그아웃' }).last();
    await logoutRow.scrollIntoViewIfNeeded();
    await logoutRow.click();
    await page.getByRole('alertdialog').waitFor({ state: 'visible' });
  });

  await test.step('2. 로그아웃 확정 → POST /v1/auth/logout 204 & 로그인이 풀렸어요 화면 확인', async () => {
    const logoutResPromise = page.waitForResponse(
      (res) => res.url().includes('/v1/auth/logout') && res.request().method() === 'POST',
      { timeout: 10_000 },
    );
    await page.getByRole('alertdialog').getByRole('button', { name: '로그아웃' }).click();
    const logoutRes = await logoutResPromise;
    expect(logoutRes.status()).toBe(204);
    await page.getByRole('heading', { name: '로그인이 풀렸어요' }).waitFor({ state: 'visible' });
  });

  await test.step('3. 새로고침 시 온보딩 복귀 및 /v1/auth/me 401 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    await page.locator('text=광고').first().waitFor({ state: 'visible', timeout: 10_000 });
    const meRes = await page.request.get(`${localEnv.backendUrl}/v1/auth/me`);
    expect(meRes.status()).toBe(401);
  });
});
