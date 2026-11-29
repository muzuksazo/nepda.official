import path from 'node:path';
import { readFileSync } from 'node:fs';
import {
  addLocalSessionCookie,
  completeLocalWizardToUpload,
  expect,
  mintIsolatedUser,
  test,
  waitRenderReviewReady,
} from './fixtures';

test('제품·촬영 가이드 · Presign 업로드 ffprobe 검증 (E2E-L10)', { tag: ['@owner-sangyoon', '@wizard', '@media', '@local'] }, async ({
  context,
  page,
  localEnv,
}) => {
  const iso = mintIsolatedUser(localEnv, { credits: 100, name: '업로드 검증 테스터' });
  await addLocalSessionCookie(context, iso.token);

  await test.step('1. API 계약 검증: /v1/product-info 캐시 · /v1/uploads/presign 401 가드 · 2초/스푸핑 거절', async () => {
    const headers = { Cookie: `napda_session=${iso.token}`, 'Content-Type': 'application/json' };
    const product = { name: '초흡수 PVA 물걸레 스펀지', category: 'living', verified_facts: ['물기 즉시 흡수'] };

    const pi1 = await page.request.post(`${localEnv.backendUrl}/v1/product-info`, {
      headers,
      data: { product },
    });
    expect(pi1.status()).toBe(200);
    const pi1Json = (await pi1.json()) as { product_info_id: string };

    const pi2 = await page.request.post(`${localEnv.backendUrl}/v1/product-info`, {
      headers,
      data: { product },
    });
    expect(pi2.status()).toBe(200);
    const pi2Json = (await pi2.json()) as { cached: boolean; product_info_id: string };
    expect(pi2Json.cached).toBe(true);
    expect(pi2Json.product_info_id).toBe(pi1Json.product_info_id);

    const noAuthPre = await page.request.post(`${localEnv.backendUrl}/v1/uploads/presign`, {
      headers: { Cookie: '', 'Content-Type': 'application/json' },
      data: { object_key: 'uploads/someone/p1/a.mp4', content_type: 'video/mp4' },
    });
    expect(noAuthPre.status()).toBe(401);

    const prj = await page.request.post(`${localEnv.backendUrl}/v1/projects`, {
      headers,
      data: { product, selected_types: ['A'], flow_mode: 'guide_first' },
    });
    expect(prj.status()).toBe(201);
    const pid = ((await prj.json()) as { project_id: string }).project_id;

    const preShort = await page.request.post(`${localEnv.backendUrl}/v1/uploads/presign`, {
      headers,
      data: { object_key: `uploads/${iso.userId}/${pid}/shot_01_short.mp4`, content_type: 'video/mp4' },
    });
    expect(preShort.status()).toBe(200);
    const preShortJson = (await preShort.json()) as { upload_url: string; object_key: string };
    const putUrl = preShortJson.upload_url.startsWith('/')
      ? `${localEnv.backendUrl}${preShortJson.upload_url}`
      : preShortJson.upload_url;
    const shortBytes = readFileSync(localEnv.shortMp4);
    const putRes = await page.request.put(putUrl, {
      headers: { Cookie: `napda_session=${iso.token}`, 'Content-Type': 'video/mp4' },
      data: shortBytes,
    });
    expect([200, 201, 204]).toContain(putRes.status());

    const badCmp = await page.request.post(`${localEnv.backendUrl}/v1/projects/${pid}/uploads/complete`, {
      headers,
      data: { clips: [{ shot_no: 1, object_key: preShortJson.object_key, file_size_bytes: shortBytes.length }] },
    });
    expect(badCmp.status()).toBe(400);
    expect(await badCmp.text()).toContain('INVALID_UPLOAD_LIMIT');
  });

  await test.step('2. UI 1/8 → 6/8 진입 후 2초 짧은 영상 업로드 거절 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    await page.getByRole('button', { name: /남은 크레딧 100/ }).waitFor({ state: 'visible' });

    await completeLocalWizardToUpload(page, {
      productName: '초흡수 PVA 물걸레 스펀지',
      intro: '물기를 순식간에 빨아들이는 3초 흡수력',
    });

    await page.locator('input[type="file"]').setInputFiles(localEnv.shortMp4);
    await page.getByText(path.basename(localEnv.shortMp4)).waitFor({ state: 'visible' });

    const cmpPromise = page.waitForResponse(
      (r) => r.url().includes('/uploads/complete') && r.request().method() === 'POST',
      { timeout: 30_000 },
    );
    await page.getByRole('button', { name: '훅 붙여서 만들기' }).click();
    const cmpRes = await cmpPromise;
    expect(cmpRes.status()).toBe(400);
    await page.getByRole('heading', { name: '이 영상으론 못 굽겠어요' }).waitFor({ state: 'visible', timeout: 15_000 });
  });

  await test.step('3. 다른 영상 올리기 → 정상 8.5초 영상 통과 및 7/8 결과 확인', async () => {
    await page.getByRole('button', { name: '다른 영상 올리기' }).click();
    await page.getByRole('heading', { name: '영상 올리기' }).waitFor({ state: 'visible' });

    await page.locator('input[type="file"]').setInputFiles(localEnv.validMp4);
    await page.getByText(path.basename(localEnv.validMp4)).waitFor({ state: 'visible' });

    const cmp2Promise = page.waitForResponse(
      (r) => r.url().includes('/uploads/complete') && r.request().method() === 'POST',
      { timeout: 30_000 },
    );
    const rndPromise = page.waitForResponse(
      (r) => r.url().includes('/renders') && r.request().method() === 'POST',
      { timeout: 40_000 },
    );
    await page.getByRole('button', { name: '훅 붙여서 만들기' }).click();
    expect((await cmp2Promise).status()).toBe(200);
    expect((await rndPromise).status()).toBe(202);

    await waitRenderReviewReady(page);
  });
});
