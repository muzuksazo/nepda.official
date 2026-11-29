import { readFileSync } from 'node:fs';
import {
  addLocalSessionCookie,
  createOrderAndCreditViaWebhook,
  expect,
  mintIsolatedUser,
  sendSignedWebhook,
  test,
} from './fixtures';

test('크레딧 가드(402) + Paddle 서명 웹훅 검증 & 적립 UI (E2E-L06)', { tag: ['@owner-me', '@billing', '@local'] }, async ({
  context,
  page,
  localEnv,
}) => {
  const iso = mintIsolatedUser(localEnv, { credits: 0, name: '빌링 E2E 테스터' });
  await addLocalSessionCookie(context, iso.token);

  await test.step('1. 0크레딧 유저 직접 렌더 요청 시 HTTP 402 INSUFFICIENT_CREDITS 가드 확인', async () => {
    const prjRes = await page.request.post(`${localEnv.backendUrl}/v1/projects`, {
      headers: { Cookie: `napda_session=${iso.token}` },
      data: {
        product: { name: '무크레딧 가드 테스트 제품', category: 'living', verified_facts: ['가드 검증'] },
        selected_types: ['A'],
        flow_mode: 'guide_first',
      },
    });
    expect(prjRes.status()).toBe(201);
    const prj = (await prjRes.json()) as { project_id: string };

    const preRes = await page.request.post(`${localEnv.backendUrl}/v1/uploads/presign`, {
      headers: { Cookie: `napda_session=${iso.token}` },
      data: { object_key: `uploads/${iso.userId}/${prj.project_id}/shot_01.mp4`, content_type: 'video/mp4' },
    });
    expect(preRes.status()).toBe(200);
    const pre = (await preRes.json()) as { upload_url: string; object_key: string };
    const putUrl = pre.upload_url.startsWith('/') ? `${localEnv.backendUrl}${pre.upload_url}` : pre.upload_url;
    const bytes = readFileSync(localEnv.validMp4);
    const putRes = await page.request.put(putUrl, {
      headers: { Cookie: `napda_session=${iso.token}`, 'Content-Type': 'video/mp4' },
      data: bytes,
    });
    expect([200, 201, 204]).toContain(putRes.status());

    const cmpRes = await page.request.post(`${localEnv.backendUrl}/v1/projects/${prj.project_id}/uploads/complete`, {
      headers: { Cookie: `napda_session=${iso.token}` },
      data: { clips: [{ shot_no: 1, object_key: pre.object_key, file_size_bytes: bytes.length }] },
    });
    expect(cmpRes.status()).toBe(200);

    const rndRes = await page.request.post(`${localEnv.backendUrl}/v1/projects/${prj.project_id}/renders`, {
      headers: { Cookie: `napda_session=${iso.token}` },
      data: { selected_type: 'A', skip_drafts: true, resolution: '720p', dry_run: false },
    });
    expect(rndRes.status()).toBe(402);
    expect(await rndRes.text()).toContain('INSUFFICIENT_CREDITS');
  });

  await test.step('2. 변조된 Paddle 웹훅 서명 차단 (401) 확인', async () => {
    const tampered = sendSignedWebhook(localEnv, {
      eventId: `evt_bad_${Date.now()}`,
      orderId: 'ord_tampered',
      transactionId: 'txn_tampered',
      userId: iso.userId,
      tampered: true,
    });
    expect([401, 403]).toContain(tampered.status);
  });

  await test.step('3. 정상 HMAC-SHA256 서명 웹훅 적립 (0 → 100) 및 홈 UI 반영 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    const badgeBefore = page.getByRole('button', { name: /남은 크레딧/ });
    await badgeBefore.waitFor({ state: 'visible' });
    expect(await badgeBefore.innerText()).toContain('0');

    const wh = createOrderAndCreditViaWebhook(localEnv, {
      eventId: `evt_ok_${Date.now()}`,
      userId: iso.userId,
    });
    expect(wh.status).toBe(200);
    expect((wh.body as { received?: boolean }).received).toBe(true);
    expect((wh.body as { credited?: boolean }).credited).toBe(true);

    await page.reload({ waitUntil: 'networkidle' });
    await page.getByRole('button', { name: /남은 크레딧 100/ }).waitFor({ state: 'visible', timeout: 10_000 });
  });
});
