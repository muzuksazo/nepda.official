import { expect, test } from './fixtures';

// 과금 0원: 이미 완성된 프로젝트를 "내 영상"에서 다시 열어 8/8 썸네일과 7/8 재생을 확인한다.
// 과금 스펙(03)을 돌린 뒤 같은 계정으로 실행한다:
//   E2E_STAGING_USER_ID=… E2E_STAGING_EMAIL=… E2E_STAGING_PRODUCT_NAME="제품 이름" \
//     npm --prefix frontend run test:e2e:staging -- --grep "완성 프로젝트"
const productName = process.env.E2E_STAGING_PRODUCT_NAME || '';

test(
  '완성 프로젝트 다시 열기: 8/8 썸네일 4종 · 안전 영역 · 7/8 재생 (staging)',
  { tag: ['@owner-sangyoon', '@media', '@staging'] },
  async ({ page, stagingUser }) => {
    test.skip(!productName, 'E2E_STAGING_PRODUCT_NAME 에 완성된 프로젝트의 제품 이름을 넣어야 실행');
    expect(stagingUser.userId).not.toBe('');

    await test.step('1. 홈의 완료 카드 → 8/8 썸네일·내려받기', async () => {
      await page.goto('/', { waitUntil: 'networkidle' });
      const reopen = page.getByRole('button', { name: `${productName} 다시 받기` }).first();
      await reopen.scrollIntoViewIfNeeded();
      await page.screenshot({ path: test.info().outputPath('01_home_done_card.png') });
      await reopen.click();
      await expect(page.getByRole('heading', { name: '썸네일·내려받기' })).toBeVisible({ timeout: 30_000 });
    });

    await test.step('2. 썸네일 4종 이미지 로드 · 안전 영역 보기', async () => {
      await page.waitForFunction(
        () => {
          const imgs = [...document.querySelectorAll('.n-thumb-option__frame img')] as HTMLImageElement[];
          return imgs.length >= 4 && imgs.every((x) => x.complete && x.naturalWidth > 0);
        },
        { timeout: 60_000 },
      );
      await page.screenshot({ path: test.info().outputPath('02_thumbnail.png') });
      const safeZone = page.getByRole('switch', { name: '안전 영역 보기' });
      await safeZone.click();
      await expect(safeZone).toHaveAttribute('aria-checked', 'true');
      await page.screenshot({ path: test.info().outputPath('03_thumbnail_safe_zone.png') });
      await safeZone.click();
    });

    await test.step('3. 이전 → 7/8 영상 확인에서 실제 재생', async () => {
      await page.getByRole('button', { name: '이전' }).click();
      const video = page.locator('video').first();
      await video.waitFor({ state: 'visible', timeout: 30_000 });
      await expect
        .poll(async () => video.evaluate((v: HTMLVideoElement) => v.videoWidth), { timeout: 60_000 })
        .toBeGreaterThan(0);
      await video.evaluate(async (v: HTMLVideoElement) => {
        v.muted = true;
        await v.play().catch(() => undefined);
      });
      await expect
        .poll(async () => video.evaluate((v: HTMLVideoElement) => v.currentTime), { timeout: 30_000 })
        .toBeGreaterThan(2);
      const size = await video.evaluate((v: HTMLVideoElement) => ({ w: v.videoWidth, h: v.videoHeight, d: v.duration }));
      test.info().annotations.push({ type: 'video', description: `${size.w}x${size.h} ${size.d.toFixed(1)}s` });
      expect(size.h).toBeGreaterThan(size.w);
      await page.screenshot({ path: test.info().outputPath('04_review_playing.png') });
    });
  },
);
