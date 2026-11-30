import { readFileSync } from 'node:fs';
import { addLocalSessionCookie, expect, mintIsolatedUser, test } from './fixtures';

test('썸네일 4종 안전 영역 · 서명 URL Range 스트리밍 · 변조 차단 (E2E-L12)', { tag: ['@owner-sangyoon', '@media', '@local'] }, async ({
  context,
  page,
  localEnv,
}) => {
  const iso = mintIsolatedUser(localEnv, { credits: 100, name: '미디어 딜리버리 테스터' });
  await addLocalSessionCookie(context, iso.token);
  const headers = { Cookie: `napda_session=${iso.token}`, 'Content-Type': 'application/json' };

  let projectId = '';

  await test.step('1. 자체 완결 렌더 준비 (프로젝트 생성 → 업로드 → 렌더 완료 대기)', async () => {
    const prjRes = await page.request.post(`${localEnv.backendUrl}/v1/projects`, {
      headers,
      data: {
        product: { name: '초흡수 PVA 미디어 테스트', category: 'living', verified_facts: ['물기 즉시 흡수'] },
        selected_types: ['A'],
        flow_mode: 'guide_first',
      },
    });
    expect(prjRes.status()).toBe(201);
    projectId = ((await prjRes.json()) as { project_id: string }).project_id;

    const preRes = await page.request.post(`${localEnv.backendUrl}/v1/uploads/presign`, {
      headers,
      data: { object_key: `uploads/${iso.userId}/${projectId}/shot_01.mp4`, content_type: 'video/mp4' },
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

    const cmpRes = await page.request.post(`${localEnv.backendUrl}/v1/projects/${projectId}/uploads/complete`, {
      headers,
      data: { clips: [{ shot_no: 1, object_key: pre.object_key, file_size_bytes: bytes.length }] },
    });
    expect(cmpRes.status()).toBe(200);

    const rndRes = await page.request.post(`${localEnv.backendUrl}/v1/projects/${projectId}/renders`, {
      headers,
      data: { selected_type: 'A', skip_drafts: true, resolution: '720p', dry_run: false },
    });
    expect(rndRes.status()).toBe(202);
    const jid = ((await rndRes.json()) as { job_id: string }).job_id;

    for (let i = 0; i < 60; i += 1) {
      const stRes = await page.request.get(`${localEnv.backendUrl}/v1/jobs/${jid}`, { headers });
      const stJson = (await stRes.json()) as { status?: string };
      if (stJson.status === 'DONE' || stJson.status === 'SUCCEEDED' || stJson.status === 'DELIVERABLE_READY') {
        break;
      }
      if (stJson.status === 'FAILED') {
        throw new Error(`Render job failed unexpectedly: ${JSON.stringify(stJson)}`);
      }
      await page.waitForTimeout(1000);
    }
  });

  await test.step('2. 서명 URL Range 206 스트리밍 및 변조 토큰 403 차단 검증', async () => {
    const delRes = await page.request.get(`${localEnv.backendUrl}/v1/projects/${projectId}/deliverables`, {
      headers,
    });
    expect(delRes.status()).toBe(200);
    const del = (await delRes.json()) as { video?: { stream_url?: string; download_url?: string } };
    const vUrl = del.video?.stream_url || del.video?.download_url;
    expect(vUrl).toBeTruthy();

    const full = vUrl!.startsWith('http') ? vUrl! : `${localEnv.backendUrl}${vUrl}`;
    const whole = await page.request.get(full, { headers: { Cookie: '' } });
    expect(whole.status()).toBe(200);

    const part = await page.request.get(full, { headers: { Cookie: '', Range: 'bytes=0-1023' } });
    expect(part.status()).toBe(206);
    expect((await part.body()).byteLength).toBe(1024);
    expect(part.headers()['content-range']).toMatch(/^bytes 0-1023\//);

    const parsed = new URL(full);
    const tok = decodeURIComponent(parsed.pathname.split('/v1/media/')[1] || '');
    const flip = (s: string, idx: number) => s.slice(0, idx) + (s[idx] === 'A' ? 'B' : 'A') + s.slice(idx + 1);
    const tamperedSig = await page.request.get(`${parsed.origin}/v1/media/${encodeURIComponent(flip(tok, tok.length - 3))}`);
    const tamperedBody = await page.request.get(`${parsed.origin}/v1/media/${encodeURIComponent(flip(tok, 6))}`);
    expect(tamperedSig.status()).toBe(403);
    expect(tamperedBody.status()).toBe(403);
  });

  await test.step('3. Storybook Figma 썸네일 4종 서버 렌더 및 1:1 안전 영역(safe_zone_1_1_ok=true) 검증', async () => {
    for (const style of ['pov-bar', 'serif-outline', 'white-label', 'invert-box'] as const) {
      const tRes = await page.request.post(`${localEnv.backendUrl}/v1/projects/${projectId}/thumbnail`, {
        headers,
        data: { headline_lines: ['3초 만에', '물기 순삭'], highlight_word: '순삭', style },
      });
      expect(tRes.status()).toBe(200);
      const tJson = (await tRes.json()) as { image_url?: string; safe_zone_1_1_ok?: boolean };
      expect(tJson.image_url).toBeTruthy();
      expect(tJson.safe_zone_1_1_ok).toBe(true);

      const imgUrl = tJson.image_url!.startsWith('http')
        ? tJson.image_url!
        : `${localEnv.backendUrl}${tJson.image_url}`;
      const imgRes = await page.request.get(imgUrl);
      expect(imgRes.status()).toBe(200);
      expect(imgRes.headers()['content-type']).toContain('image/png');
      expect((await imgRes.body()).byteLength).toBeGreaterThan(10_240);
    }
  });

  await test.step('4. 8/8 UI에서 안전 영역 보기 토글 및 7/8 영상 실제 재생 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    const card = page
      .locator('.n-project-wrap')
      .filter({ hasText: '완료' })
      .filter({ hasText: '초흡수 PVA 미디어 테스트' })
      .first();
    await card.scrollIntoViewIfNeeded();
    // 카드에는 이제 버튼이 둘이다: 썸네일의 재생, 오른쪽 아래의 다시 받기. 8/8 로 가는 것은 다시 받기다.
    await card.getByRole('button', { name: /다시 받기$/ }).click();

    await page.getByRole('heading', { name: '썸네일·내려받기' }).waitFor({ state: 'visible', timeout: 15_000 });
    await page.waitForFunction(
      () => {
        const imgs = [...document.querySelectorAll('.n-thumb-option__frame img')] as HTMLImageElement[];
        return imgs.length >= 4 && imgs.every((x) => x.complete && x.naturalWidth > 0);
      },
      { timeout: 20_000 },
    );

    const sz = page.getByRole('switch', { name: '안전 영역 보기' });
    await sz.click();
    expect(await sz.getAttribute('aria-checked')).toBe('true');
    await page.getByText('넘으면 안 되는 릴스 UI 영역').first().waitFor({ state: 'visible' });
    await sz.click();

    await page.getByRole('button', { name: '이전' }).click();
    await page.locator('video').first().waitFor({ state: 'visible', timeout: 15_000 });
    const ready = await page.evaluate(async () => {
      const v = document.querySelector('video');
      if (!v) return false;
      if (v.readyState < 1) {
        await new Promise((r) => {
          v.onloadedmetadata = r;
          setTimeout(r, 10_000);
        });
      }
      return v.readyState >= 1 && v.videoWidth > 0;
    });
    expect(ready).toBe(true);
  });
});
