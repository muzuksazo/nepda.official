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

  await test.step('4. 완료 카드의 썸네일은 재생 버튼이고, 영상 파일이 없는 프로젝트는 이유를 알려 줌', async () => {
    // 이 시드 프로젝트는 상태만 완료이고 영상 파일이 없다. 실제 재생은 12-render-time-and-cover 에서 확인한다.
    const playBtn = page.getByRole('button', { name: '매직 방수 댐 테이프 재생' }).first();
    await expect(playBtn).toBeVisible();
    await playBtn.click();
    const dialog = page.getByRole('dialog', { name: '영상을 불러오지 못했어요' });
    await expect(dialog).toBeVisible({ timeout: 15_000 });
    await dialog.getByRole('button', { name: '닫기' }).click();
    await page.getByRole('heading', { name: '내 영상' }).waitFor({ state: 'visible' });
  });
});
