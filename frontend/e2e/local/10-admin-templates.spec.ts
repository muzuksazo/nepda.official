import { addLocalSessionCookie, expect, test } from './fixtures';

test.use({ viewport: { width: 1280, height: 900 } });

test('관리자 Track A 템플릿 10종 CRUD · 업로드 · 비활성 토글 · 삭제 (E2E-L14)', { tag: ['@owner-me', '@admin', '@local'] }, async ({
  context,
  page,
  localEnv,
}) => {
  await addLocalSessionCookie(context, localEnv.adminToken);

  const pageErrors: string[] = [];
  const badResponses: string[] = [];
  let deleteStarted = false;

  page.on('pageerror', (err) => pageErrors.push(String(err)));
  page.on('response', (res) => {
    const status = res.status();
    if (status >= 400) {
      if (deleteStarted && status === 404 && res.url().includes('/a_admin_e2e_test/video')) {
        return;
      }
      badResponses.push(`${status} ${res.request().method()} ${res.url().split('?')[0]}`);
    }
  });

  await test.step('1. /admin?tab=templates 진입 및 시드 10종 템플릿 · 비디오 미리보기 확인', async () => {
    await page.goto(`${localEnv.frontendUrl}/admin?tab=templates`, { waitUntil: 'networkidle' });
    const summaryEl = page.locator('.napda-tpl-summary');
    await summaryEl.waitFor({ state: 'visible', timeout: 15_000 });
    await page.waitForFunction(() => document.querySelectorAll('.napda-tpl-card').length === 10, null, {
      timeout: 15_000,
    });
    const initialSummary = (await summaryEl.innerText()).replace(/\s+/g, ' ').trim();
    expect(initialSummary).toContain('전체 10개');
    expect(initialSummary).toContain('활성 10개');

    const firstVideoSrc = await page.locator('.napda-tpl-card video').first().getAttribute('src');
    expect(firstVideoSrc).toContain('/v1/admin/templates/track-a/');
  });

  await test.step('2. 새 템플릿 업로드 (POST 201 → 전체 11개)', async () => {
    await page.getByRole('button', { name: '+ 새 템플릿 업로드' }).click();
    const modal = page.getByRole('dialog');
    await modal.waitFor({ state: 'visible' });

    await modal.getByLabel('템플릿 ID (선택)').fill('a_admin_e2e_test');
    await modal.getByLabel('제목 *').fill('관리자 업로드 테스트 템플릿');
    await modal.getByLabel('태그 (쉼표로 구분)').fill('테스트, 관리자');
    await modal.getByLabel('장면 설명 (Visual Summary) *').fill('Clean 3D physics upload test scene');
    await modal.getByLabel('기본 훅 자막 (한 줄당 1컷)').fill('첫 번째 테스트 훅\n두 번째 테스트 훅');
    await modal.locator('input[type="file"]').setInputFiles(localEnv.adminTplMp4);

    const postPromise = page.waitForResponse(
      (r) => r.url().includes('/v1/admin/templates/track-a') && r.request().method() === 'POST',
      { timeout: 20_000 },
    );
    await modal.getByRole('button', { name: '템플릿 업로드' }).click();
    expect((await postPromise).status()).toBe(201);
    await modal.waitFor({ state: 'hidden' });
    await page.waitForFunction(() => document.querySelectorAll('.napda-tpl-card').length === 11, null, {
      timeout: 15_000,
    });
  });

  await test.step('3. 제목·태그 수정 & 비활성화 토글 → 새로고침 영속성 확인', async () => {
    const testCard = page
      .locator('.napda-tpl-card')
      .filter({ has: page.locator('code', { hasText: 'a_admin_e2e_test' }) });
    await testCard.scrollIntoViewIfNeeded();

    await testCard.getByRole('button', { name: '수정' }).click();
    const editModal = page.getByRole('dialog');
    await editModal.waitFor({ state: 'visible' });
    await editModal.getByLabel('제목 *').fill('관리자 수정 완료 템플릿');
    await editModal.getByLabel('태그 (쉼표로 구분)').fill('테스트, 관리자, 수정됨');

    const patchEdit = page.waitForResponse(
      (r) => r.url().includes('/v1/admin/templates/track-a/a_admin_e2e_test') && r.request().method() === 'PATCH',
      { timeout: 15_000 },
    );
    await editModal.getByRole('button', { name: '변경 저장' }).click();
    expect((await patchEdit).status()).toBe(200);
    await editModal.waitFor({ state: 'hidden' });

    const patchToggle = page.waitForResponse(
      (r) => r.url().includes('/v1/admin/templates/track-a/a_admin_e2e_test') && r.request().method() === 'PATCH',
      { timeout: 15_000 },
    );
    await testCard.getByRole('button', { name: '비활성화' }).click();
    expect((await patchToggle).status()).toBe(200);

    await page.reload({ waitUntil: 'networkidle' });
    const summaryEl = page.locator('.napda-tpl-summary');
    await summaryEl.waitFor({ state: 'visible' });
    const summaryText = (await summaryEl.innerText()).replace(/\s+/g, ' ').trim();
    expect(summaryText).toContain('전체 11개');
    expect(summaryText).toContain('활성 10개');
    expect(summaryText).toContain('비활성 1개');
  });

  await test.step('4. 비활성 필터 확인 후 테스트 템플릿 삭제 (DELETE 200 → 10개 복귀)', async () => {
    await page.locator('.napda-tpl-toolbar-left').getByRole('button', { name: '비활성', exact: true }).click();
    const reloadedCard = page
      .locator('.napda-tpl-card')
      .filter({ has: page.locator('code', { hasText: 'a_admin_e2e_test' }) });
    await reloadedCard.getByRole('heading', { name: '관리자 수정 완료 템플릿' }).waitFor({ state: 'visible' });

    await reloadedCard.getByRole('button', { name: '삭제' }).click();
    const deleteDialog = page.getByRole('alertdialog');
    await deleteDialog.waitFor({ state: 'visible' });

    deleteStarted = true;
    const delPromise = page.waitForResponse(
      (r) => r.url().includes('/v1/admin/templates/track-a/a_admin_e2e_test') && r.request().method() === 'DELETE',
      { timeout: 15_000 },
    );
    await deleteDialog.getByRole('button', { name: '삭제하기' }).click();
    expect((await delPromise).status()).toBe(200);
    await deleteDialog.waitFor({ state: 'hidden' });

    await page.locator('.napda-tpl-toolbar-left').getByRole('button', { name: '전체', exact: true }).click();
    await page.waitForFunction(() => document.querySelectorAll('.napda-tpl-card').length === 10, null, {
      timeout: 15_000,
    });
    const finalSummary = (await page.locator('.napda-tpl-summary').innerText()).replace(/\s+/g, ' ').trim();
    expect(finalSummary).toContain('전체 10개');
    expect(finalSummary).toContain('활성 10개');
    expect(finalSummary).toContain('비활성 0개');

    expect(pageErrors).toEqual([]);
    expect(badResponses).toEqual([]);
  });
});
