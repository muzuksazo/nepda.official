import { addLocalSessionCookie, expect, test } from './fixtures';

test('홈 통합 내 영상 캐러셀 & 내 영상 탭 (E2E-L03)', { tag: ['@owner-sangyoon', '@explore', '@local'] }, async ({ context, page, localEnv }) => {
  await addLocalSessionCookie(context, localEnv.userToken);

  await test.step('1. 홈 화면 진입 및 통합 내 영상 캐러셀 · 실 썸네일 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    await page.getByRole('heading', { name: /내 영상/ }).waitFor({ state: 'visible', timeout: 10_000 });
    await page.getByText('초흡수 PVA 물걸레 스펀지').first().waitFor({ state: 'visible' });

    const bellBadgeCount = await page.locator('.n-bell__count').count();
    expect(bellBadgeCount).toBe(0);
    await page.getByRole('button', { name: '알림', exact: true }).waitFor({ state: 'visible' });

    const bodyText = await page.locator('body').innerText();
    expect(bodyText).not.toContain('BLACK FRIDAY');
    expect(bodyText).not.toContain('70% OFF');
  });

  await test.step('2. 내 영상 → 진행 중 탭 확인', async () => {
    await page.getByRole('button', { name: '내 영상', exact: true }).click();
    await page.getByRole('heading', { name: '내 영상' }).waitFor({ state: 'visible' });
    await page.getByText('초흡수 PVA 물걸레 스펀지').first().waitFor({ state: 'visible' });
  });

  await test.step('3. 내 영상 → 완료 탭 확인', async () => {
    await page.getByRole('tab', { name: /완료/ }).click();
    await page.getByText('매직 방수 댐 테이프').first().waitFor({ state: 'visible' });
  });
});
