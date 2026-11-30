import { execFileSync } from 'node:child_process';
import path from 'node:path';
import { test as base, expect, type BrowserContext } from '@playwright/test';

const FRONTEND_DIR = path.resolve(import.meta.dirname, '../..');
const REPO_ROOT = path.resolve(FRONTEND_DIR, '..');
const PYTHON_BIN = process.env.E2E_PYTHON_BIN || path.join(REPO_ROOT, '.venv/bin/python');
const MINT_SCRIPT = path.join(import.meta.dirname, 'mint_staging_session.py');

export const STAGING_URL = process.env.E2E_STAGING_URL || 'https://napda-staging.vercel.app';

/** 오래 걸리는 생성 API 는 Vercel 프록시 시간 제한에 걸리므로 staging 백엔드로 직접 보낸다. */
export const STAGING_API_URL =
  process.env.E2E_STAGING_API_URL || 'https://napda-backend-staging-pwdvuwrqfa-du.a.run.app';

/** 과금(실제 AI 호출) 스펙은 이 값이 1 일 때만 실행된다. 기본은 건너뜀. */
export const PAID_ALLOWED = process.env.E2E_ALLOW_PAID === '1';

/** 한 번의 과금 스펙이 넘으면 실패로 보는 원가 상한(USD). */
export const COST_CAP_USD = Number(process.env.E2E_COST_CAP_USD || '3.5');

export interface StagingUser {
  userId: string;
  email: string;
  token: string;
}

export interface StagingHealth {
  status: string;
  auth_mode: string;
  storage_backend: string;
  hookpipe: {
    ready: boolean;
    problems: string[];
    workers: Record<string, boolean>;
    keys: Record<string, boolean>;
    config: {
      vertex_routing_mode?: string;
      vertex_profiles?: { name: string; project: string; cooldown_sec_remaining: number }[];
      [key: string]: unknown;
    };
  };
}

/** staging 전용 시크릿으로 테스트 세션을 발급한다. 운영 주소에서는 쓰지 못하게 막는다. */
export function mintStagingUser(opts?: { userId?: string; email?: string }): StagingUser {
  if (!/staging/.test(new URL(STAGING_URL).hostname)) {
    throw new Error(`staging 주소가 아닙니다: ${STAGING_URL}`);
  }
  const userId = opts?.userId ?? process.env.E2E_STAGING_USER_ID ?? 'e2e-staging-smoke';
  const email = opts?.email ?? process.env.E2E_STAGING_EMAIL ?? `${userId}@napda.kr`;
  const out = execFileSync(PYTHON_BIN, [MINT_SCRIPT, '--user-id', userId, '--email', email], {
    cwd: REPO_ROOT,
    encoding: 'utf8',
    stdio: ['ignore', 'pipe', 'pipe'],
  });
  const parsed = JSON.parse(out) as { user_id: string; email: string; token: string };
  return { userId: parsed.user_id, email: parsed.email, token: parsed.token };
}

export async function addStagingSession(context: BrowserContext, user: StagingUser): Promise<void> {
  await context.addCookies([
    { name: 'napda_session', value: user.token, url: STAGING_URL, httpOnly: true, secure: true, sameSite: 'Lax' },
  ]);
  // 신규 사용자 온보딩(닉네임) 화면을 건너뛰고 홈으로 바로 간다.
  await context.addInitScript((uid) => {
    try {
      window.localStorage.setItem(`napda:onboarded:${uid}`, '1');
    } catch {
      // 저장소를 못 쓰면 온보딩 화면이 뜰 뿐이다.
    }
  }, user.userId);
}

export const test = base.extend<{ stagingUser: StagingUser }>({
  stagingUser: async ({ context }, use) => {
    const user = mintStagingUser();
    await addStagingSession(context, user);
    await use(user);
  },
});

export { expect };
