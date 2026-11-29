import fs from 'node:fs';
import path from 'node:path';
import { chromium } from 'playwright';

const baseUrl = process.env.E2E_BASE_URL || 'https://napda.vercel.app';
const authDir = path.resolve(import.meta.dirname, '.playwright');
const authFile = path.join(authDir, 'auth.json');

async function main() {
  fs.mkdirSync(authDir, { recursive: true });
  const browser = await chromium.launch({ headless: false });
  const context = await browser.newContext({ viewport: { width: 430, height: 932 } });
  const page = await context.newPage();

  console.log(`\n[NAPDA Auth] 브라우저가 열렸습니다: ${baseUrl}`);
  console.log('[NAPDA Auth] Google 로그인을 완료해 주세요 (최대 3분 대기)...\n');

  await page.goto(baseUrl, { waitUntil: 'domcontentloaded' });

  const startBtn = page.getByRole('button', { name: /시작/ }).first();
  if (await startBtn.isVisible({ timeout: 5_000 }).catch(() => false)) {
    await startBtn.click().catch(() => {});
  }

  await page
    .locator('button[aria-label="탐색"], button:has-text("영상 만들기")')
    .first()
    .waitFor({ state: 'visible', timeout: 180_000 });

  await context.storageState({ path: authFile });
  console.log(`[NAPDA Auth] 로그인 세션이 저장되었습니다: ${authFile}`);
  await browser.close();
}

main().catch((err) => {
  console.error('[NAPDA Auth] 세션 저장 실패:', err?.message || err);
  process.exit(1);
});
