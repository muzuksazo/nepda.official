import { addLocalSessionCookie, expect, test } from './fixtures';

test('프로필 · 크레딧 내역 · 법적 고지 · 다크/라이트 테마 전환 (E2E-L05)', { tag: ['@owner-sangyoon', '@auth', '@local'] }, async ({
  context,
  page,
  localEnv,
}) => {
  await addLocalSessionCookie(context, localEnv.userToken);

  await test.step('1. 프로필 진입 및 사용자 정보 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: '프로필', exact: true }).click();
    await page.getByRole('heading', { name: '냅다 E2E 테스터' }).waitFor({ state: 'visible' });
    await page.getByText('e2e@napda.kr').waitFor({ state: 'visible' });
  });

  await test.step('2. 크레딧 내역 빈 상태 확인 및 복귀', async () => {
    await page.getByRole('button', { name: '내역 보기' }).click();
    await page.getByRole('heading', { name: '크레딧 내역' }).waitFor({ state: 'visible' });
    await page.getByText('아직 텅 비었어요').waitFor({ state: 'visible' });
    await page.getByRole('button', { name: '이전' }).click();
    await page.getByRole('heading', { name: '냅다 E2E 테스터' }).waitFor({ state: 'visible' });
  });

  await test.step('3. 개인정보 처리방침 팝업 및 탈퇴 안내 문구 확인', async () => {
    const privacyBtn = page.getByRole('button', { name: '개인정보 처리방침' });
    await privacyBtn.scrollIntoViewIfNeeded();
    const [popup] = await Promise.all([context.waitForEvent('page', { timeout: 10_000 }), privacyBtn.click()]);
    await popup.waitForLoadState('domcontentloaded');
    expect(popup.url()).toContain('/privacy.html');
    await popup.close();

    const deleteBtn = page.getByRole('button', { name: '탈퇴하기' });
    await deleteBtn.scrollIntoViewIfNeeded();
    await deleteBtn.click();
    const dialog = page.getByRole('dialog');
    await dialog.waitFor({ state: 'visible' });
    const txt = await dialog.innerText();
    expect(txt).toContain('회원 탈퇴 안내');
    expect(txt).toContain('고객지원');
    expect(txt).not.toContain('전부 지워져요. 되돌릴 수 없어요');
    await dialog.getByRole('button', { name: '닫기' }).click();
    await dialog.waitFor({ state: 'hidden' });
  });

  await test.step('4. 다크 / 라이트 / 기기 설정 테마 전환 확인', async () => {
    const darkRadio = page.getByRole('radio', { name: '다크' });
    await darkRadio.scrollIntoViewIfNeeded();
    await darkRadio.click();
    await expect(darkRadio).toBeChecked();

    await page.getByRole('radio', { name: '라이트' }).click();
    await expect(page.getByRole('radio', { name: '라이트' })).toBeChecked();

    await page.getByRole('radio', { name: '기기 설정' }).click();
    await expect(page.getByRole('radio', { name: '기기 설정' })).toBeChecked();
  });
});
