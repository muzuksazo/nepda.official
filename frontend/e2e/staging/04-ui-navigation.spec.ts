import type { Page } from '@playwright/test';
import { expect, test } from './fixtures';

// 과금 0원 (E2E-P04): 배포된 서버에 로그인한 상태로 홈 · 내 영상 · 탐색 · 프로필을 오가며
// 실제 응답, 모바일·데스크톱 깨짐, 다크모드를 확인한다. 생성 API 는 부르지 않는다.
const VIEWPORTS = [
  { name: '모바일 432×932', width: 432, height: 932 },
  { name: '데스크톱 1280×800', width: 1280, height: 800 },
] as const;

async function expectNoHorizontalOverflow(page: Page, label: string): Promise<void> {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow, `${label}: 가로 넘침(px)`).toBeLessThanOrEqual(1);
}

test(
  'E2E-P04: 배포 서버 로그인 후 UI 탐색 · 반응형 · 다크모드 (staging)',
  { tag: ['@owner-sangyoon', '@explore', '@auth', '@staging'] },
  async ({ page, stagingUser }) => {
    const pageErrors: string[] = [];
    const serverErrors: string[] = [];
    page.on('pageerror', (e) => pageErrors.push(String(e)));
    const communityStatuses: number[] = [];
    page.on('response', (r) => {
      if (r.url().includes('/v1/community/videos') && r.request().method() === 'GET') communityStatuses.push(r.status());
      if (r.url().includes('/v1/') && r.status() >= 500) serverErrors.push(`${r.status()} ${new URL(r.url()).pathname}`);
    });

    for (const vp of VIEWPORTS) {
      await test.step(`${vp.name}: 홈 → 내 영상 → 탐색 → 프로필`, async () => {
        await page.setViewportSize({ width: vp.width, height: vp.height });

        const me = page.waitForResponse((r) => r.url().includes('/v1/auth/me') && r.status() === 200);
        await page.goto('/', { waitUntil: 'domcontentloaded' });
        await me;
        await expect(page.getByRole('button', { name: '영상 만들기' }).first()).toBeVisible({ timeout: 30_000 });
        await expectNoHorizontalOverflow(page, `${vp.name} 홈`);
        await page.screenshot({ path: test.info().outputPath(`${vp.width}_01_home.png`) });

        await page.getByRole('button', { name: '내 영상', exact: true }).click();
        await expect(page.getByRole('heading', { name: '내 영상' })).toBeVisible();
        await expectNoHorizontalOverflow(page, `${vp.name} 내 영상`);
        await page.screenshot({ path: test.info().outputPath(`${vp.width}_02_my_videos.png`) });

        // 목록은 앱이 미리 받아 두거나 캐시를 쓸 수 있어, 응답은 테스트 전체에서 200 을 한 번 이상 봤는지로 확인한다.
        await page.getByRole('button', { name: '탐색', exact: true }).click();
        await expect.poll(() => communityStatuses.length, { timeout: 30_000 }).toBeGreaterThan(0);
        expect(communityStatuses.every((code) => code === 200)).toBe(true);
        await expect(page.getByRole('heading', { name: '탐색' })).toBeVisible();
        await expectNoHorizontalOverflow(page, `${vp.name} 탐색`);
        await page.screenshot({ path: test.info().outputPath(`${vp.width}_03_community.png`) });

        await page.getByRole('button', { name: '프로필', exact: true }).click();
        await expect(page.getByText(stagingUser.email)).toBeVisible();
        await expectNoHorizontalOverflow(page, `${vp.name} 프로필`);
        await page.screenshot({ path: test.info().outputPath(`${vp.width}_04_profile.png`) });
      });
    }

    await test.step('다크모드 전환 → 홈까지 유지 → 라이트 복귀', async () => {
      await page.setViewportSize({ width: 432, height: 932 });
      const root = page.locator('.napda-root').first();
      const bgOf = () => root.evaluate((el) => getComputedStyle(el).backgroundColor);
      await expect(root).toHaveAttribute('data-theme', 'light');
      const light = await bgOf();

      const dark = page.getByRole('radio', { name: '다크' });
      await dark.scrollIntoViewIfNeeded();
      await dark.click();
      await expect(dark).toBeChecked();
      await expect(root).toHaveAttribute('data-theme', 'dark');
      await expect.poll(bgOf).not.toBe(light);
      await page.screenshot({ path: test.info().outputPath('dark_01_profile.png') });

      await page.getByRole('button', { name: '홈', exact: true }).click();
      await expect(page.getByRole('button', { name: '영상 만들기' }).first()).toBeVisible();
      await expect(root).toHaveAttribute('data-theme', 'dark');
      await page.screenshot({ path: test.info().outputPath('dark_02_home.png') });

      await page.getByRole('button', { name: '프로필', exact: true }).click();
      const lightRadio = page.getByRole('radio', { name: '라이트' });
      await lightRadio.scrollIntoViewIfNeeded();
      await lightRadio.click();
      await expect(root).toHaveAttribute('data-theme', 'light');
      await expect.poll(bgOf).toBe(light);
    });

    expect(pageErrors, '페이지 스크립트 오류').toEqual([]);
    expect(serverErrors, '서버 5xx 응답').toEqual([]);
  },
);
