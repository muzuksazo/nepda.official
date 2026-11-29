import { expect, test, type Locator, type Page } from '@playwright/test';

function stripQuery(url: string): string {
  return url.split('?')[0] ?? url;
}

async function sampleViewerPlayback(videoLocator: Locator, page: Page) {
  await videoLocator.waitFor({ state: 'attached', timeout: 20_000 });
  const initial = await videoLocator.evaluate(async (node) => {
    const v = node as HTMLVideoElement;
    if (v.paused) {
      try {
        await v.play();
      } catch {
        // Fallback click handled outside if autoplay policy blocks play()
      }
    }
    return {
      srcPath: (v.currentSrc || v.src || '').split('?')[0],
      paused: v.paused,
      readyState: v.readyState,
      videoWidth: v.videoWidth,
      videoHeight: v.videoHeight,
      errCode: v.error ? v.error.code : null,
      t1: v.currentTime,
    };
  });

  if (initial.paused) {
    const tapOverlay = page.locator('.n-viewer__tap').first();
    if (await tapOverlay.isVisible().catch(() => false)) {
      await tapOverlay.click().catch(() => {});
    }
  }

  await page.waitForFunction(
    (node) => {
      const v = node as HTMLVideoElement;
      return v.readyState >= 2 && v.videoWidth > 0 && !v.paused;
    },
    await videoLocator.elementHandle(),
    { timeout: 15_000 },
  );

  const t1 = await videoLocator.evaluate((node) => (node as HTMLVideoElement).currentTime);
  await page.waitForTimeout(1500);
  const after = await videoLocator.evaluate((node) => {
    const v = node as HTMLVideoElement;
    return {
      srcPath: (v.currentSrc || v.src || '').split('?')[0],
      paused: v.paused,
      readyState: v.readyState,
      videoWidth: v.videoWidth,
      videoHeight: v.videoHeight,
      errCode: v.error ? v.error.code : null,
      t2: v.currentTime,
    };
  });

  return { ...after, t1 };
}

test('구경하기 영상 재생 검증 (단계별 타임라인)', { tag: ['@owner-sangyoon', '@owner-me', '@explore', '@media', '@live'] }, async ({ page }) => {
  const failedMediaRequests: Array<{ status: number; url: string }> = [];
  let communityPayload: { items?: Array<{ id: string; video_url?: string | null; thumbnail_url?: string | null }> } | null = null;

  page.on('response', async (res) => {
    const url = res.url();
    const cleanUrl = stripQuery(url);
    const status = res.status();
    if (cleanUrl.includes('/v1/community/videos') && status === 200) {
      try {
        communityPayload = (await res.json()) as typeof communityPayload;
      } catch {
        // Ignore if body already consumed
      }
    }
    if (
      status >= 400 &&
      (cleanUrl.includes('/v1/community/videos') ||
        cleanUrl.endsWith('.mp4') ||
        cleanUrl.endsWith('cover.png'))
    ) {
      failedMediaRequests.push({ status, url: cleanUrl });
    }
  });

  await test.step('1. 앱 진입 및 /v1/community/videos 응답 확인', async () => {
    const communityRespPromise = page.waitForResponse(
      (res) => res.url().includes('/v1/community/videos') && res.request().method() === 'GET',
      { timeout: 30_000 },
    );
    await page.goto('/', { waitUntil: 'domcontentloaded' });
    const communityResp = await communityRespPromise;
    expect(communityResp.status()).toBe(200);
    if (!communityPayload) {
      communityPayload = (await communityResp.json()) as typeof communityPayload;
    }
    expect(Array.isArray(communityPayload?.items)).toBe(true);
    expect((communityPayload?.items ?? []).length).toBeGreaterThan(0);
  });

  const exploreTab = page.locator('button[aria-label="탐색"]');
  const homeOpenVideoBtn = page.locator('button[aria-label*="영상 크게 보기"]').first();

  // Wait briefly for splash/auth state to settle
  await page
    .locator(
      'button[aria-label="탐색"], button[aria-label*="영상 크게 보기"], button:has-text("시작")',
    )
    .first()
    .waitFor({ state: 'visible', timeout: 20_000 });

  const isAuthenticatedUi =
    (await exploreTab.isVisible().catch(() => false)) ||
    (await homeOpenVideoBtn.isVisible().catch(() => false));

  if (!isAuthenticatedUi) {
    await test.step('2. 비로그인 쇼케이스 화면 및 공개 영상 R2 스트림(HTTP 206) 검증', async () => {
      const startBtn = page.getByRole('button', { name: /시작/ }).first();
      if (await startBtn.isVisible().catch(() => false)) {
        await startBtn.click();
      }
      const firstItem = communityPayload?.items?.find((it) => Boolean(it.video_url));
      expect(firstItem?.video_url).toBeTruthy();

      const rangeResp = await page.request.fetch(firstItem!.video_url!, {
        method: 'GET',
        headers: { Range: 'bytes=0-63' },
      });
      expect(rangeResp.status()).toBe(206);
      expect(rangeResp.headers()['content-type']).toContain('video/mp4');
      const buf = await rangeResp.body();
      expect(buf.subarray(4, 8).toString('ascii')).toBe('ftyp');
    });

    await test.step('3. 안내: 전체 탐색 뷰어 UI 재생을 보려면 test:e2e:auth로 로그인 세션을 저장하세요', async () => {
      test.info().annotations.push({
        type: 'info',
        description:
          'Run `npm --prefix frontend run test:e2e:auth` once to test full logged-in Explore viewer UI.',
      });
      expect(failedMediaRequests).toEqual([]);
    });
    return;
  }

  await test.step('2. 구경하기(또는 홈 피드) 첫 번째 영상 뷰어 열기', async () => {
    if (await exploreTab.isVisible().catch(() => false)) {
      await exploreTab.click();
      const firstTile = page.locator('.n-video-tile').first();
      await firstTile.waitFor({ state: 'visible', timeout: 15_000 });
      await firstTile.click();
    } else {
      await homeOpenVideoBtn.click();
    }
    await page.locator('.n-viewer__item video').first().waitFor({ state: 'attached', timeout: 20_000 });
  });

  await test.step('3. 1번 영상 실제 재생 확인 (currentTime 증가 & 에러 0건)', async () => {
    const firstVideo = page.locator('.n-viewer__item').nth(0).locator('video');
    const metrics = await sampleViewerPlayback(firstVideo, page);
    expect(metrics.errCode).toBeNull();
    expect(metrics.paused).toBe(false);
    expect(metrics.readyState).toBeGreaterThanOrEqual(2);
    expect(metrics.videoWidth).toBeGreaterThan(0);
    expect(metrics.t2).toBeGreaterThan(metrics.t1);
  });

  const itemCount = await page.locator('.n-viewer__item').count();
  if (itemCount >= 2) {
    await test.step('4. 2번 영상 스크롤 전환 및 재생 확인', async () => {
      await page.evaluate(() => {
        const feed = document.querySelector('.n-viewer__feed');
        const second = document.querySelectorAll('.n-viewer__item')[1] as HTMLElement | undefined;
        if (feed && second) {
          feed.scrollTo({ top: second.offsetTop, behavior: 'instant' });
        }
      });
      const secondVideo = page.locator('.n-viewer__item').nth(1).locator('video');
      const metrics = await sampleViewerPlayback(secondVideo, page);
      expect(metrics.errCode).toBeNull();
      expect(metrics.paused).toBe(false);
      expect(metrics.readyState).toBeGreaterThanOrEqual(2);
      expect(metrics.videoWidth).toBeGreaterThan(0);
      expect(metrics.t2).toBeGreaterThan(metrics.t1);
    });
  }

  expect(failedMediaRequests).toEqual([]);
});
