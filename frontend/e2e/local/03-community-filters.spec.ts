import { type Page } from '@playwright/test';
import { addLocalSessionCookie, expect, test } from './fixtures';

async function verifyExploreImages(page: Page, expectedMinCount: number) {
  await page.waitForFunction(
    (minC) => {
      const imgs = Array.from(document.querySelectorAll('main img, .n-screen__body img')).filter((img) =>
        img.getAttribute('src')?.includes('/v1/media/'),
      ) as HTMLImageElement[];
      return imgs.length >= minC && imgs.every((img) => img.complete && img.naturalWidth > 0);
    },
    expectedMinCount,
    { timeout: 15_000 },
  );
  const bodyText = await page.locator('body').innerText();
  expect(bodyText).not.toContain('실리콘 접이식 도마');
  expect(bodyText).not.toContain('1.2만');
}

test('탐색(구경하기) 그리드 & A/B/C 훅 유형 필터 (E2E-L04)', { tag: ['@owner-sangyoon', '@explore', '@local'] }, async ({ context, page, localEnv }) => {
  await addLocalSessionCookie(context, localEnv.userToken);

  await test.step('1. 탐색 탭 진입 및 전체 공개 영상 6건 실 커버 로드 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: '탐색', exact: true }).click();
    await page.getByRole('heading', { name: '탐색' }).waitFor({ state: 'visible' });
    await verifyExploreImages(page, 6);
  });

  await test.step('2. A 유형 필터 확인 (2건 이상)', async () => {
    await page.getByRole('tab', { name: 'A 유형' }).click();
    await verifyExploreImages(page, 2);
  });

  await test.step('3. B 유형 필터 확인 (2건 이상)', async () => {
    await page.getByRole('tab', { name: 'B 유형' }).click();
    await verifyExploreImages(page, 2);
  });

  await test.step('4. C 유형 필터 확인 (2건 이상)', async () => {
    await page.getByRole('tab', { name: 'C 유형' }).click();
    await verifyExploreImages(page, 2);
  });

  await test.step('5. 전체 탭 복귀 확인', async () => {
    await page.getByRole('tab', { name: '전체' }).click();
    await verifyExploreImages(page, 6);
  });
});
