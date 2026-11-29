import { PAID_ALLOWED, expect, test } from './fixtures';

// 과금 스펙 (약 0.2달러): 실제 화면으로 2/8 유형 선택 → 3/8 시나리오 글 → 4/8 그림 콘티 → 5/8 촬영 가이드까지 간다.
// 영상 생성(훅 클립)은 하지 않는다. E2E-L09a · E2E-L09b 의 화면 흐름 확인용.
//   E2E_ALLOW_PAID=1 npm --prefix frontend run test:e2e:staging -- --grep "화면 흐름"
const HOOK_TYPE = (process.env.E2E_HOOK_TYPE || 'B') as 'A' | 'B' | 'C';
const PRODUCT = process.env.E2E_PRODUCT_NAME || '틈새 스펀지 블록';

test(
  `E2E-L09a · E2E-L09b 화면 흐름: ${HOOK_TYPE} 유형 → 시나리오 글 → 그림 콘티 → 촬영 가이드 (staging, 과금)`,
  { tag: ['@owner-siwoo', '@wizard', '@paid', '@staging'] },
  async ({ page, stagingUser }) => {
    test.skip(!PAID_ALLOWED, '과금 스펙: E2E_ALLOW_PAID=1 일 때만 실행');
    test.setTimeout(15 * 60_000);
    expect(stagingUser.userId).not.toBe('');
    const shot = (name: string) => page.screenshot({ path: test.info().outputPath(`${name}.png`) });
    const pageErrors: string[] = [];
    page.on('pageerror', (e) => pageErrors.push(String(e)));

    await test.step('1/8 제품 정보 입력', async () => {
      await page.goto('/', { waitUntil: 'domcontentloaded' });
      await page.getByRole('button', { name: '영상 만들기' }).first().click();
      await page.getByRole('heading', { name: '제품 정보' }).waitFor({ state: 'visible' });
      await page.getByLabel('제품 이름').fill(PRODUCT);
      await page.getByLabel('한 줄 소개').fill('3초 만에 물기 순삭, 자취방 필수템');
      await page.getByRole('radio', { name: '자취' }).click();
      await shot('01_product');
      await page.getByRole('button', { name: '다음' }).click();
    });

    await test.step(`2/8 ${HOOK_TYPE} 유형 선택`, async () => {
      await page.getByRole('heading', { name: '유형 선택' }).waitFor({ state: 'visible' });
      await page.getByLabel(`${HOOK_TYPE} 유형`).check({ force: true });
      await expect(page.getByText(`${HOOK_TYPE} 유형을 골랐어요`)).toBeVisible();
      await shot('02_hook_type');
    });

    await test.step('3/8 시나리오 글: 로딩 표시 → 실제 글이 보임', async () => {
      const scn = page.waitForResponse(
        (r) => r.url().includes('/scenarios') && r.request().method() === 'POST',
        { timeout: 300_000 },
      );
      await page.getByRole('button', { name: '시나리오 글 보기' }).click();
      await page.getByRole('heading', { name: '시나리오 글' }).waitFor({ state: 'visible' });
      await expect(page.getByText('냅다곰이 머리 굴리는 중…')).toBeVisible();
      await shot('03_scenario_loading');
      expect((await scn).status()).toBe(200);

      const card = page.locator('.n-card').filter({ hasText: '훅 시나리오' }).first();
      await expect(card.locator('.n-skeleton')).toHaveCount(0, { timeout: 60_000 });
      await expect(card.getByText(`${HOOK_TYPE} 유형`)).toBeVisible();
      const text = (await card.locator('p').first().innerText()).trim();
      test.info().annotations.push({ type: 'scenario_text', description: text.replace(/\s+/g, ' ').slice(0, 160) });
      expect(text.length).toBeGreaterThan(40);
      await expect(page.getByRole('button', { name: '그림으로 보기' })).toBeEnabled();
      await shot('04_scenario_text');
    });

    await test.step('4/8 그림 콘티: 실제 이미지가 장면마다 뜸', async () => {
      const sb = page.waitForResponse(
        (r) => r.url().includes('/storyboard') && r.request().method() === 'POST',
        { timeout: 420_000 },
      );
      await page.getByRole('button', { name: '그림으로 보기' }).click();
      await page.getByRole('heading', { name: '그림 콘티' }).waitFor({ state: 'visible' });
      await shot('05_storyboard_loading');
      const sbStatus = (await sb).status();
      test.info().annotations.push({ type: 'storyboard_first_status', description: String(sbStatus) });
      if (sbStatus !== 200) {
        // 콘티 생성이 프록시 제한(약 120초)을 넘으면 화면에 HTTP 502 가 뜬다. 서버는 계속 만들고 있으므로
        // 사용자가 누르는 "다시 시도하기" 로 이어 간다. 이 경로를 탔다는 사실은 위 annotation 에 남는다.
        expect([502, 504]).toContain(sbStatus);
        await expect(page.getByText('그림 콘티를 불러오지 못했어요')).toBeVisible();
        await shot('05b_storyboard_proxy_error');
        const retry = page.waitForResponse(
          (r) => r.url().includes('/storyboard') && r.request().method() === 'POST',
          { timeout: 420_000 },
        );
        await page.getByRole('button', { name: '다시 시도하기' }).click();
        expect((await retry).status()).toBe(200);
      }

      await page.waitForFunction(
        () => {
          const imgs = [...document.querySelectorAll('ol img')] as HTMLImageElement[];
          return imgs.length >= 3 && imgs.every((img) => img.complete && img.naturalWidth > 0);
        },
        { timeout: 180_000 },
      );
      const count = await page.locator('ol img').count();
      const captions = await page.locator('ol li p.n-small').allInnerTexts();
      test.info().annotations.push({ type: 'storyboard', description: `${count}장 · ${captions.join(' / ').replace(/\s+/g, ' ').slice(0, 160)}` });
      expect(count).toBeGreaterThanOrEqual(3);
      expect(captions.filter((c) => c.trim().length > 0).length).toBeGreaterThanOrEqual(3);
      await shot('06_storyboard_images');
      await page.locator('ol li').last().scrollIntoViewIfNeeded();
      await shot('07_storyboard_bottom');
    });

    await test.step('뒤로 갔다 와도 시나리오 글이 그대로 남음 (다시 생성하지 않음)', async () => {
      let extraScenarioCalls = 0;
      page.on('request', (r) => {
        if (r.url().includes('/scenarios') && r.method() === 'POST' && !r.url().includes('/storyboard')) extraScenarioCalls += 1;
      });
      await page.getByRole('button', { name: '이전' }).click();
      await page.getByRole('heading', { name: '시나리오 글' }).waitFor({ state: 'visible' });
      const card = page.locator('.n-card').filter({ hasText: '훅 시나리오' }).first();
      await expect(card.locator('.n-skeleton')).toHaveCount(0);
      expect((await card.locator('p').first().innerText()).trim().length).toBeGreaterThan(40);
      await shot('08_scenario_after_back');
      await page.getByRole('button', { name: '그림으로 보기' }).click();
      await page.getByRole('heading', { name: '그림 콘티' }).waitFor({ state: 'visible' });
      await page.waitForFunction(
        () => {
          const imgs = [...document.querySelectorAll('ol img')] as HTMLImageElement[];
          return imgs.length >= 3 && imgs.every((img) => img.complete && img.naturalWidth > 0);
        },
        { timeout: 180_000 },
      );
      test.info().annotations.push({ type: 'scenario_calls_after_back', description: String(extraScenarioCalls) });
      expect(extraScenarioCalls).toBe(0);
    });

    await test.step('5/8 촬영 가이드까지 이어짐', async () => {
      const guide = page.waitForResponse(
        (r) => r.url().includes('/filming-guide') && r.request().method() === 'POST',
        { timeout: 120_000 },
      );
      await page.getByRole('button', { name: '촬영 가이드 받기' }).click();
      expect((await guide).status()).toBe(200);
      await page.getByRole('heading', { name: '촬영 가이드' }).waitFor({ state: 'visible' });
      await page.waitForFunction(() => document.querySelectorAll('.n-shimmer').length === 0, { timeout: 60_000 });
      await expect(page.locator('ol[aria-label="촬영 순서"] li').first()).toBeVisible();
      await shot('09_filming_guide');
    });

    expect(pageErrors, '페이지 스크립트 오류').toEqual([]);
  },
);
