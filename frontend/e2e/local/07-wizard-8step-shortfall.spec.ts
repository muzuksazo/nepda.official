import path from 'node:path';
import {
  addLocalSessionCookie,
  expect,
  mintIsolatedUser,
  sendSignedWebhook,
  test,
  waitRenderReviewReady,
} from './fixtures';

test('8단계 제작 위저드 예외 · 크레딧 부족 → 충전 복귀 → 완주 (E2E-L08 + E2E-ABC-A)', { tag: ['@owner-me', '@owner-siwoo', '@owner-sangyoon', '@wizard', '@billing', '@local'] }, async ({
  context,
  page,
  localEnv,
}) => {
  const iso = mintIsolatedUser(localEnv, { credits: 0, name: '위저드 0크레딧 테스터' });
  await addLocalSessionCookie(context, iso.token);

  let rendersBeforeCharge = 0;

  await test.step('1. 1/8 빈 입력 다음 잠김 & 뒤로가기 입력 유지 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: /남은 크레딧/ }).waitFor({ state: 'visible' });
    await page.getByRole('button', { name: '영상 만들기' }).first().click();

    await page.getByRole('heading', { name: '제품 정보' }).waitFor({ state: 'visible' });
    const nextBtn = page.getByRole('button', { name: '다음' });
    await expect(nextBtn).toBeDisabled();

    await page.getByLabel('제품 이름').fill('초흡수 PVA 물걸레 스펀지');
    // 한 줄 소개는 광고 문구의 유일한 근거(소구 포인트)라 비워 두면 다음으로 갈 수 없다
    await expect(nextBtn).toBeDisabled();
    // 물음표를 누르면 설명이 펼쳐지고, 다시 누르면 접힌다
    const helpBtn = page.getByRole('button', { name: '한 줄 소개 설명 보기' });
    await expect(helpBtn).toHaveAttribute('aria-expanded', 'false');
    await expect(page.getByText('이 제품만 가진 차별점', { exact: false })).toBeHidden();
    await helpBtn.click();
    await expect(page.getByRole('button', { name: '한 줄 소개 설명 접기' })).toHaveAttribute('aria-expanded', 'true');
    await expect(page.getByText('이 제품만 가진 차별점', { exact: false })).toBeVisible();
    await page.screenshot({ path: test.info().outputPath('00_product_help_open.png') });
    await page.getByRole('button', { name: '한 줄 소개 설명 접기' }).click();
    await expect(page.getByText('이 제품만 가진 차별점', { exact: false })).toBeHidden();
    await page.getByRole('textbox', { name: '한 줄 소개' }).fill('물기를 순식간에 빨아들이는 3초 흡수력');
    await expect(nextBtn).toBeEnabled();
    await nextBtn.click();

    await page.getByRole('heading', { name: '유형 선택' }).waitFor({ state: 'visible' });
    await page.getByRole('button', { name: '이전' }).click();
    await page.getByRole('heading', { name: '제품 정보' }).waitFor({ state: 'visible' });
    expect(await page.getByLabel('제품 이름').inputValue()).toBe('초흡수 PVA 물걸레 스펀지');
    await page.getByRole('button', { name: '다음' }).click();
  });

  await test.step('2. 2/8 → 5/8 (유형 → 시나리오 → 그림 콘티 → 촬영 가이드 → 업로드)', async () => {
    await page.getByRole('heading', { name: '유형 선택' }).waitFor({ state: 'visible' });
    const scnP = page.waitForResponse(
      (r) => r.url().includes('/scenarios') && r.request().method() === 'POST',
      { timeout: 30_000 },
    );
    await page.getByRole('button', { name: '시나리오 글 보기' }).click();
    expect((await scnP).status()).toBe(200);
    await page.getByText(/50층 거대 도미노 물리 실험/).waitFor({ state: 'visible', timeout: 15_000 });

    const sbP = page.waitForResponse(
      (r) => r.url().includes('/storyboard') && r.request().method() === 'POST',
      { timeout: 40_000 },
    );
    await page.getByRole('button', { name: '그림으로 보기' }).click();
    expect((await sbP).status()).toBe(200);
    await page.getByRole('heading', { name: '시안 확인' }).waitFor({ state: 'visible' });
    await page.waitForFunction(
      () => {
        const imgs = [...document.querySelectorAll('ol img')] as HTMLImageElement[];
        return imgs.length === 4 && imgs.every((x) => x.complete && x.naturalWidth > 0);
      },
      { timeout: 20_000 },
    );

    const gP = page.waitForResponse(
      (r) => r.url().includes('/filming-guide') && r.request().method() === 'POST',
      { timeout: 20_000 },
    );
    await page.getByRole('button', { name: '촬영 가이드 받기' }).click();
    expect((await gP).status()).toBe(200);
    await page.getByRole('heading', { name: '촬영 가이드' }).waitFor({ state: 'visible' });
    await page.waitForFunction(() => document.querySelectorAll('.n-shimmer').length === 0, {
      timeout: 10_000,
    });
    await page.getByRole('button', { name: '찍은 영상 올리기' }).click();
    await page.getByRole('heading', { name: '영상 올리기' }).waitFor({ state: 'visible' });
  });

  await test.step('3. 6/8 미선택 버튼 잠김 · 0크레딧 부족 안내 시트(필요 12 / 보유 0)', async () => {
    const createBtn = page.getByRole('button', { name: '훅 붙여서 만들기' });
    await expect(createBtn).toBeDisabled();

    await page.locator('input[type="file"]').setInputFiles(localEnv.validMp4);
    await page.getByText(path.basename(localEnv.validMp4)).waitFor({ state: 'visible' });
    await page.getByText(/보유 0/).waitFor({ state: 'visible' });

    const onRequest = (rq: { url: () => string; method: () => string }) => {
      if (rq.url().includes('/renders') && rq.method() === 'POST') rendersBeforeCharge += 1;
    };
    page.on('request', onRequest);

    await createBtn.click();
    const sheet = page.getByRole('alertdialog');
    await sheet.waitFor({ state: 'visible' });
    const sheetText = await sheet.innerText();
    expect(sheetText).toContain('크레딧이 조금 모자라요');
    expect(sheetText).toMatch(/필요\s*12/);
    expect(sheetText).toMatch(/보유\s*0/);

    await sheet.getByRole('button', { name: '나중에' }).click();
    await sheet.waitFor({ state: 'hidden' });
    expect(rendersBeforeCharge).toBe(0);

    await createBtn.click();
    await sheet.waitFor({ state: 'visible' });
    await sheet.getByRole('button', { name: '충전하고 만들기' }).click();
    page.off('request', onRequest);
  });

  await test.step('4. 크레딧 100 충전 후 6/8 파일/상태 유지 복귀', async () => {
    await page.route('https://cdn.paddle.com/paddle/v2/paddle.js*', async (route) => {
      await route.fulfill({
        status: 200,
        contentType: 'application/javascript',
        body: `
          window.Paddle = {
            Environment: { set: function() {} },
            Initialize: function(cfg) { this._cb = cfg && cfg.eventCallback; },
            Checkout: {
              open: function(opts) {
                setTimeout(function() {
                  if (window.Paddle && typeof window.Paddle._cb === 'function') {
                    window.Paddle._cb({
                      name: 'checkout.completed',
                      data: { transaction_id: opts && opts.transactionId },
                    });
                  }
                }, 250);
              },
            },
          };
        `,
      });
    });

    await page.getByText('크레딧 채우고, 냅다 만들어요').waitFor({ state: 'visible' });
    await page.getByRole('radio', { name: /100 크레딧/ }).click({ force: true });

    const coP = page.waitForResponse(
      (r) => r.url().includes('/v1/billing/checkout') && r.request().method() === 'POST',
      { timeout: 20_000 },
    );
    await page.getByRole('button', { name: /12,900원 결제하기/ }).click();
    const coRes = await coP;
    expect(coRes.status()).toBe(200);
    const coBody = (await coRes.json()) as { order_id: string; paddle_transaction_id: string };

    const wh = sendSignedWebhook(localEnv, {
      eventId: `evt_l08_${Date.now()}`,
      orderId: coBody.order_id,
      transactionId: coBody.paddle_transaction_id,
      userId: iso.userId,
      packageId: 'c100',
    });
    expect(wh.status).toBe(200);
    expect((wh.body as { credited?: boolean }).credited).toBe(true);

    const resumeBtn = page.getByRole('button', { name: '영상 만들러 가기' });
    await page.getByRole('heading', { name: '충전 완료!' }).waitFor({ state: 'visible', timeout: 20_000 });
    await resumeBtn.click();

    await page.getByRole('heading', { name: '영상 올리기' }).waitFor({ state: 'visible' });
    await page.getByText(path.basename(localEnv.validMp4)).waitFor({ state: 'visible' });
    await page.getByText(/보유 100/).waitFor({ state: 'visible' });
  });

  await test.step('5. 실렌더 12크레딧 차감 → 7/8 영상 재생 → 8/8 썸네일 & 잔액 88 확인', async () => {
    const rP = page.waitForResponse(
      (r) => r.url().includes('/renders') && r.request().method() === 'POST',
      { timeout: 30_000 },
    );
    await page.getByRole('button', { name: '훅 붙여서 만들기' }).click();
    const rRes = await rP;
    expect(rRes.status()).toBe(202);
    const rBody = (await rRes.json()) as { deducted_credits: number };
    expect(rBody.deducted_credits).toBe(12);

    await waitRenderReviewReady(page);
    // 영상 정보가 읽힐 때까지 기다린다. 표지를 붙이지 않은 원본은 정보가 파일 끝에 있어 한 번 더 받아 와야 한다.
    await expect
      .poll(
        () =>
          page.evaluate(() => {
            const v = document.querySelector('video');
            return v ? { ready: v.readyState, error: v.error?.code ?? null, w: v.videoWidth } : null;
          }),
        { timeout: 20_000 },
      )
      .toMatchObject({ error: null });
    await expect
      .poll(() => page.evaluate(() => document.querySelector('video')?.readyState ?? 0), { timeout: 20_000 })
      .toBeGreaterThanOrEqual(1);

    await page.getByRole('button', { name: '썸네일 만들기' }).click();
    await page.getByRole('heading', { name: '썸네일·내려받기' }).waitFor({ state: 'visible', timeout: 15_000 });

    const wRes = await page.request.get(`${localEnv.backendUrl}/v1/billing/wallet`, {
      headers: { Cookie: `napda_session=${iso.token}` },
    });
    const wallet = (await wRes.json()) as { credits: number };
    expect(wallet.credits).toBe(88);
  });
});
