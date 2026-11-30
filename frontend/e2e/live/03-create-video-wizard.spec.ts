import fs from 'node:fs';
import { expect, test } from '@playwright/test';

test('영상 만들기 1/8 → 6/8 단계별 흐름 (무료 미리보기 ~ 업로드 화면)', { tag: ['@owner-me', '@owner-siwoo', '@owner-sangyoon', '@wizard', '@live'] }, async ({ page }) => {
  await page.goto('/', { waitUntil: 'domcontentloaded' });

  const createBtn = page.getByRole('button', { name: '영상 만들기' }).first();
  const loggedOutMarker = page.locator('button:has-text("시작")').first();

  await page
    .locator('button:has-text("영상 만들기"), button:has-text("시작")')
    .first()
    .waitFor({ state: 'visible', timeout: 20_000 });

  if (!(await createBtn.isVisible().catch(() => false))) {
    const needLoginVisible = await loggedOutMarker.isVisible().catch(() => false);
    throw new Error(
      `로그인이 필요합니다(${needLoginVisible ? '온보딩/로그인 화면' : '미인증 상태'}). 터미널에서 \`npm --prefix frontend run test:e2e:auth\` 를 한 번 실행해 Google 로그인 세션을 저장한 뒤 다시 실행해 주세요.`,
    );
  }

  await test.step('1/8 제품 정보 입력', async () => {
    await createBtn.click();
    await page.getByRole('heading', { name: '제품 정보' }).waitFor({ state: 'visible' });

    const productName = process.env.E2E_PRODUCT_NAME || '초흡수 PVA 물걸레 스펀지';
    await page.getByLabel('제품 이름').fill(productName);
    await page.getByLabel('한 줄 소개').fill('3초 만에 물기 순삭, 자취방 필수템');
    await page.getByRole('radio', { name: '자취' }).click();

    const nextBtn = page.getByRole('button', { name: '다음' });
    await expect(nextBtn).toBeEnabled();
    await nextBtn.click();
  });

  await test.step('2/8 훅 유형 선택 (A 유형) 및 시나리오 생성', async () => {
    await page.getByRole('heading', { name: '유형 선택' }).waitFor({ state: 'visible' });

    const scenarioRespPromise = page.waitForResponse(
      (res) => res.url().includes('/scenarios') && res.request().method() === 'POST',
      { timeout: 60_000 },
    );
    await page.getByRole('button', { name: '시나리오 글 보기' }).click();
    const scenarioResp = await scenarioRespPromise;
    expect(scenarioResp.status()).toBe(200);
  });

  await test.step('3/8 시나리오 글 확인 및 그림 콘티 생성', async () => {
    await page.getByRole('heading', { name: '시나리오 글' }).waitFor({ state: 'visible' });
    const storyboardBtn = page.getByRole('button', { name: '그림으로 보기' });
    await expect(storyboardBtn).toBeEnabled({ timeout: 30_000 });

    const storyboardRespPromise = page.waitForResponse(
      (res) => res.url().includes('/storyboard') && res.request().method() === 'POST',
      { timeout: 90_000 },
    );
    await storyboardBtn.click();
    const storyboardResp = await storyboardRespPromise;
    expect(storyboardResp.status()).toBe(200);
  });

  await test.step('4/8 그림 콘티 이미지 로드 확인 및 촬영 가이드 생성', async () => {
    await page.getByRole('heading', { name: '그림 콘티' }).waitFor({ state: 'visible' });
    await page.waitForFunction(
      () => {
        const imgs = [...document.querySelectorAll('ol img')] as HTMLImageElement[];
        return imgs.length > 0 && imgs.every((img) => img.complete && img.naturalWidth > 0);
      },
      { timeout: 45_000 },
    );

    const guideRespPromise = page.waitForResponse(
      (res) => res.url().includes('/filming-guide') && res.request().method() === 'POST',
      { timeout: 60_000 },
    );
    await page.getByRole('button', { name: '촬영 가이드 받기' }).click();
    const guideResp = await guideRespPromise;
    expect(guideResp.status()).toBe(200);
  });

  await test.step('5/8 촬영 가이드 확인 및 영상 올리기 이동', async () => {
    await page.getByRole('heading', { name: '촬영 가이드' }).waitFor({ state: 'visible' });
    await page.waitForFunction(() => document.querySelectorAll('.n-shimmer').length === 0, {
      timeout: 20_000,
    });
    await page.getByRole('button', { name: '찍은 영상 올리기' }).click();
  });

  await test.step('6/8 영상 올리기 화면 도착 확인 (및 선택적 실렌더)', async () => {
    await page.getByRole('heading', { name: '영상 올리기' }).waitFor({ state: 'visible' });
    const renderBtn = page.getByRole('button', { name: '훅 붙여서 만들기' });
    await expect(renderBtn).toBeVisible();

    const uploadClipPath = process.env.E2E_UPLOAD_CLIP;
    if (uploadClipPath && fs.existsSync(uploadClipPath)) {
      await page.locator('input[type="file"]').setInputFiles(uploadClipPath);
      await expect(renderBtn).toBeEnabled({ timeout: 20_000 });
      await renderBtn.click();

      const viewVideoBtn = page.getByRole('button', { name: '영상 보러 가기' });
      await viewVideoBtn.waitFor({ state: 'visible', timeout: 180_000 });
      await viewVideoBtn.click();
      await page.getByRole('heading', { name: '짜잔, 영상 나왔어요' }).waitFor({ state: 'visible' });
    }
  });
});
