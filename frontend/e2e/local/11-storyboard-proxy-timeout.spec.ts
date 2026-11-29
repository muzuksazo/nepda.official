import { addLocalSessionCookie, expect, mintIsolatedUser, test } from './fixtures';

// 운영·staging 에서 시나리오 글이나 그림 콘티 생성이 프록시 제한(약 120초)을 넘으면 브라우저는 HTTP 502 를 받고
// 서버는 계속 그린다. 이때 화면이 오류로 바뀌지 않고 그림이 붙을 때까지 기다리는지 확인한다.
// 재현: 서버에는 요청을 그대로 보내 그림을 만들게 하고, 브라우저에는 502 를 돌려준다.
test(
  '시나리오 글 · 그림 콘티 프록시 502 → 오류 없이 이어 기다려 표시 · 컷 수 문구',
  { tag: ['@owner-siwoo', '@owner-me', '@wizard', '@local'] },
  async ({ context, page, localEnv }) => {
    const iso = mintIsolatedUser(localEnv, { credits: 0, name: '콘티 502 테스터' });
    await addLocalSessionCookie(context, iso.token);

    let storyboardPosts = 0;
    await page.route('**/v1/projects/*/scenarios/*/storyboard', async (route) => {
      if (route.request().method() !== 'POST') return route.continue();
      storyboardPosts += 1;
      const real = await route.fetch();
      expect(real.status()).toBe(200);
      await route.fulfill({ status: 502, contentType: 'text/plain', body: 'Bad Gateway' });
    });

    let scenarioPosts = 0;
    await page.route('**/v1/projects/*/scenarios', async (route) => {
      if (route.request().method() !== 'POST') return route.continue();
      scenarioPosts += 1;
      const real = await route.fetch();
      expect(real.status()).toBe(200);
      await route.fulfill({ status: 502, contentType: 'text/plain', body: 'Bad Gateway' });
    });

    await test.step('1/8 → 3/8 시나리오 글: 502 를 받아도 글이 자동으로 붙음', async () => {
      await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
      await page.getByRole('button', { name: '영상 만들기' }).first().click();
      await page.getByRole('heading', { name: '제품 정보' }).waitFor({ state: 'visible' });
      await page.getByLabel('제품 이름').fill('초흡수 PVA 물걸레 스펀지');
      await page.getByLabel('한 줄 소개').fill('3초 만에 물기 순삭, 자취방 필수템');
      await page.getByRole('radio', { name: '자취' }).click();
      await page.getByRole('button', { name: '다음' }).click();
      await page.getByRole('heading', { name: '유형 선택' }).waitFor({ state: 'visible' });
      await page.getByRole('button', { name: '시나리오 글 보기' }).click();
      await page.getByRole('heading', { name: '시나리오 글' }).waitFor({ state: 'visible' });
      await expect.poll(() => scenarioPosts, { timeout: 30_000 }).toBe(1);
      await expect(page.getByText('냅다곰이 머리 굴리는 중…')).toBeVisible();
      await page.screenshot({ path: test.info().outputPath('00_scenario_waiting_after_502.png') });
      await expect(page.getByRole('button', { name: '그림으로 보기' })).toBeEnabled({ timeout: 40_000 });
      await expect(page.getByText('시나리오 생성 중 문제가 생겼어요')).toHaveCount(0);
      const card = page.locator('.n-card').filter({ hasText: '훅 시나리오' }).first();
      expect((await card.locator('p').first().innerText()).trim().length).toBeGreaterThan(20);
      expect(scenarioPosts).toBe(1);
    });

    await test.step('4/8 그림 콘티: 502 를 받아도 오류 안내가 뜨지 않음', async () => {
      await page.getByRole('button', { name: '그림으로 보기' }).click();
      await page.getByRole('heading', { name: '그림 콘티' }).waitFor({ state: 'visible' });
      await expect.poll(() => storyboardPosts, { timeout: 30_000 }).toBe(1);
      await expect(page.getByText('그림을 그리고 있어요')).toBeVisible();
      await expect(page.getByText('그림 콘티를 불러오지 못했어요')).toHaveCount(0);
      await page.screenshot({ path: test.info().outputPath('01_waiting_after_502.png') });
    });

    await test.step('서버가 만든 그림이 자동으로 붙고 컷 수가 실제 장수와 같음', async () => {
      await page.waitForFunction(
        () => {
          const imgs = [...document.querySelectorAll('ol img')] as HTMLImageElement[];
          return imgs.length > 0 && imgs.every((img) => img.complete && img.naturalWidth > 0);
        },
        { timeout: 40_000 },
      );
      const count = await page.locator('ol img').count();
      await expect(page.getByText(`${count}컷이면 끝나요`)).toBeVisible();
      await expect(page.getByText('그림 콘티를 불러오지 못했어요')).toHaveCount(0);
      expect(storyboardPosts).toBe(1);
      test.info().annotations.push({ type: 'storyboard', description: `${count}장, 생성 요청 ${storyboardPosts}회` });
      await page.screenshot({ path: test.info().outputPath('02_recovered.png') });
    });
  },
);
