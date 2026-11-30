import { request as playwrightRequest } from '@playwright/test';
import { PAID_ALLOWED, STAGING_API_URL, expect, test } from './fixtures';

// 과금 스펙 (약 0.5달러): 실제 Gemini 로 시나리오를 두 번 만들어 교체하고, 콘티를 만들고 다시 만든다.
// E2E-L09a (시나리오 기획 · 교체) 와 E2E-L09b (콘티 생성 · 조회 · 다시 만들기) 를 배포 서버 API 로 확인한다.
//   E2E_ALLOW_PAID=1 npm --prefix frontend run test:e2e:staging -- --grep "E2E-L09"
interface Scenario {
  scenario_id: string;
  type: string;
  hook_title: string;
  replacement_test_note?: string;
  beats: { narration?: string; caption?: string; visual?: string }[];
  storyboard_frames?: { beat_order: number; image_url: string; caption?: string }[];
  ad_spec?: { product_taboo_keywords?: string[] };
}
interface Project {
  project_id: string;
  selected_scenario_id?: string | null;
  scenarios: Scenario[];
}

test(
  'E2E-L09a · E2E-L09b: 시나리오 생성 → 교체 → 선택 → 콘티 생성 · 조회 · 다시 만들기 (staging API, 과금)',
  { tag: ['@owner-siwoo', '@wizard', '@paid', '@staging'] },
  async ({ stagingUser }) => {
    test.skip(!PAID_ALLOWED, '과금 스펙: E2E_ALLOW_PAID=1 일 때만 실행');
    test.setTimeout(15 * 60_000);
    expect(new URL(STAGING_API_URL).hostname).toMatch(/staging/);
    const api = await playwrightRequest.newContext({
      baseURL: STAGING_API_URL,
      extraHTTPHeaders: { Cookie: `napda_session=${stagingUser.token}` },
    });
    const plain = await playwrightRequest.newContext();
    const absolute = (url: string) => (url.startsWith('http') ? url : `${STAGING_API_URL}${url}`);
    const note = (type: string, description: string) => test.info().annotations.push({ type, description });
    let projectId = '';
    let first: Scenario;
    let second: Scenario;

    await test.step('1. 훅 유형 카탈로그에 A · B · C', async () => {
      const res = await api.get('/v1/hook-types');
      expect(res.status()).toBe(200);
      const text = JSON.stringify(await res.json());
      for (const t of ['"A"', '"B"', '"C"']) expect(text).toContain(t);
    });

    await test.step('2. 프로젝트 생성 (입력한 사실만 가진 제품)', async () => {
      const res = await api.post('/v1/projects', {
        data: {
          product: { name: '틈새 스펀지 블록', category: 'living', verified_facts: ['3초 만에 물기 순삭', '자취방 필수템'] },
          selected_types: ['B'],
          flow_mode: 'guide_first',
        },
      });
      expect(res.status()).toBe(201);
      projectId = ((await res.json()) as Project).project_id;
      note('project_id', projectId);
      note('user_id', stagingUser.userId);
    });

    const generate = async (): Promise<Project> => {
      const res = await api.post(`/v1/projects/${projectId}/scenarios`, {
        data: { types: ['B'], provider: 'google', count: 1 },
        timeout: 300_000,
      });
      expect(res.status()).toBe(200);
      const detail = await api.get(`/v1/projects/${projectId}`);
      expect(detail.status()).toBe(200);
      return (await detail.json()) as Project;
    };

    await test.step('3. B안 시나리오 1차 생성: 훅 제목 · 비트 · 교체 테스트 메모', async () => {
      const project = await generate();
      expect(project.scenarios.length).toBe(1);
      first = project.scenarios[0];
      expect(first.type).toBe('B');
      expect(first.hook_title.length).toBeGreaterThan(0);
      expect(first.beats.length).toBeGreaterThanOrEqual(3);
      expect((first.replacement_test_note ?? '').length).toBeGreaterThan(0);
      note('scenario_1', `${first.scenario_id} · ${first.hook_title}`);
    });

    await test.step('4. 훅 검수: 제품 이름 전체가 첫 비트 나레이션에 미리 나오지 않음', async () => {
      const opening = `${first.beats[0]?.narration ?? ''} ${first.beats[0]?.caption ?? ''}`;
      expect(opening).not.toContain('틈새 스펀지 블록');
      expect((first.ad_spec?.product_taboo_keywords ?? []).length).toBeGreaterThan(0);
    });

    await test.step('5. 교체: 한 번 더 생성하면 시나리오가 추가되고 내용이 다름', async () => {
      const project = await generate();
      expect(project.scenarios.length).toBe(2);
      second = project.scenarios.find((s) => s.scenario_id !== first.scenario_id)!;
      expect(second).toBeTruthy();
      expect(second.type).toBe('B');
      note('scenario_2', `${second.scenario_id} · ${second.hook_title}`);
      expect(JSON.stringify(second.beats)).not.toBe(JSON.stringify(first.beats));
    });

    await test.step('6. 두 번째 시나리오 선택 → 프로젝트에 반영', async () => {
      const res = await api.post(`/v1/projects/${projectId}/scenarios/${second.scenario_id}/select`);
      expect(res.status()).toBe(200);
      const project = (await (await api.get(`/v1/projects/${projectId}`)).json()) as Project;
      expect(project.selected_scenario_id).toBe(second.scenario_id);
    });

    const framesOf = async (): Promise<NonNullable<Scenario['storyboard_frames']>> => {
      const project = (await (await api.get(`/v1/projects/${projectId}`)).json()) as Project;
      return project.scenarios.find((s) => s.scenario_id === second.scenario_id)?.storyboard_frames ?? [];
    };
    let firstFrameUrls: string[] = [];

    await test.step('7. 콘티 생성 → 조회: 프레임 3장 이상, 이미지가 실제로 열림', async () => {
      const res = await api.post(`/v1/projects/${projectId}/scenarios/${second.scenario_id}/storyboard`, {
        data: { visual_style: 'default' },
        timeout: 420_000,
      });
      expect(res.status()).toBe(200);
      const frames = await framesOf();
      expect(frames.length).toBeGreaterThanOrEqual(3);
      firstFrameUrls = frames.map((f) => f.image_url);
      for (const frame of frames) {
        const url = absolute(frame.image_url);
        const img = await (url.startsWith(STAGING_API_URL) ? api : plain).get(url);
        expect(img.status()).toBe(200);
        expect(img.headers()['content-type'] ?? '').toContain('image/');
        expect((await img.body()).length).toBeGreaterThan(10_000);
      }
      note('storyboard_frames', String(frames.length));
    });

    await test.step('8. 콘티 다시 만들기: 같은 시나리오에 프레임이 유지되고 조회됨', async () => {
      const res = await api.post(`/v1/projects/${projectId}/scenarios/${second.scenario_id}/storyboard`, {
        data: { visual_style: 'default' },
        timeout: 420_000,
      });
      expect(res.status()).toBe(200);
      const frames = await framesOf();
      expect(frames.length).toBeGreaterThanOrEqual(3);
      const changed = frames.filter((f) => !firstFrameUrls.includes(f.image_url)).length;
      note('storyboard_regenerated', `${changed}/${frames.length} 장이 새 주소`);
    });

    await test.step('9. 다른 사용자는 이 프로젝트를 못 봄', async () => {
      const anon = await plain.get(`${STAGING_API_URL}/v1/projects/${projectId}`);
      expect([401, 403, 404]).toContain(anon.status());
    });

    await api.dispose();
    await plain.dispose();
  },
);
