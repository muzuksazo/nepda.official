import { expect, test } from '@playwright/test';
import type { StagingHealth } from './fixtures';

// 과금 0원: 상태 조회만 한다. 과금 스펙을 돌리기 전에 staging 이 운영과 같은 조건인지 확인한다.
test(
  'staging 사전 점검: 라운드로빈 계정 2개 이상 · A/B/C 작업자 · 키 준비',
  { tag: ['@owner-me', '@smoke', '@staging'] },
  async ({ request, baseURL }) => {
    expect(new URL(baseURL!).hostname).toMatch(/staging/);

    const res = await request.get('/health');
    expect(res.status()).toBe(200);
    const health = (await res.json()) as StagingHealth;

    await test.step('1. 서버 상태 ok · Vertex AI · R2 저장소', async () => {
      expect(health.status).toBe('ok');
      expect(health.auth_mode).toBe('vertex_ai');
      expect(health.storage_backend).toBe('r2');
    });

    await test.step('2. 훅 파이프라인 준비 완료 (problems 0건)', async () => {
      expect(health.hookpipe.problems).toEqual([]);
      expect(health.hookpipe.ready).toBe(true);
    });

    await test.step('3. Vertex 라운드로빈: 계정 2개 이상', async () => {
      expect(health.hookpipe.config.vertex_routing_mode).toBe('round_robin');
      const profiles = health.hookpipe.config.vertex_profiles ?? [];
      expect(profiles.length).toBeGreaterThanOrEqual(2);
      expect(new Set(profiles.map((p) => p.project)).size).toBe(profiles.length);
    });

    await test.step('4. A/B/C 작업자와 Gemini · Inworld 키', async () => {
      expect(health.hookpipe.workers).toMatchObject({ a: true, b: true, c: true });
      expect(health.hookpipe.keys).toMatchObject({ gemini: true, inworld: true });
    });

    await test.step('5. 결제는 Paddle 샌드박스 설정으로 응답', async () => {
      const billing = await request.get('/v1/billing/config');
      expect(billing.status()).toBe(200);
      const body = (await billing.json()) as { provider?: string; packages?: unknown[] };
      expect(body.provider).toBe('paddle');
      expect(body.packages?.length).toBe(3);
    });
  },
);
