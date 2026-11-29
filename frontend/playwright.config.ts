import fs from 'node:fs';
import path from 'node:path';
import { defineConfig, devices } from '@playwright/test';

const authFile = path.resolve(import.meta.dirname, '.playwright/auth.json');

export default defineConfig({
  timeout: 180_000,
  expect: {
    timeout: 30_000,
  },
  fullyParallel: false,
  workers: 1,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: {
    viewport: { width: 430, height: 932 },
    trace: 'on',
    screenshot: 'on',
    video: 'on',
  },
  projects: [
    {
      name: 'live',
      testDir: './e2e/live',
      use: {
        ...devices['Desktop Chrome'],
        baseURL: process.env.E2E_BASE_URL || 'https://napda.vercel.app',
        viewport: { width: 430, height: 932 },
        ...(fs.existsSync(authFile) ? { storageState: authFile } : {}),
      },
    },
    {
      // 과금(실제 AI 호출) E2E 전용. 세션 쿠키가 기록에 남지 않도록 trace 는 끈다.
      name: 'staging',
      testDir: './e2e/staging',
      use: {
        ...devices['Desktop Chrome'],
        baseURL: process.env.E2E_STAGING_URL || 'https://napda-staging.vercel.app',
        viewport: { width: 430, height: 932 },
        trace: 'off',
      },
    },
    {
      name: 'local',
      testDir: './e2e/local',
      use: {
        ...devices['Desktop Chrome'],
        baseURL: 'http://127.0.0.1:15179',
        viewport: { width: 430, height: 932 },
      },
    },
  ],
});
