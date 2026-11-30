import {
  addLocalSessionCookie,
  completeLocalWizardToUpload,
  expect,
  mintIsolatedUser,
  test,
  waitRenderReviewReady,
} from './fixtures';

// 1) 만드는 중 화면이 지어낸 남은 시간·퍼센트 대신 "보통 걸리는 시간 + 지난 시간"을 보여 주는지
// 2) 썸네일을 고르기 전의 영상에는 표지가 없고, 8/8 에서 고친 뒤 "완료"를 누르면 표지가 붙은 다음에 넘어가는지
test(
  '만드는 중 시간 안내 · 표지는 고른 뒤에만 붙고 완료가 끝까지 기다림 · 내 영상 카드 재생 · 어드민 대기 시간',
  { tag: ['@owner-me', '@owner-sangyoon', '@wizard', '@media', '@local'] },
  async ({ context, page, localEnv }) => {
    const iso = mintIsolatedUser(localEnv, { credits: 100, name: '시간·표지 테스터' });
    await addLocalSessionCookie(context, iso.token);
    const headers = { Cookie: `napda_session=${iso.token}` };
    const deliverables = async (projectId: string) => {
      const res = await page.request.get(`${localEnv.backendUrl}/v1/projects/${projectId}/deliverables`, { headers });
      expect(res.status()).toBe(200);
      return (await res.json()) as { video: { duration_sec: number }; thumbnail: { headline_lines: string[] } };
    };

    await page.goto(`${localEnv.frontendUrl}/`, { waitUntil: 'networkidle' });
    // 화면이 예상 시간을 서버에 묻는지, 받은 문구를 그대로 보여 주는지 본다
    const estimateResponses: { status: number; label: string; source: string }[] = [];
    page.on('response', (res) => {
      if (!res.url().includes('/v1/render-time-estimate')) return;
      void res
        .json()
        .then((body: { label: string; source: string }) =>
          estimateResponses.push({ status: res.status(), label: body.label, source: body.source }),
        )
        .catch(() => undefined);
    });

    const projectId = await completeLocalWizardToUpload(page, {
      productName: '초흡수 PVA 물걸레 스펀지',
      intro: '3초 만에 물기 순삭, 자취방 필수템',
    });

    let estimateLabel = '';
    await test.step('6/8 서버에 예상 시간을 묻고, 실측이 부족하면 기본 문구를 받음', async () => {
      await page.locator('input[type="file"]').setInputFiles(localEnv.validMp4);
      await expect(page.getByRole('button', { name: '훅 붙여서 만들기' })).toBeEnabled({ timeout: 20_000 });
      await expect(page.getByText('2~3분')).toHaveCount(0);
      await expect.poll(() => estimateResponses.length, { timeout: 10_000 }).toBeGreaterThan(0);
      const estimate = estimateResponses[0];
      expect(estimate.status).toBe(200);
      // 같은 실행에서 앞 테스트가 영상을 5편 넘게 완성하면 실측 문구, 그보다 적으면 기본 문구("보통 5~10분")가 온다.
      // 어느 쪽이든 화면은 서버가 준 문구를 그대로 보여 줘야 한다
      expect(['default', 'measured_all', 'measured_type']).toContain(estimate.source);
      if (estimate.source === 'default') expect(estimate.label).toBe('보통 5~10분');
      expect(estimate.label).toMatch(/^보통 \d+(~\d+)?분(쯤)?$/);
      // 영상 올리기 화면의 "얼마나 걸려요?" 카드는 655452b 에서 빠졌다. 문구는 만드는 중 화면에서 확인한다
      estimateLabel = estimate.label;
      test.info().annotations.push({ type: 'render_estimate', description: `${estimate.label} (${estimate.source})` });
    });

    await test.step('만드는 중: 보통 걸리는 시간과 지난 시간, 지어낸 남은 시간·퍼센트 없음', async () => {
      await page.getByRole('button', { name: '훅 붙여서 만들기' }).click();
      // 서버가 준 문구를 그대로 쓴다
      await expect(page.getByText(new RegExp(`${estimateLabel} 걸려요\\. \\d+초 지났어요\\.`))).toBeVisible({ timeout: 20_000 });
      // 만드는 중인 바로 그 순간의 화면을 본다 (로컬 렌더는 금방 끝나 완료 화면으로 바뀐다)
      const snapshot = await page.evaluate(() => ({
        text: document.body.innerText,
        progressbars: document.querySelectorAll('[role="progressbar"][aria-label="영상 만드는 진행률"]').length,
        running: document.body.innerText.includes('냅다곰이 영상 굽는 중'),
      }));
      await page.screenshot({ path: test.info().outputPath('01_generating.png') });
      expect(snapshot.running).toBe(true);
      expect(snapshot.progressbars).toBe(0);
      expect(snapshot.text).not.toMatch(/남았어요|앞에 1개가 먼저|\d+%/);
    });

    let before = 0;
    await test.step('7/8: 썸네일을 고르기 전의 영상에는 표지가 없음', async () => {
      await waitRenderReviewReady(page);
      const first = await deliverables(projectId);
      before = first.video.duration_sec;
      const again = await deliverables(projectId);
      expect(again.video.duration_sec).toBeCloseTo(before, 2);
      test.info().annotations.push({ type: 'duration_before_cover', description: String(before) });
    });

    await test.step('8/8: 글자를 고치고 완료 → 표지 붙는 동안 기다린 뒤 내 영상으로 이동', async () => {
      await page.getByRole('button', { name: '썸네일 만들기' }).click();
      await page.getByRole('heading', { name: '썸네일·내려받기' }).waitFor({ state: 'visible', timeout: 15_000 });
      await expect(page.getByText('고른 썸네일이 영상 맨 앞 표지로 붙어요.', { exact: false })).toBeVisible();
      await page.getByPlaceholder('예: 3초 만에 물기 순삭').fill('표지 바꿈 테스트');

      const applied = page.waitForResponse(
        (r) => r.url().includes(`/v1/projects/${projectId}/thumbnail`) && r.request().method() === 'POST',
        { timeout: 120_000 },
      );
      await page.getByRole('button', { name: '완료 · 내 영상 보기' }).click();
      // 표지를 붙이는 동안에는 아직 8/8 화면에 머문다
      await expect(page.getByRole('heading', { name: '썸네일·내려받기' })).toBeVisible();
      expect((await applied).status()).toBe(200);
      await expect(page.getByRole('heading', { name: '내 영상' })).toBeVisible({ timeout: 30_000 });

      const after = await deliverables(projectId);
      test.info().annotations.push({ type: 'duration_after_cover', description: String(after.video.duration_sec) });
      expect(after.video.duration_sec - before).toBeCloseTo(0.4, 1);
      expect(after.thumbnail.headline_lines.join(' ')).toContain('표지 바꿈');
    });

    await test.step('내 영상: 완료 카드의 재생을 누르면 영상이 실제로 재생되고, 뒤로 가면 내 영상으로 돌아옴', async () => {
      const playBtn = page.getByRole('button', { name: '초흡수 PVA 물걸레 스펀지 재생' }).first();
      await expect(playBtn).toBeVisible({ timeout: 20_000 });
      await playBtn.click();
      await page.getByRole('heading', { name: '영상 확인' }).waitFor({ state: 'visible', timeout: 15_000 });
      const video = page.locator('video').first();
      await video.waitFor({ state: 'visible', timeout: 15_000 });
      await expect
        .poll(() => video.evaluate((v: HTMLVideoElement) => ({ paused: v.paused, err: v.error?.code ?? null })), {
          timeout: 20_000,
        })
        .toEqual({ paused: false, err: null });
      await expect
        .poll(() => video.evaluate((v: HTMLVideoElement) => v.currentTime), { timeout: 20_000 })
        .toBeGreaterThan(0.5);
      await page.screenshot({ path: test.info().outputPath('02_playing_from_card.png') });

      await page.getByRole('button', { name: '이전' }).click();
      await page.getByRole('heading', { name: '내 영상' }).waitFor({ state: 'visible' });
    });

    await test.step('어드민: 방금 만든 영상의 실제 대기 시간(만들기 시작 → 완성)이 집계되고 화면에 보임', async () => {
      const adminHeaders = { Cookie: `napda_session=${localEnv.adminToken}` };
      const res = await page.request.get(`${localEnv.backendUrl}/v1/admin/usage/summary?days=1&limit=50`, {
        headers: adminHeaders,
      });
      expect(res.status()).toBe(200);
      const wait = ((await res.json()) as {
        render_wait: {
          by_track: { track: string; count: number; median_sec: number; p90_sec: number }[];
          recent: { project_id: string; wait_sec: number; approx: boolean }[];
        };
      }).render_wait;
      const mine = wait.recent.find((r) => r.project_id === projectId);
      expect(mine, '방금 만든 프로젝트가 최근 완성 목록에 있어야 함').toBeTruthy();
      expect(mine!.approx).toBe(false);
      expect(mine!.wait_sec).toBeGreaterThan(0);
      const all = wait.by_track.find((t) => t.track === 'ALL')!;
      expect(all.count).toBeGreaterThanOrEqual(1);
      expect(all.p90_sec).toBeGreaterThanOrEqual(all.median_sec);
      test.info().annotations.push({ type: 'render_wait_sec', description: String(mine!.wait_sec) });

      const adminContext = await page.context().browser()!.newContext({ viewport: { width: 1280, height: 900 } });
      try {
        await addLocalSessionCookie(adminContext, localEnv.adminToken);
        const adminPage = await adminContext.newPage();
        await adminPage.goto(`${localEnv.frontendUrl}/admin`, { waitUntil: 'networkidle' });
        const section = adminPage.getByRole('region', { name: '사용자가 기다린 생성 시간' });
        await expect(section).toBeVisible({ timeout: 20_000 });
        await expect(section.getByRole('columnheader', { name: '보통 (중앙값)' })).toBeVisible();
        const allRow = section.getByRole('row').filter({ hasText: '전체' }).first();
        await expect(allRow).toContainText(/\d+초/);
        await section.scrollIntoViewIfNeeded();
        await adminPage.screenshot({ path: test.info().outputPath('03_admin_render_wait.png'), fullPage: true });
      } finally {
        await adminContext.close();
      }
    });
  },
);
