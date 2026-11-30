import { Fragment, useCallback, useEffect, useRef, useState } from 'react';
import { NapdaApiError, customFetch } from '../api/mutator';
import type { ThemeSetting } from '../ui/NapdaProvider';
import { AdminAccountsPanel } from './AdminAccountsPanel';
import { AdminTemplatesPanel } from './AdminTemplatesPanel';
import './AdminUsagePage.css';

interface UsageTotals {
  total_calls: number;
  cache_hits: number;
  error_calls: number;
  project_count: number;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  thinking_tokens: number;
  estimated_cost_usd: number;
  unpriced_calls: number;
}

interface ProviderModelRow {
  provider: string;
  model: string;
  calls: number;
  cache_hits: number;
  project_count: number;
  input_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  media_unit: string | null;
  media_qty: number;
  unit_price_label: string;
  estimated_cost_usd: number;
  avg_cost_per_project_usd: number;
  unpriced_calls: number;
  avg_latency_ms: number;
}

interface StageRow {
  stage: string;
  stage_label?: string;
  output_description?: string;
  calls: number;
  cache_hits: number;
  project_count?: number;
  cached_tokens?: number;
  input_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  media_unit: string | null;
  media_qty: number;
  estimated_cost_usd: number;
  avg_calls_per_project?: number;
  avg_cost_per_call_usd?: number;
  avg_cost_per_project_usd?: number;
  cost_share_pct?: number;
  unpriced_calls: number;
  total_latency_ms?: number;
  avg_latency_ms: number;
  avg_latency_ms_per_project?: number;
  latency_share_pct?: number;
}

interface CycleUnitCostRow {
  track: string;
  label: string;
  project_count: number;
  completed_cycles: number;
  total_cost_usd: number;
  avg_cost_per_project_usd: number;
  completed_total_cost_usd: number;
  avg_cost_per_completed_cycle_usd: number | null;
  min_completed_cycle_cost_usd: number | null;
  max_completed_cycle_cost_usd: number | null;
  avg_calls_per_completed_cycle: number | null;
  avg_latency_ms_per_completed_cycle: number | null;
  avg_cached_tokens_per_project: number;
}

interface RenderWaitTrackRow {
  track: string;
  label: string;
  count: number;
  approx_count: number;
  avg_sec: number;
  median_sec: number;
  p90_sec: number;
  min_sec: number;
  max_sec: number;
  enough_samples: boolean;
}

interface RenderWaitSummary {
  by_track: RenderWaitTrackRow[];
  recent: Array<{
    job_id: string;
    project_id: string;
    track: string;
    started_at: string;
    completed_at: string;
    wait_sec: number;
    approx: boolean;
  }>;
  outcomes: { completed: number; failed: number; canceled: number; in_progress: number };
  min_samples_for_guidance: number;
}

interface ProjectUsageRow {
  project_id: string;
  product_name: string;
  project_status: string | null;
  user_email: string;
  hook_types: string[];
  providers: string[];
  models: string[];
  calls: number;
  cache_hits: number;
  input_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  video_sec: number;
  image_count: number;
  tts_chars: number;
  estimated_cost_usd: number;
  unpriced_calls: number;
  total_latency_ms: number;
  last_event_at: string;
  has_thumbnail?: boolean;
  thumbnail_url?: string | null;
  has_final_video?: boolean;
  storyboard_count?: number;
  hook_count?: number;
}

interface MatchedArtifact {
  kind: string;
  label: string;
  media_type: 'image' | 'video' | 'audio' | 'text' | string;
  preview_url?: string | null;
  download_url?: string | null;
  text_preview?: string | null;
  object_key?: string | null;
  is_exact?: boolean;
}

interface StageBreakdownChip {
  stage: string;
  stage_label: string;
  output_description: string;
  calls: number;
  cache_hits: number;
  estimated_cost_usd: number;
}

interface UsageEventRow {
  event_id: string;
  created_at: string;
  hook_type: string | null;
  stage: string;
  stage_label?: string;
  output_description?: string;
  step_name: string | null;
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  thinking_tokens: number;
  media_unit: string | null;
  media_qty: number | null;
  estimated_cost_usd: number | null;
  unit_price_label: string | null;
  latency_ms: number;
  cache_hit: boolean;
  status: string;
  billing_account?: string | null;
  gcp_project?: string | null;
  metadata?: Record<string, unknown>;
  matched_artifact?: MatchedArtifact | null;
}

interface BillingAccountRow {
  account_key: string;
  provider: string;
  account_name: string;
  gcp_project?: string | null;
  calls: number;
  cache_hits: number;
  project_count: number;
  input_tokens: number;
  output_tokens: number;
  thinking_tokens: number;
  video_sec: number;
  image_count: number;
  tts_chars: number;
  estimated_cost_usd: number;
  unpriced_calls: number;
  avg_latency_ms: number;
}

interface ConfiguredVertexProfile {
  name: string;
  project?: string | null;
  location?: string | null;
}

interface PricingRow {
  model: string;
  kind: string;
  input_usd_per_1m: number | null;
  output_usd_per_1m: number | null;
  per_unit_usd: number | null;
  unit: string;
  source: string;
}

interface AdminUsageSummaryResponse {
  days: number;
  totals: UsageTotals;
  by_cycle?: CycleUnitCostRow[];
  render_wait?: RenderWaitSummary | null;
  by_provider_model: ProviderModelRow[];
  by_stage: StageRow[];
  recent_projects: ProjectUsageRow[];
  by_billing_account?: BillingAccountRow[];
  vertex_routing_mode?: string;
  configured_vertex_profiles?: ConfiguredVertexProfile[];
  pricing_version: string;
  pricing_table: PricingRow[];
  usd_krw_rate: number | null;
  admin_actor: string;
  dev_open_admin: boolean;
}

interface AdminScenarioBeat {
  order?: number;
  role?: string;
  duration_sec?: number;
  narration?: string;
  caption?: string;
  visual?: string;
}

interface AdminScenarioArtifact {
  scenario_id?: string;
  type?: string;
  selected?: boolean;
  hook_title?: string;
  abstract_law?: string;
  genre?: string;
  hook_summary?: string;
  beats?: AdminScenarioBeat[];
  shooting_guide?: Record<string, unknown> | null;
  storyboard_frames?: Array<{
    beat_order?: number;
    image_url?: string | null;
    caption?: string | null;
  }>;
}

interface AdminProjectArtifacts {
  product?: {
    name?: string;
    category?: string;
    verified_facts?: string[];
  } | null;
  final_video?: {
    stream_url?: string | null;
    download_url?: string | null;
    raw_master_url?: string | null;
    clean_url?: string | null;
    srt_url?: string | null;
    duration_sec?: number | null;
    has_cover_intro?: boolean;
    cover_intro_sec?: number;
    voice?: string | null;
    job_id?: string | null;
    job_status?: string | null;
    warnings?: string[];
  } | null;
  thumbnail?: {
    image_url?: string | null;
    download_url?: string | null;
    style?: string | null;
    headline_lines?: string[];
    badge?: string | null;
    highlight_word?: string | null;
    has_video_with_cover?: boolean;
    safe_zone_1_1_ok?: boolean | null;
  } | null;
  scenarios?: AdminScenarioArtifact[];
  hooks?: Array<{
    hook_id: string;
    scenario_id?: string | null;
    status?: string | null;
    video_url?: string | null;
    audio_url?: string | null;
    srt_url?: string | null;
    scenario_json_url?: string | null;
    error?: string | null;
  }>;
  body?: {
    video_url?: string | null;
    srt_url?: string | null;
    audio_url?: string | null;
    duration_sec?: number | null;
    script?: {
      lines?: Array<{
        narration?: string;
        caption?: string;
        start?: number;
        duration?: number;
      }>;
    } | null;
  } | null;
  uploads?: Array<{
    clip_id?: string | null;
    filename?: string | null;
    duration_sec?: number | null;
    width?: number | null;
    height?: number | null;
    video_url?: string | null;
  }>;
}

interface ProjectUsageDetailResponse {
  project_id: string;
  events: UsageEventRow[];
  stage_breakdown?: StageBreakdownChip[];
  totals: UsageTotals & { total_latency_ms: number };
  artifacts?: AdminProjectArtifacts | null;
}

interface AdminErrorState {
  message: string;
  status: number | null;
}

function toAdminErrorState(err: unknown, fallback: string): AdminErrorState {
  if (err instanceof NapdaApiError) {
    return { message: err.message || fallback, status: err.status };
  }
  if (err instanceof Error) {
    return { message: err.message || fallback, status: null };
  }
  return { message: fallback, status: null };
}

const BEARER_STORAGE_KEY = 'napda_admin_bearer';
type AdminTab = 'usage' | 'templates' | 'accounts';

function readAdminTabFromUrl(): AdminTab {
  try {
    const tab = new URLSearchParams(window.location.search).get('tab');
    if (tab === 'templates') return 'templates';
    if (tab === 'accounts') return 'accounts';
    return 'usage';
  } catch {
    return 'usage';
  }
}

function fmtUsd(val: number | null | undefined, rate?: number | null): string {
  if (val === null || val === undefined) return '단가 미등록';
  const usdStr = `$${val.toFixed(4)}`;
  if (rate && rate > 0) {
    return `${usdStr} (약 ${Math.round(val * rate).toLocaleString()}원)`;
  }
  return usdStr;
}

function fmtWait(sec: number | null | undefined): string {
  if (sec === null || sec === undefined || !Number.isFinite(sec)) return '-';
  const total = Math.round(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return m > 0 ? `${m}분 ${s}초` : `${s}초`;
}

function fmtNum(val: number | null | undefined): string {
  return (val ?? 0).toLocaleString();
}

function fmtMedia(unit: string | null, qty: number | null): string {
  if (!unit || !qty) return '-';
  if (unit === 'sec') return `${qty.toFixed(1)}초`;
  if (unit === 'image') return `${Math.round(qty)}장`;
  if (unit === 'char') return `${Math.round(qty)}자`;
  return `${qty} ${unit}`;
}

function detectAdminEnv(): { label: 'PROD' | 'STAGING' | 'LOCAL'; cls: string } {
  try {
    const host = window.location.hostname.toLowerCase();
    if (host.includes('napda-staging') || host.includes('staging')) {
      return { label: 'STAGING', cls: 'is-staging' };
    }
    if (host === 'localhost' || host === '127.0.0.1') {
      return { label: 'LOCAL', cls: 'is-local' };
    }
  } catch {
    // ignore SSR/location errors
  }
  return { label: 'PROD', cls: 'is-prod' };
}

export function AdminUsagePage({
  themeMode,
  onThemeModeChange,
  userEmail,
}: {
  themeMode: ThemeSetting;
  onThemeModeChange: (next: ThemeSetting) => void;
  userEmail?: string;
}) {
  const adminEnv = detectAdminEnv();
  const autoExpandedRef = useRef<boolean>(false);
  const [activeTab, setActiveTab] = useState<AdminTab>(() => readAdminTabFromUrl());
  const [days, setDays] = useState<number>(30);
  const [bearerInput, setBearerInput] = useState<string>(() => {
    try {
      return window.sessionStorage.getItem(BEARER_STORAGE_KEY) ?? '';
    } catch {
      return '';
    }
  });
  const [appliedBearer, setAppliedBearer] = useState<string>(() => {
    try {
      return window.sessionStorage.getItem(BEARER_STORAGE_KEY) ?? '';
    } catch {
      return '';
    }
  });
  const [bearerRevision, setBearerRevision] = useState<number>(0);
  const [summary, setSummary] = useState<AdminUsageSummaryResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [errorState, setErrorState] = useState<AdminErrorState | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detailByProject, setDetailByProject] = useState<Record<string, ProjectUsageDetailResponse>>({});
  const [detailErrorByProject, setDetailErrorByProject] = useState<Record<string, AdminErrorState>>({});
  const [loadingDetailId, setLoadingDetailId] = useState<string | null>(null);
  const [showPricing, setShowPricing] = useState<boolean>(false);

  const authHeaders = useCallback((): HeadersInit | undefined => {
    const trimmed = appliedBearer.trim();
    return trimmed ? { Authorization: `Bearer ${trimmed}` } : undefined;
  }, [appliedBearer]);

  const fetchProjectDetail = useCallback(
    async (projectId: string) => {
      setLoadingDetailId(projectId);
      setDetailErrorByProject((prev) => {
        if (!(projectId in prev)) return prev;
        const next = { ...prev };
        delete next[projectId];
        return next;
      });
      try {
        const res = await customFetch<{ data: ProjectUsageDetailResponse; status: number }>(
          `/v1/admin/usage/projects/${encodeURIComponent(projectId)}`,
          { headers: authHeaders() },
        );
        setDetailByProject((prev) => ({ ...prev, [projectId]: res.data }));
      } catch (err) {
        setDetailErrorByProject((prev) => ({
          ...prev,
          [projectId]: toAdminErrorState(err, '상세 내역을 불러오지 못했습니다.'),
        }));
      } finally {
        setLoadingDetailId(null);
      }
    },
    [authHeaders],
  );

  const applySummaryData = useCallback(
    (next: AdminUsageSummaryResponse) => {
      setSummary(next);
      setDetailErrorByProject({});
      const projects = next.recent_projects || [];
      if (!autoExpandedRef.current && projects.length > 0) {
        const firstId = projects[0].project_id;
        autoExpandedRef.current = true;
        setExpandedId(firstId);
        void fetchProjectDetail(firstId);
        return;
      }
      setExpandedId((prev) => {
        if (!prev) return null;
        return projects.some((p) => p.project_id === prev) ? prev : null;
      });
    },
    [fetchProjectDetail],
  );

  const loadSummary = useCallback(async () => {
    setLoading(true);
    setErrorState(null);
    try {
      const res = await customFetch<{ data: AdminUsageSummaryResponse; status: number }>(
        `/v1/admin/usage/summary?days=${days}&limit=50`,
        { headers: authHeaders() },
      );
      applySummaryData(res.data);
    } catch (err) {
      setErrorState(toAdminErrorState(err, '사용량 데이터를 불러오지 못했습니다.'));
    } finally {
      setLoading(false);
    }
  }, [applySummaryData, authHeaders, days]);

  useEffect(() => {
    const onPopState = () => {
      setActiveTab(readAdminTabFromUrl());
    };
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  useEffect(() => {
    let active = true;
    const run = async () => {
      setLoading(true);
      setErrorState(null);
      try {
        const res = await customFetch<{ data: AdminUsageSummaryResponse; status: number }>(
          `/v1/admin/usage/summary?days=${days}&limit=50`,
          { headers: authHeaders() },
        );
        if (!active) return;
        applySummaryData(res.data);
      } catch (err) {
        if (!active) return;
        setErrorState(toAdminErrorState(err, '사용량 데이터를 불러오지 못했습니다.'));
      } finally {
        if (active) setLoading(false);
      }
    };
    void run();
    return () => {
      active = false;
    };
  }, [applySummaryData, authHeaders, days, bearerRevision]);

  const handleSelectTab = (next: AdminTab) => {
    setActiveTab(next);
    try {
      const url = new URL(window.location.href);
      url.searchParams.set('tab', next);
      window.history.replaceState(null, '', url.toString());
    } catch {
      // ignore history errors
    }
  };

  const handleSaveBearer = () => {
    const trimmed = bearerInput.trim();
    try {
      if (trimmed) window.sessionStorage.setItem(BEARER_STORAGE_KEY, trimmed);
      else window.sessionStorage.removeItem(BEARER_STORAGE_KEY);
    } catch {
      // ignore storage errors
    }
    setAppliedBearer(trimmed);
    setBearerRevision((n) => n + 1);
  };

  const handleToggleProject = async (projectId: string) => {
    if (expandedId === projectId) {
      setExpandedId(null);
      return;
    }
    setExpandedId(projectId);
    if (detailByProject[projectId]) return;
    await fetchProjectDetail(projectId);
  };

  const handleRefreshAfterStale = () => {
    autoExpandedRef.current = false;
    setExpandedId(null);
    setDetailByProject({});
    setDetailErrorByProject({});
    void loadSummary();
  };

  const totals = summary?.totals;
  const rate = summary?.usd_krw_rate ?? null;
  const allCycleRow = summary?.by_cycle?.find((row) => row.track === 'ALL');

  return (
    <div className="napda-admin">
      <div className="napda-admin-inner">
        <header className="napda-admin-header">
          <div>
            <div className="napda-admin-title-row">
              <h1 className="napda-admin-title">
                {activeTab === 'templates'
                  ? 'NAPDA A안 템플릿 관리'
                  : activeTab === 'accounts'
                    ? 'NAPDA 계정 · 내부 테스트 관리'
                    : 'NAPDA 사용량 · 단가 · A/B 텔레메트리'}
              </h1>
              <span className={`napda-admin-env-badge ${adminEnv.cls}`}>{adminEnv.label}</span>
            </div>
            <p className="napda-admin-sub">
              {summary
                ? `접속: ${summary.admin_actor}${summary.dev_open_admin ? ' (로컬 오픈 모드 — 운영 시 ADMIN_EMAILS 설정 필요)' : ''} · 단가 기준 ${summary.pricing_version}`
                : userEmail
                  ? `로그인 계정: ${userEmail}`
                  : '관리자 계정 또는 API Bearer Token 필요'}
            </p>
          </div>
          <div className="napda-admin-controls">
            {activeTab === 'usage' ? (
              <>
                {[7, 30, 90].map((d) => (
                  <button
                    key={d}
                    type="button"
                    className={`napda-admin-btn${days === d ? ' is-active' : ''}`}
                    onClick={() => setDays(d)}
                  >
                    {d}일
                  </button>
                ))}
                <button type="button" className="napda-admin-btn" onClick={() => void loadSummary()}>
                  새로고침
                </button>
              </>
            ) : null}
            <button
              type="button"
              className="napda-admin-btn"
              onClick={() => onThemeModeChange(themeMode === 'dark' ? 'light' : 'dark')}
            >
              {themeMode === 'dark' ? '라이트' : '다크'}
            </button>
            <a className="napda-admin-link" href="/?provider=anthropic">
              Claude 테스트 열기
            </a>
            <a className="napda-admin-link" href="/?provider=google">
              Gemini 테스트 열기
            </a>
            <a className="napda-admin-link" href="/">
              스튜디오로 돌아가기
            </a>
          </div>
        </header>

        <nav className="napda-admin-tabs" role="tablist" aria-label="관리자 메뉴">
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'usage'}
            className={`napda-admin-tab${activeTab === 'usage' ? ' is-active' : ''}`}
            onClick={() => handleSelectTab('usage')}
          >
            사용량 · 비용
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'templates'}
            className={`napda-admin-tab${activeTab === 'templates' ? ' is-active' : ''}`}
            onClick={() => handleSelectTab('templates')}
          >
            A안 템플릿 관리
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === 'accounts'}
            className={`napda-admin-tab${activeTab === 'accounts' ? ' is-active' : ''}`}
            onClick={() => handleSelectTab('accounts')}
          >
            계정 관리
          </button>
        </nav>

        <div className="napda-admin-bearer">
          <span className="napda-admin-sub" style={{ margin: 0 }}>
            Admin Bearer Token (선택 · `ADMIN_EMAILS` 로그인 대신 사용 시):
          </span>
          <input
            className="napda-admin-input"
            type="password"
            value={bearerInput}
            onChange={(e) => setBearerInput(e.target.value)}
            placeholder="API_BEARER_TOKEN 입력 후 적용"
          />
          <button type="button" className="napda-admin-btn" onClick={handleSaveBearer}>
            토큰 적용
          </button>
        </div>

        {activeTab === 'templates' ? (
          <AdminTemplatesPanel
            bearerToken={appliedBearer}
            reloadSignal={bearerRevision}
          />
        ) : activeTab === 'accounts' ? (
          <AdminAccountsPanel
            bearerToken={appliedBearer}
            reloadSignal={bearerRevision}
          />
        ) : (
          <>
        {errorState && (
          <div className="napda-admin-error">
            오류: {errorState.message}
            {(errorState.status === 401 || errorState.status === 403) &&
              ' (백엔드 `ADMIN_EMAILS`에 이메일 등록 또는 위 `API_BEARER_TOKEN`을 입력해 주세요.)'}
          </div>
        )}

        {loading && !summary ? (
          <div className="napda-admin-card">불러오는 중...</div>
        ) : null}

        {totals && (
          <section className="napda-admin-kpis">
            <div className="napda-admin-kpi">
              <div className="napda-admin-kpi-label">총 추정 비용 ({summary?.days}일)</div>
              <div className="napda-admin-kpi-val">{fmtUsd(totals.estimated_cost_usd, rate)}</div>
              <div className="napda-admin-kpi-note">
                단가 미등록 호출 {fmtNum(totals.unpriced_calls)}건 제외 합계
              </div>
            </div>
            <div className="napda-admin-kpi">
              <div className="napda-admin-kpi-label">총 API 호출 수</div>
              <div className="napda-admin-kpi-val">{fmtNum(totals.total_calls)}회</div>
              <div className="napda-admin-kpi-note">
                캐시 히트 {fmtNum(totals.cache_hits)}회 · 오류 {fmtNum(totals.error_calls)}회
              </div>
            </div>
            <div className="napda-admin-kpi">
              <div className="napda-admin-kpi-label">총 토큰 (입력 / 출력)</div>
              <div className="napda-admin-kpi-val">
                {fmtNum(totals.input_tokens)} / {fmtNum(totals.output_tokens)}
              </div>
              <div className="napda-admin-kpi-note">
                생각 토큰 {fmtNum(totals.thinking_tokens)} · 캐시 토큰 {fmtNum(totals.cached_tokens)}
              </div>
            </div>
            <div className="napda-admin-kpi">
              <div className="napda-admin-kpi-label">집계 프로젝트 수</div>
              <div className="napda-admin-kpi-val">{fmtNum(totals.project_count)}건</div>
              <div className="napda-admin-kpi-note">
                건당 평균{' '}
                {totals.project_count > 0
                  ? fmtUsd(totals.estimated_cost_usd / totals.project_count, rate)
                  : '$0.0000'}
                {allCycleRow &&
                  allCycleRow.completed_cycles > 0 &&
                  allCycleRow.avg_cost_per_completed_cycle_usd !== null && (
                    <>
                      {' · '}
                      <strong className="napda-admin-val-strong">
                        완성 {fmtNum(allCycleRow.completed_cycles)}사이클 평균{' '}
                        {fmtUsd(allCycleRow.avg_cost_per_completed_cycle_usd, rate)}
                      </strong>
                    </>
                  )}
              </div>
            </div>
          </section>
        )}

        {summary && (
          <section className="napda-admin-card" aria-label="사용자가 기다린 생성 시간">
            <div className="napda-admin-card-head">
              <h2 className="napda-admin-card-title">
                사용자가 기다린 생성 시간 (만들기 시작 → 완성 · 최근 {summary.days}일)
              </h2>
            </div>
            <p className="napda-admin-note">
              화면의 &lsquo;훅 붙여서 만들기&rsquo;를 누른 때부터 영상이 완성될 때까지의 실제 시간입니다. 대기열, 올린 영상 처리,
              편집, 저장까지 들어 있어 아래 표의 AI 호출 시간 합보다 깁니다.
              {summary.render_wait
                ? ` 완성 ${summary.render_wait.outcomes.completed}건 · 실패 ${summary.render_wait.outcomes.failed}건 · 중단 ${summary.render_wait.outcomes.canceled}건 · 진행 중 ${summary.render_wait.outcomes.in_progress}건.`
                : ''}
            </p>
            <div className="napda-admin-table-wrap">
              <table className="napda-admin-table">
                <thead>
                  <tr>
                    <th>유형</th>
                    <th className="num">완성 건수</th>
                    <th className="num">보통 (중앙값)</th>
                    <th className="num">길면 (10건 중 9건이 이 안)</th>
                    <th className="num">평균</th>
                    <th className="num">가장 짧음 ~ 가장 김</th>
                  </tr>
                </thead>
                <tbody>
                  {!summary.render_wait || summary.render_wait.by_track.length === 0 ? (
                    <tr>
                      <td colSpan={6}>이 기간에 완성된 생성이 없습니다.</td>
                    </tr>
                  ) : (
                    summary.render_wait.by_track.map((row) => (
                      <tr key={row.track} style={row.track === 'ALL' ? { fontWeight: 700 } : undefined}>
                        <td>
                          {row.label}
                          {!row.enough_samples ? ' (표본 적음)' : ''}
                        </td>
                        <td className="num">
                          {row.count}
                          {row.approx_count > 0 ? ` (추정 ${row.approx_count})` : ''}
                        </td>
                        <td className="num">{fmtWait(row.median_sec)}</td>
                        <td className="num">{fmtWait(row.p90_sec)}</td>
                        <td className="num">{fmtWait(row.avg_sec)}</td>
                        <td className="num">
                          {fmtWait(row.min_sec)} ~ {fmtWait(row.max_sec)}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            {summary.render_wait && summary.render_wait.by_track.some((r) => r.approx_count > 0) && (
              <p className="napda-admin-note">
                &lsquo;추정&rsquo;은 완성 시각을 따로 적기 전에 끝난 작업입니다. 마지막 갱신 시각으로 대신 계산했습니다.
              </p>
            )}
            {summary.render_wait && summary.render_wait.by_track.some((r) => !r.enough_samples) && (
              <p className="napda-admin-note">
                &lsquo;표본 적음&rsquo;은 완성 {summary.render_wait.min_samples_for_guidance}건 미만입니다. 사용자 화면의 예상 시간
                문구를 고칠 근거로 쓰기에는 부족합니다.
              </p>
            )}
          </section>
        )}

        {summary && (
          <section className="napda-admin-card">
            <div className="napda-admin-card-head">
              <h2 className="napda-admin-card-title">
                한 사이클당 평균 단가 (완성 영상 1편 기준 · 트랙별)
              </h2>
            </div>
            <div className="napda-admin-table-wrap">
              <table className="napda-admin-table">
                <thead>
                  <tr>
                    <th>트랙 구분</th>
                    <th className="num">완성 / 전체</th>
                    <th className="num">완성 1사이클 평균 단가</th>
                    <th className="num">최소 ~ 최대 (완성)</th>
                    <th className="num">전체 건당 평균</th>
                    <th className="num">사이클당 평균 호출</th>
                    <th className="num">사이클당 AI 호출 시간 합</th>
                  </tr>
                </thead>
                <tbody>
                  {!summary.by_cycle || summary.by_cycle.length === 0 ? (
                    <tr>
                      <td colSpan={7}>집계된 사이클 데이터가 없습니다.</td>
                    </tr>
                  ) : (
                    summary.by_cycle.map((row) => (
                      <tr
                        key={row.track}
                        className={row.track === 'ALL' ? 'napda-admin-cycle-all-row' : undefined}
                      >
                        <td>
                          <span className="napda-admin-badge">{row.track}</span>{' '}
                          <strong>{row.label}</strong>
                          {row.avg_cached_tokens_per_project > 0 && (
                            <div className="napda-admin-mono">
                              평균 캐시 {fmtNum(row.avg_cached_tokens_per_project)} tok
                            </div>
                          )}
                        </td>
                        <td className="num">
                          {fmtNum(row.completed_cycles)} / {fmtNum(row.project_count)}건
                        </td>
                        <td className="num">
                          {row.completed_cycles > 0 && row.avg_cost_per_completed_cycle_usd !== null ? (
                            <strong className="napda-admin-val-strong">
                              {fmtUsd(row.avg_cost_per_completed_cycle_usd, rate)}
                            </strong>
                          ) : (
                            '-'
                          )}
                        </td>
                        <td className="num">
                          {row.completed_cycles > 0 &&
                          row.min_completed_cycle_cost_usd !== null &&
                          row.max_completed_cycle_cost_usd !== null
                            ? `${fmtUsd(row.min_completed_cycle_cost_usd)} ~ ${fmtUsd(row.max_completed_cycle_cost_usd)}`
                            : '-'}
                        </td>
                        <td className="num">{fmtUsd(row.avg_cost_per_project_usd, rate)}</td>
                        <td className="num">
                          {row.completed_cycles > 0 && row.avg_calls_per_completed_cycle !== null
                            ? `${row.avg_calls_per_completed_cycle.toFixed(1)}회`
                            : '-'}
                        </td>
                        <td className="num">
                          {row.completed_cycles > 0 && row.avg_latency_ms_per_completed_cycle !== null
                            ? `${(row.avg_latency_ms_per_completed_cycle / 1000).toFixed(1)}s`
                            : '-'}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {summary && summary.by_billing_account && summary.by_billing_account.length > 0 && (
          <section className="napda-admin-card">
            <div className="napda-admin-card-head">
              <h2 className="napda-admin-card-title">
                계정(GCP 프로필)별 사용량 · 비용
                {summary.vertex_routing_mode ? ` (${summary.vertex_routing_mode})` : ''}
              </h2>
            </div>
            <div className="napda-admin-table-wrap">
              <table className="napda-admin-table">
                <thead>
                  <tr>
                    <th>계정 / 프로필</th>
                    <th>공급자</th>
                    <th className="num">호출(캐시)</th>
                    <th className="num">프로젝트</th>
                    <th className="num">입력 / 출력(+생각)</th>
                    <th>영상 · 이미지 · TTS</th>
                    <th className="num">추정 비용</th>
                    <th className="num">비중</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.by_billing_account.map((acc) => {
                    const totalCost = totals?.estimated_cost_usd ?? 0;
                    const sharePct =
                      totalCost > 0 ? `${((acc.estimated_cost_usd / totalCost) * 100).toFixed(1)}%` : '0.0%';
                    return (
                      <tr key={acc.account_key}>
                        <td>
                          <strong>
                            {acc.account_name === 'untracked'
                              ? '미분류 (구버전 호출)'
                              : acc.account_name}
                          </strong>
                          {acc.gcp_project && (
                            <div className="napda-admin-mono">{acc.gcp_project}</div>
                          )}
                        </td>
                        <td>
                          <span className={`napda-admin-badge is-${acc.provider}`}>{acc.provider}</span>
                        </td>
                        <td className="num">
                          {fmtNum(acc.calls)} ({fmtNum(acc.cache_hits)})
                        </td>
                        <td className="num">{fmtNum(acc.project_count)}</td>
                        <td className="num">
                          {fmtNum(acc.input_tokens)} / {fmtNum(acc.output_tokens + acc.thinking_tokens)}
                        </td>
                        <td>
                          {acc.video_sec > 0 ? `${acc.video_sec.toFixed(1)}s ` : ''}
                          {acc.image_count > 0 ? `${acc.image_count}장 ` : ''}
                          {acc.tts_chars > 0 ? `${acc.tts_chars}자` : ''}
                          {acc.video_sec === 0 && acc.image_count === 0 && acc.tts_chars === 0 ? '-' : ''}
                        </td>
                        <td className="num">{fmtUsd(acc.estimated_cost_usd, rate)}</td>
                        <td className="num">{sharePct}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {summary && (
          <section className="napda-admin-card">
            <div className="napda-admin-card-head">
              <h2 className="napda-admin-card-title">
                프로젝트(건당) 사용 내역 · 생성 산출물 — 행 클릭 시 영상·이미지·비용 매칭 확인
              </h2>
            </div>
            <div className="napda-admin-table-wrap">
              <table className="napda-admin-table">
                <thead>
                  <tr>
                    <th>프로젝트</th>
                    <th>산출물</th>
                    <th>사용자</th>
                    <th>유형</th>
                    <th>사용 모델</th>
                    <th className="num">호출</th>
                    <th className="num">입력/출력 토큰</th>
                    <th>영상 · 이미지 · TTS</th>
                    <th className="num">추정 비용</th>
                    <th className="num">누적 지연</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.recent_projects.length === 0 ? (
                    <tr>
                      <td colSpan={10}>최근 프로젝트 사용 기록이 없습니다.</td>
                    </tr>
                  ) : (
                    summary.recent_projects.map((p) => {
                      const isExpanded = expandedId === p.project_id;
                      const detail = detailByProject[p.project_id];
                      const detailError = detailErrorByProject[p.project_id];
                      return (
                        <Fragment key={p.project_id}>
                          <tr
                            className="napda-admin-row-btn"
                            onClick={() => void handleToggleProject(p.project_id)}
                          >
                            <td>
                              <strong>{p.product_name}</strong>
                              <div className="napda-admin-mono">{p.project_id}</div>
                            </td>
                            <td>
                              <div className="napda-admin-row-art-cell">
                                {p.thumbnail_url ? (
                                  <img
                                    className="napda-admin-row-thumb"
                                    src={p.thumbnail_url}
                                    alt={p.product_name}
                                  />
                                ) : null}
                                <div className="napda-admin-row-art-meta">
                                  <div className="napda-admin-row-art-badges">
                                    {p.has_final_video && (
                                      <span className="napda-admin-badge is-google">최종영상</span>
                                    )}
                                    {p.has_thumbnail && (
                                      <span className="napda-admin-badge is-inworld">썸네일</span>
                                    )}
                                    {(p.storyboard_count ?? 0) > 0 && (
                                      <span className="napda-admin-badge">콘티 {p.storyboard_count}장</span>
                                    )}
                                    {(p.hook_count ?? 0) > 0 && (
                                      <span className="napda-admin-badge">훅 {p.hook_count}건</span>
                                    )}
                                  </div>
                                  <span className="napda-admin-row-toggle">
                                    {isExpanded ? '산출물 접기 ▲' : '산출물 보기 ▼'}
                                  </span>
                                </div>
                              </div>
                            </td>
                            <td>{p.user_email || '-'}</td>
                            <td>{p.hook_types.join(', ') || '-'}</td>
                            <td className="napda-admin-mono">{p.models.join(', ')}</td>
                            <td className="num">
                              {fmtNum(p.calls)} ({fmtNum(p.cache_hits)})
                            </td>
                            <td className="num">
                              {fmtNum(p.input_tokens)} / {fmtNum(p.output_tokens + p.thinking_tokens)}
                            </td>
                            <td>
                              {p.video_sec > 0 ? `${p.video_sec.toFixed(1)}s ` : ''}
                              {p.image_count > 0 ? `${p.image_count}장 ` : ''}
                              {p.tts_chars > 0 ? `${p.tts_chars}자` : ''}
                              {p.video_sec === 0 && p.image_count === 0 && p.tts_chars === 0 ? '-' : ''}
                            </td>
                            <td className="num">{fmtUsd(p.estimated_cost_usd, rate)}</td>
                            <td className="num">{(p.total_latency_ms / 1000).toFixed(1)}s</td>
                          </tr>
                          {isExpanded && (
                            <tr>
                              <td colSpan={10} className="napda-admin-detail">
                                {loadingDetailId === p.project_id && !detail ? (
                                  <div>상세 이벤트 불러오는 중...</div>
                                ) : detailError && !detail ? (
                                  <div className="napda-admin-inline-error">
                                    <div>
                                      {detailError.status === 404 ? (
                                        <>
                                          해당 프로젝트(<span className="napda-admin-mono">{p.project_id}</span>)를 서버
                                          DB에서 찾을 수 없습니다. 이전 배포로 초기화된 기록이거나 삭제된 프로젝트일 수
                                          있습니다.
                                        </>
                                      ) : (
                                        <>상세 조회 오류: {detailError.message}</>
                                      )}
                                    </div>
                                    <div className="napda-admin-inline-error-actions">
                                      {detailError.status === 404 ? (
                                        <button
                                          type="button"
                                          className="napda-admin-btn"
                                          onClick={handleRefreshAfterStale}
                                        >
                                          목록 새로고침
                                        </button>
                                      ) : (
                                        <button
                                          type="button"
                                          className="napda-admin-btn"
                                          onClick={() => void fetchProjectDetail(p.project_id)}
                                        >
                                          다시 시도
                                        </button>
                                      )}
                                    </div>
                                  </div>
                                ) : detail ? (
                                  <div className="napda-admin-artifacts">
                                    {detail.artifacts && (
                                      <>
                                        {(detail.artifacts.final_video || detail.artifacts.thumbnail) && (
                                          <div className="napda-admin-artifact-section">
                                            <h3 className="napda-admin-artifact-title">최종 결과물 · 썸네일</h3>
                                            <div className="napda-admin-artifact-grid">
                                              {detail.artifacts.final_video?.stream_url && (
                                                <div className="napda-admin-media-card">
                                                  <div className="napda-admin-media-head">
                                                    <strong>최종 영상</strong>
                                                    {detail.artifacts.final_video.has_cover_intro ? (
                                                      <span className="napda-admin-badge is-google">
                                                        썸네일 인트로 포함 (+
                                                        {detail.artifacts.final_video.cover_intro_sec ?? 0.4}s)
                                                      </span>
                                                    ) : (
                                                      <span className="napda-admin-badge">원본 마스터</span>
                                                    )}
                                                  </div>
                                                  <video
                                                    className="napda-admin-video"
                                                    controls
                                                    playsInline
                                                    preload="metadata"
                                                    src={detail.artifacts.final_video.stream_url}
                                                    poster={detail.artifacts.thumbnail?.image_url ?? undefined}
                                                  />
                                                  <div className="napda-admin-media-meta">
                                                    {detail.artifacts.final_video.duration_sec !== null &&
                                                    detail.artifacts.final_video.duration_sec !== undefined
                                                      ? `${detail.artifacts.final_video.duration_sec.toFixed(1)}s`
                                                      : '-'}
                                                    {detail.artifacts.final_video.voice
                                                      ? ` · 음성: ${detail.artifacts.final_video.voice}`
                                                      : ''}
                                                  </div>
                                                  <div className="napda-admin-media-links">
                                                    {detail.artifacts.final_video.download_url && (
                                                      <a
                                                        className="napda-admin-link"
                                                        href={detail.artifacts.final_video.download_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        최종 MP4
                                                      </a>
                                                    )}
                                                    {detail.artifacts.final_video.raw_master_url &&
                                                      detail.artifacts.final_video.has_cover_intro && (
                                                        <a
                                                          className="napda-admin-link"
                                                          href={detail.artifacts.final_video.raw_master_url}
                                                          target="_blank"
                                                          rel="noreferrer"
                                                        >
                                                          커버 전 마스터
                                                        </a>
                                                      )}
                                                    {detail.artifacts.final_video.clean_url && (
                                                      <a
                                                        className="napda-admin-link"
                                                        href={detail.artifacts.final_video.clean_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        클린본
                                                      </a>
                                                    )}
                                                    {detail.artifacts.final_video.srt_url && (
                                                      <a
                                                        className="napda-admin-link"
                                                        href={detail.artifacts.final_video.srt_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        자막 SRT
                                                      </a>
                                                    )}
                                                  </div>
                                                </div>
                                              )}

                                              {detail.artifacts.thumbnail?.image_url && (
                                                <div className="napda-admin-media-card">
                                                  <div className="napda-admin-media-head">
                                                    <strong>커버 썸네일</strong>
                                                    {detail.artifacts.thumbnail.style && (
                                                      <span className="napda-admin-badge">
                                                        {detail.artifacts.thumbnail.style}
                                                      </span>
                                                    )}
                                                  </div>
                                                  <img
                                                    className="napda-admin-thumb-img"
                                                    src={detail.artifacts.thumbnail.image_url}
                                                    alt="프로젝트 썸네일"
                                                  />
                                                  {detail.artifacts.thumbnail.headline_lines &&
                                                    detail.artifacts.thumbnail.headline_lines.length > 0 && (
                                                      <div className="napda-admin-media-meta">
                                                        문구:{' '}
                                                        {detail.artifacts.thumbnail.headline_lines.join(' / ')}
                                                      </div>
                                                    )}
                                                  <div className="napda-admin-media-links">
                                                    {detail.artifacts.thumbnail.download_url && (
                                                      <a
                                                        className="napda-admin-link"
                                                        href={detail.artifacts.thumbnail.download_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        썸네일 PNG
                                                      </a>
                                                    )}
                                                  </div>
                                                </div>
                                              )}
                                            </div>
                                          </div>
                                        )}

                                        {(detail.artifacts.product ||
                                          (detail.artifacts.scenarios && detail.artifacts.scenarios.length > 0)) && (
                                          <div className="napda-admin-artifact-section">
                                            <h3 className="napda-admin-artifact-title">기획 글 · 시나리오 · 콘티</h3>
                                            {detail.artifacts.product && (
                                              <div className="napda-admin-product-box">
                                                <strong>{detail.artifacts.product.name || p.product_name}</strong>
                                                {detail.artifacts.product.category && (
                                                  <span className="napda-admin-badge">
                                                    {detail.artifacts.product.category}
                                                  </span>
                                                )}
                                                {detail.artifacts.product.verified_facts &&
                                                  detail.artifacts.product.verified_facts.length > 0 && (
                                                    <ul className="napda-admin-facts">
                                                      {detail.artifacts.product.verified_facts.map((fact, idx) => (
                                                        <li key={idx}>{fact}</li>
                                                      ))}
                                                    </ul>
                                                  )}
                                              </div>
                                            )}

                                            {detail.artifacts.scenarios?.map((scn, sIdx) => (
                                              <div
                                                key={scn.scenario_id || sIdx}
                                                className="napda-admin-scenario-card"
                                              >
                                                <div className="napda-admin-media-head">
                                                  <div>
                                                    <span className="napda-admin-badge">{scn.type || '?'}안</span>{' '}
                                                    {scn.selected && (
                                                      <span className="napda-admin-badge is-inworld">선택됨</span>
                                                    )}{' '}
                                                    <strong>{scn.hook_title || scn.scenario_id}</strong>
                                                  </div>
                                                  <span className="napda-admin-mono">{scn.scenario_id}</span>
                                                </div>
                                                {(scn.abstract_law || scn.genre || scn.hook_summary) && (
                                                  <p className="napda-admin-scenario-summary">
                                                    {[scn.genre, scn.abstract_law, scn.hook_summary]
                                                      .filter(Boolean)
                                                      .join(' · ')}
                                                  </p>
                                                )}
                                                {scn.beats && scn.beats.length > 0 && (
                                                  <div className="napda-admin-table-wrap">
                                                    <table className="napda-admin-table napda-admin-subtable">
                                                      <thead>
                                                        <tr>
                                                          <th>컷</th>
                                                          <th>시간</th>
                                                          <th>나레이션</th>
                                                          <th>자막</th>
                                                          <th>화면 연출(Visual)</th>
                                                        </tr>
                                                      </thead>
                                                      <tbody>
                                                        {scn.beats.map((b, bIdx) => (
                                                          <tr key={bIdx}>
                                                            <td>{b.order ?? bIdx + 1}</td>
                                                            <td>
                                                              {b.duration_sec !== undefined
                                                                ? `${b.duration_sec}s`
                                                                : '-'}
                                                            </td>
                                                            <td className="wrap">{b.narration || '-'}</td>
                                                            <td className="wrap">{b.caption || '-'}</td>
                                                            <td className="wrap">{b.visual || '-'}</td>
                                                          </tr>
                                                        ))}
                                                      </tbody>
                                                    </table>
                                                  </div>
                                                )}
                                                {scn.storyboard_frames && scn.storyboard_frames.length > 0 && (
                                                  <div className="napda-admin-storyboard-grid">
                                                    {scn.storyboard_frames.map((fr, fIdx) => (
                                                      <div key={fIdx} className="napda-admin-storyboard-item">
                                                        {fr.image_url && (
                                                          <img src={fr.image_url} alt={`콘티 ${fIdx + 1}`} />
                                                        )}
                                                        <div className="napda-admin-media-meta">
                                                          #{fr.beat_order ?? fIdx + 1} {fr.caption || ''}
                                                        </div>
                                                      </div>
                                                    ))}
                                                  </div>
                                                )}
                                              </div>
                                            ))}
                                          </div>
                                        )}

                                        {((detail.artifacts.hooks && detail.artifacts.hooks.length > 0) ||
                                          detail.artifacts.body ||
                                          (detail.artifacts.uploads && detail.artifacts.uploads.length > 0)) && (
                                          <div className="napda-admin-artifact-section">
                                            <h3 className="napda-admin-artifact-title">중간 산물 (훅 · 본편 · 업로드)</h3>
                                            <div className="napda-admin-artifact-grid">
                                              {detail.artifacts.hooks?.map((hk) => (
                                                <div key={hk.hook_id} className="napda-admin-media-card">
                                                  <div className="napda-admin-media-head">
                                                    <strong>훅 ({hk.hook_id})</strong>
                                                    <span className="napda-admin-badge">{hk.status || '-'}</span>
                                                  </div>
                                                  {hk.video_url && (
                                                    <video
                                                      className="napda-admin-video"
                                                      controls
                                                      playsInline
                                                      preload="metadata"
                                                      src={hk.video_url}
                                                    />
                                                  )}
                                                  <div className="napda-admin-media-links">
                                                    {hk.audio_url && (
                                                      <a
                                                        className="napda-admin-link"
                                                        href={hk.audio_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        TTS 오디오
                                                      </a>
                                                    )}
                                                    {hk.srt_url && (
                                                      <a
                                                        className="napda-admin-link"
                                                        href={hk.srt_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        훅 자막
                                                      </a>
                                                    )}
                                                    {hk.scenario_json_url && (
                                                      <a
                                                        className="napda-admin-link"
                                                        href={hk.scenario_json_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        시나리오 JSON
                                                      </a>
                                                    )}
                                                  </div>
                                                </div>
                                              ))}

                                              {detail.artifacts.body && (
                                                <div className="napda-admin-media-card">
                                                  <div className="napda-admin-media-head">
                                                    <strong>본편 편집본</strong>
                                                    {detail.artifacts.body.duration_sec && (
                                                      <span className="napda-admin-badge">
                                                        {detail.artifacts.body.duration_sec.toFixed(1)}s
                                                      </span>
                                                    )}
                                                  </div>
                                                  {detail.artifacts.body.video_url && (
                                                    <video
                                                      className="napda-admin-video"
                                                      controls
                                                      playsInline
                                                      preload="metadata"
                                                      src={detail.artifacts.body.video_url}
                                                    />
                                                  )}
                                                  {detail.artifacts.body.script?.lines && (
                                                    <ul className="napda-admin-facts">
                                                      {detail.artifacts.body.script.lines.map((ln, lIdx) => (
                                                        <li key={lIdx}>{ln.narration || ln.caption}</li>
                                                      ))}
                                                    </ul>
                                                  )}
                                                  <div className="napda-admin-media-links">
                                                    {detail.artifacts.body.srt_url && (
                                                      <a
                                                        className="napda-admin-link"
                                                        href={detail.artifacts.body.srt_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        본편 SRT
                                                      </a>
                                                    )}
                                                  </div>
                                                </div>
                                              )}

                                              {detail.artifacts.uploads && detail.artifacts.uploads.length > 0 && (
                                                <div className="napda-admin-media-card">
                                                  <div className="napda-admin-media-head">
                                                    <strong>업로드 원본 ({detail.artifacts.uploads.length}개)</strong>
                                                  </div>
                                                  <ul className="napda-admin-facts">
                                                    {detail.artifacts.uploads.map((up, uIdx) => (
                                                      <li key={up.clip_id || uIdx}>
                                                        {up.filename || up.clip_id} (
                                                        {up.duration_sec ? `${up.duration_sec.toFixed(1)}s` : '-'})
                                                        {up.video_url && (
                                                          <>
                                                            {' '}
                                                            <a
                                                              href={up.video_url}
                                                              target="_blank"
                                                              rel="noreferrer"
                                                            >
                                                              열기
                                                            </a>
                                                          </>
                                                        )}
                                                      </li>
                                                    ))}
                                                  </ul>
                                                </div>
                                              )}
                                            </div>
                                          </div>
                                        )}
                                      </>
                                    )}

                                    {detail.stage_breakdown && detail.stage_breakdown.length > 0 && (
                                      <div className="napda-admin-artifact-section">
                                        <h3 className="napda-admin-artifact-title">단계별 비용 분포</h3>
                                        <div className="napda-admin-stage-chips">
                                          {detail.stage_breakdown.map((sb) => (
                                            <div key={sb.stage} className="napda-admin-stage-chip">
                                              <strong>{sb.stage_label}</strong>
                                              <span>
                                                {fmtNum(sb.calls)}회
                                                {sb.cache_hits > 0 ? ` (캐시 ${fmtNum(sb.cache_hits)})` : ''} ·{' '}
                                                {fmtUsd(sb.estimated_cost_usd, rate)}
                                              </span>
                                            </div>
                                          ))}
                                        </div>
                                      </div>
                                    )}

                                    <h3 className="napda-admin-artifact-title">단계별 AI 호출 · 비용 기록</h3>
                                    <table className="napda-admin-table">
                                      <thead>
                                        <tr>
                                          <th>단계 / 스텝</th>
                                          <th>공급자 · 모델</th>
                                          <th className="num">입력</th>
                                          <th className="num">출력(+생각)</th>
                                          <th>미디어</th>
                                          <th>적용 단가</th>
                                          <th className="num">비용</th>
                                          <th className="num">지연</th>
                                          <th>상태</th>
                                          <th>매칭 산출물 (직접 확인)</th>
                                        </tr>
                                      </thead>
                                      <tbody>
                                        {detail.events.map((ev) => {
                                          const ma = ev.matched_artifact;
                                          return (
                                            <tr key={ev.event_id}>
                                              <td>
                                                <strong>{ev.stage_label || ev.stage}</strong>
                                                <div className="napda-admin-mono">
                                                  {ev.stage}
                                                  {ev.step_name ? ` · ${ev.step_name}` : ''}
                                                  {ev.hook_type ? ` [${ev.hook_type}]` : ''}
                                                </div>
                                              </td>
                                              <td>
                                                <span className={`napda-admin-badge is-${ev.provider}`}>
                                                  {ev.provider}
                                                </span>{' '}
                                                {ev.provider === 'google' &&
                                                  ev.billing_account &&
                                                  ev.billing_account !== 'untracked' && (
                                                    <>
                                                      <span
                                                        className="napda-admin-badge is-profile"
                                                        title={ev.gcp_project || undefined}
                                                      >
                                                        {ev.billing_account}
                                                      </span>{' '}
                                                    </>
                                                  )}
                                                <span className="napda-admin-mono">{ev.model}</span>
                                              </td>
                                              <td className="num">{fmtNum(ev.input_tokens)}</td>
                                              <td className="num">
                                                {fmtNum(ev.output_tokens + ev.thinking_tokens)}
                                              </td>
                                              <td>{fmtMedia(ev.media_unit, ev.media_qty)}</td>
                                              <td className="napda-admin-mono">
                                                {ev.unit_price_label || '-'}
                                              </td>
                                              <td className="num">{fmtUsd(ev.estimated_cost_usd, rate)}</td>
                                              <td className="num">{fmtNum(ev.latency_ms)} ms</td>
                                              <td>
                                                {ev.cache_hit ? (
                                                  <span className="napda-admin-badge">CACHE</span>
                                                ) : ev.status !== 'ok' ? (
                                                  <span className="napda-admin-badge is-error">
                                                    {ev.status}
                                                  </span>
                                                ) : (
                                                  'OK'
                                                )}
                                              </td>
                                              <td className="wrap">
                                                {ma ? (
                                                  <div className="napda-admin-ev-artifact">
                                                    <div className="napda-admin-ev-artifact-head">
                                                      <strong>{ma.label}</strong>
                                                      <span
                                                        className={`napda-admin-badge ${
                                                          ma.is_exact ? 'is-inworld' : ''
                                                        }`}
                                                      >
                                                        {ma.is_exact ? '정확 매칭' : '연결 산물'}
                                                      </span>
                                                    </div>
                                                    {ma.media_type === 'image' && ma.preview_url && (
                                                      <a
                                                        href={ma.preview_url}
                                                        target="_blank"
                                                        rel="noreferrer"
                                                      >
                                                        <img
                                                          className="napda-admin-ev-thumb"
                                                          src={ma.preview_url}
                                                          alt={ma.label}
                                                        />
                                                      </a>
                                                    )}
                                                    {ma.media_type === 'video' && ma.preview_url && (
                                                      <div className="napda-admin-ev-media-col">
                                                        <video
                                                          className="napda-admin-ev-video"
                                                          controls
                                                          playsInline
                                                          preload="metadata"
                                                          src={ma.preview_url}
                                                        />
                                                        <a
                                                          className="napda-admin-link"
                                                          href={ma.download_url || ma.preview_url}
                                                          target="_blank"
                                                          rel="noreferrer"
                                                        >
                                                          원본 열기
                                                        </a>
                                                      </div>
                                                    )}
                                                    {ma.media_type === 'audio' && ma.preview_url && (
                                                      <div className="napda-admin-ev-media-col">
                                                        <audio
                                                          className="napda-admin-ev-audio"
                                                          controls
                                                          preload="none"
                                                          src={ma.preview_url}
                                                        />
                                                        <a
                                                          className="napda-admin-link"
                                                          href={ma.download_url || ma.preview_url}
                                                          target="_blank"
                                                          rel="noreferrer"
                                                        >
                                                          오디오 열기
                                                        </a>
                                                      </div>
                                                    )}
                                                    {ma.media_type === 'text' &&
                                                      (ma.preview_url || ma.download_url) && (
                                                        <div className="napda-admin-media-links">
                                                          {ma.preview_url && (
                                                            <a
                                                              className="napda-admin-link"
                                                              href={ma.preview_url}
                                                              target="_blank"
                                                              rel="noreferrer"
                                                            >
                                                              영상 보기
                                                            </a>
                                                          )}
                                                          {ma.download_url && (
                                                            <a
                                                              className="napda-admin-link"
                                                              href={ma.download_url}
                                                              target="_blank"
                                                              rel="noreferrer"
                                                            >
                                                              SRT 다운로드
                                                            </a>
                                                          )}
                                                        </div>
                                                      )}
                                                    {ma.text_preview && (
                                                      <div className="napda-admin-ev-quote">
                                                        {ma.text_preview}
                                                      </div>
                                                    )}
                                                  </div>
                                                ) : null}
                                                {ev.metadata && Object.keys(ev.metadata).length > 0 ? (
                                                  <details>
                                                    <summary className="napda-admin-meta-summary">
                                                      프롬프트 / 원시 메타
                                                    </summary>
                                                    <pre className="napda-admin-meta-pre">
                                                      {JSON.stringify(ev.metadata, null, 2)}
                                                    </pre>
                                                  </details>
                                                ) : !ma ? (
                                                  '-'
                                                ) : null}
                                              </td>
                                            </tr>
                                          );
                                        })}
                                      </tbody>
                                    </table>
                                  </div>
                                ) : null}
                              </td>
                            </tr>
                          )}
                        </Fragment>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {summary && (
          <section className="napda-admin-card">
            <div className="napda-admin-card-head">
              <h2 className="napda-admin-card-title">모델별 사용량 · A/B 단가 비교</h2>
            </div>
            <div className="napda-admin-table-wrap">
              <table className="napda-admin-table">
                <thead>
                  <tr>
                    <th>공급자</th>
                    <th>모델</th>
                    <th className="num">호출(캐시)</th>
                    <th className="num">프로젝트</th>
                    <th className="num">입력 토큰</th>
                    <th className="num">출력(+생각) 토큰</th>
                    <th>미디어</th>
                    <th>적용 단가</th>
                    <th className="num">건당 평균</th>
                    <th className="num">합계(USD)</th>
                    <th className="num">평균 지연</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.by_provider_model.length === 0 ? (
                    <tr>
                      <td colSpan={11}>아직 기록된 사용량이 없습니다.</td>
                    </tr>
                  ) : (
                    summary.by_provider_model.map((row) => (
                      <tr key={`${row.provider}:${row.model}`}>
                        <td>
                          <span className={`napda-admin-badge is-${row.provider}`}>{row.provider}</span>
                        </td>
                        <td className="napda-admin-mono">{row.model}</td>
                        <td className="num">
                          {fmtNum(row.calls)} ({fmtNum(row.cache_hits)})
                        </td>
                        <td className="num">{fmtNum(row.project_count)}</td>
                        <td className="num">{fmtNum(row.input_tokens)}</td>
                        <td className="num">
                          {fmtNum(row.output_tokens + row.thinking_tokens)}
                        </td>
                        <td>{fmtMedia(row.media_unit, row.media_qty)}</td>
                        <td className="napda-admin-mono">{row.unit_price_label}</td>
                        <td className="num">{fmtUsd(row.avg_cost_per_project_usd, rate)}</td>
                        <td className="num">{fmtUsd(row.estimated_cost_usd, rate)}</td>
                        <td className="num">{fmtNum(row.avg_latency_ms)} ms</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {summary && (
          <section className="napda-admin-card">
            <div className="napda-admin-card-head">
              <h2 className="napda-admin-card-title">단계별 사용량 · 평균 단가 (Stage Breakdown)</h2>
            </div>
            <div className="napda-admin-table-wrap">
              <table className="napda-admin-table">
                <thead>
                  <tr>
                    <th>단계</th>
                    <th>생성 산출물</th>
                    <th className="num">호출(캐시)</th>
                    <th className="num">프로젝트</th>
                    <th className="num">사이클당 호출</th>
                    <th className="num">1회 호출 평균 단가</th>
                    <th className="num">1사이클 평균 단가</th>
                    <th className="num">누적 추정 비용</th>
                    <th className="num">비중</th>
                    <th className="num">1회 호출 평균 지연</th>
                    <th className="num">1사이클 누적 지연 평균 (비중)</th>
                  </tr>
                </thead>
                <tbody>
                  {summary.by_stage.length === 0 ? (
                    <tr>
                      <td colSpan={11}>데이터 없음</td>
                    </tr>
                  ) : (
                    summary.by_stage.map((row) => {
                      const avgCostPerCall =
                        row.avg_cost_per_call_usd ??
                        (row.calls > 0 ? row.estimated_cost_usd / row.calls : 0);
                      const avgCostPerProject =
                        row.avg_cost_per_project_usd ??
                        ((row.project_count ?? 0) > 0
                          ? row.estimated_cost_usd / (row.project_count ?? 1)
                          : row.estimated_cost_usd);
                      return (
                        <tr key={row.stage}>
                          <td>
                            <strong>{row.stage_label || row.stage}</strong>
                            <div className="napda-admin-mono">{row.stage}</div>
                          </td>
                          <td className="wrap">
                            {row.output_description || '-'}
                            {(row.media_unit || row.input_tokens > 0 || row.output_tokens > 0) && (
                              <div className="napda-admin-mono">
                                {row.media_unit
                                  ? fmtMedia(row.media_unit, row.media_qty)
                                  : `in ${fmtNum(row.input_tokens)} / out ${fmtNum(row.output_tokens + row.thinking_tokens)}`}
                              </div>
                            )}
                          </td>
                          <td className="num">
                            {fmtNum(row.calls)} ({fmtNum(row.cache_hits)})
                            {(row.cached_tokens ?? 0) > 0 && (
                              <div className="napda-admin-mono">
                                캐시 {fmtNum(row.cached_tokens)} tok
                              </div>
                            )}
                          </td>
                          <td className="num">{fmtNum(row.project_count ?? 0)}건</td>
                          <td className="num">{(row.avg_calls_per_project ?? 0).toFixed(2)}회</td>
                          <td className="num">{fmtUsd(avgCostPerCall, rate)}</td>
                          <td className="num">
                            <strong className="napda-admin-val-strong">
                              {fmtUsd(avgCostPerProject, rate)}
                            </strong>
                          </td>
                          <td className="num">{fmtUsd(row.estimated_cost_usd, rate)}</td>
                          <td className="num">{(row.cost_share_pct ?? 0).toFixed(1)}%</td>
                          <td className="num">{fmtNum(row.avg_latency_ms)} ms</td>
                          <td className="num napda-admin-val-strong">
                            {`${((row.avg_latency_ms_per_project ?? row.avg_latency_ms) / 1000).toFixed(1)}s (${(row.latency_share_pct ?? 0).toFixed(1)}%)`}
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        {summary && (
          <section className="napda-admin-card">
            <div className="napda-admin-card-head">
              <h2 className="napda-admin-card-title">
                적용 단가표 ({summary.pricing_version})
              </h2>
              <button
                type="button"
                className="napda-admin-btn"
                onClick={() => setShowPricing((v) => !v)}
              >
                {showPricing ? '접기' : '단가표 보기'}
              </button>
            </div>
            {showPricing && (
              <div className="napda-admin-table-wrap">
                <table className="napda-admin-table">
                  <thead>
                    <tr>
                      <th>모델</th>
                      <th>구분</th>
                      <th className="num">입력 단가</th>
                      <th className="num">출력 단가</th>
                      <th className="num">단위 단가</th>
                      <th>출처</th>
                    </tr>
                  </thead>
                  <tbody>
                    {summary.pricing_table.map((row) => (
                      <tr key={row.model}>
                        <td className="napda-admin-mono">{row.model}</td>
                        <td>{row.unit}</td>
                        <td className="num">
                          {row.input_usd_per_1m !== null ? `$${row.input_usd_per_1m}` : '-'}
                        </td>
                        <td className="num">
                          {row.output_usd_per_1m !== null ? `$${row.output_usd_per_1m}` : '-'}
                        </td>
                        <td className="num">
                          {row.per_unit_usd !== null ? `$${row.per_unit_usd}` : '-'}
                        </td>
                        <td>{row.source}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}
          </>
        )}
      </div>
    </div>
  );
}
