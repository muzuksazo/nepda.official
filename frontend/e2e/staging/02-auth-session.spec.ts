import { expect, test } from './fixtures';

// 과금 0원: 로그인 확인과 화면 이동만 한다. Google 로그인 클릭 없이 staging 세션으로 들어간다.
test(
  'staging 자동 로그인: 세션 쿠키 → /v1/auth/me 200 → 홈 화면',
  { tag: ['@owner-me', '@auth', '@staging'] },
  async ({ page, stagingUser }) => {
    await test.step('1. 비로그인 요청은 401', async () => {
      const anon = await page.request.fetch('/v1/auth/me', { headers: { Cookie: 'napda_session=' } });
      expect(anon.status()).toBe(401);
    });

    await test.step('2. 발급한 세션으로 /v1/auth/me 200', async () => {
      const me = await page.request.get('/v1/auth/me');
      expect(me.status()).toBe(200);
      const body = (await me.json()) as { user?: { user_id?: string }; user_id?: string };
      expect(body.user?.user_id ?? body.user_id).toBe(stagingUser.userId);
    });

    await test.step('3. 홈 화면에 "영상 만들기" 버튼이 보임', async () => {
      await page.goto('/', { waitUntil: 'domcontentloaded' });
      await expect(page.getByRole('button', { name: '영상 만들기' }).first()).toBeVisible({ timeout: 30_000 });
    });

    await test.step('4. 영상 만들기 1/8 제품 정보 화면 진입 (입력만, 생성 호출 없음)', async () => {
      await page.getByRole('button', { name: '영상 만들기' }).first().click();
      await expect(page.getByRole('heading', { name: '제품 정보' })).toBeVisible();
      await expect(page.getByRole('button', { name: '다음' })).toBeDisabled();
    });
  },
);
