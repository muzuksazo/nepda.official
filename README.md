# 냅다 (NAPDA)

**셀러·소상공인을 위한 AI 숏폼 광고 훅·본편·썸네일 제작 웹 서비스**

냅다(NAPDA)는 제품 정보를 바탕으로 시청자의 첫 3초 이탈을 막는 **A·B·C 3가지 훅 시안**을 글·콘티로 먼저 제안하고, 판매자가 직접 찍은 제품 촬영본과 자연스럽게 이어 붙여 **20~35초 안팎의 세로형(9:16) 릴스/쇼츠 영상과 1:1 안전영역 썸네일**을 완성하는 모바일 우선 웹 서비스입니다.

- **프로덕션 배포**: https://napda.vercel.app
- **스테이징 배포**: https://napda-staging.vercel.app
- **E2E QA 녹화 대시보드**: https://muzuksazo.github.io/nepda.official/
- **Playwright E2E 사용법**: [frontend/e2e/README.md](./frontend/e2e/README.md) (`local` 과금 없음 · `staging` 실제 클라우드 · `live` 운영)
- **GitHub 저장소**: https://github.com/muzuksazo/nepda.oficial

---

## 제출 문서 바로가기

| 문서 | 설명 |
|---|---|
| [PRD.md](./PRD.md) | 문제 정의, 8단계 MVP 흐름, A/B/C 교체 테스트, FR-001~015 구현 상태, 개선 지표, 보안/안정성 방어 |
| [CLAUDE.md](./CLAUDE.md) | 기술 스택(실제 매니페스트 검증), 폴더 구조, AI 작업 절대 규칙, 로컬 실행·검증 명령, 스킬·서브에이전트 가이드 |
| [db.md](./db.md) | SQLite WAL 14개 테이블 스키마·ER 다이어그램, R2 영속화 아키텍처, 권한 분리, 7일 보존 정책 |
| [git.md](./git.md) | 브랜치·커밋·PR 규칙, GitHub Actions CI/CD, 40개 PR 기반 협업 및 머지 충돌 수습 사례 |
| [prompts/README.md](./prompts/README.md) | 프롬프트 인벤토리 및 `v1 → v2 → v3` 변천·실측 KPI ([Track A](./prompts/track-a-hook-orchestrator.md) · [본편/엔드카드](./prompts/body-commercial-arc.md) · [B/C/썸네일](./prompts/track-b-c-and-thumbnail.md)) |
| [docs/위임로그/윤여원.md](./docs/위임로그/윤여원.md) | 윤여원 11/25~11/30 AI 위임 로그 (Auth/Billing/Infra · E2E QA · R2 SQLite · Track A 최적화 · Admin 단가/지연 · 생성 시간 실측·SEO · 광고 영상) |
| [docs/위임로그/이시우.md](./docs/위임로그/이시우.md) | 이시우 11/25~11/30 AI 위임 로그, 날짜별 (Track B 작업자 · bridge-dev 공통 환경 · hookpipe A·B·C 통합 · Modal 자체 호스팅 FLUX·MiniMax · 자막·본편 이어받기 · 제작 나가기·이어 하기 · 목소리 선택·미리 듣기) |
| [docs/위임로그/강상윤.md](./docs/위임로그/강상윤.md) | 강상윤 11/24~11/30 AI 위임 로그, 날짜별 (Track C 작업자 · Blender 블록아웃 · C 콘티 실사화 · C안 E2E · 프론트 잔버그) |
| [docs/위임로그/진원용.md](./docs/위임로그/진원용.md) | 진원용 11/25~11/30 AI 위임 로그, 날짜별 (`DESIGN.md` · Storybook UI · 냅다곰 이미지 · 홈 + 버튼 · 애니메이션 · 나레이션 목소리 카드) |
| [docs/위임로그/허혜정.md](./docs/위임로그/허혜정.md) | 허혜정 11/25~11/30 AI 위임 로그, 날짜별 6칸 표 (마케팅 · 인스타 계정 · 썸네일 회의 · 발표 자료 보강판), 11/12~11/24 준비 기록은 부록 |
| [docs/위임로그/팀.md](./docs/위임로그/팀.md) | 팀 전체 AI 위임 로그 11/25~11/30 (PR #1~#74) 및 팀원별 개별 위임 로그 작성 안내 |
| [docs/제출서.md](./docs/제출서.md) | 구글 드라이브/폼 제출용 7줄 최종 제출서 |

---

## 고른 메뉴

| 메뉴 | 어디에 썼나 | 맡은 사람 |
|---|---|---|
| **서브에이전트 · 훅 · 스킬** | `skills/` 4종 블루프린트 스킬, Track A Neon Planner + 5축 Critic Gate + Hydrogen Executor + `V_det` 0원 수선기(`backend/hookpipe/a_templates.py`), Track B/C 규칙 검사기 및 `check.py` 자동 재생성 루프 | 윤여원, 이시우, 강상윤 |
| **Playwright QA** | 로컬 풀스택(`E2E-L01~L14b`) 및 실서버(`E2E-P01~P07`, [`E2E-P09~P09d`](./tests/E2E_TEST_PLAN.md)) Playwright/라이브 자동 녹화 19편(`tests/e2e_recordings/`), [`run_live_track_a_diversity.py`](./tests/e2e_scripts/run_live_track_a_diversity.py), `run_local_l08_l10_l12.mjs`, GitHub Pages 영상/스크린샷 QA 대시보드 | 윤여원 |
| **데이터 분석 · 차트** | Admin 사용량·원가 대시보드(`/admin`, `AdminUsagePage.tsx`): 트랙별 1사이클 평균 단가(`by_cycle`), 단계별 1회/1사이클 누적 지연 비중(`by_stage`), Vertex 다중 계정 라운드로빈 원가 귀속(`by_billing_account`) | 윤여원 |
| **크롤링** | FR-001 제품 URL 안전 크롤링·메타 파싱 및 SSRF 사설망 차단(`backend/app/product_enrichment.py`), Track B 제품 웹 조사(`backend/bridge-dev/b/src/research.ts`) | 윤여원, 이시우 |
| **Claude Design** | `DESIGN.md` 기반 Storybook 디자인 시스템(`#1A1A1A`/`#D6FF3F`/`#FF0062`), 8단계 위저드(`Flow.stories.tsx`), 4종 Figma 썸네일 SSOT(`thumbnail_ssot.json`) | `@jvvy0901`, 윤여원 |
| **GitHub PR · CI/CD** | 피처 브랜치 기반 PR #1~#40 리뷰·병합, GitHub Actions CI(`ci.yml`, `ci-frontend.yml`) + 자동 배포(`cd-cloudrun.yml`, `cd-backend.yml`, `cd-frontend.yml`, `cd-modal.yml`, `pages-e2e.yml`) | 팀 전체 |

---

## AI 사용 지도

| 부분 | 만든 도구 | 쓴 프롬프트 · 스킬 | 사람이 결정한 것 |
|---|---|---|---|
| **Track A 훅 & 본편/엔드카드** | `backend/hookpipe/a_templates.py`, `body_edit.py`, `endcard.py`, `audio_mix.py` | `shortform-ad-hooks-blueprint`, `principle-only-hook-abstraction`, `PLAN_SYSTEM` / `CRITIC_SYSTEM` / `REVISE_SYSTEM` + `BODY_SYSTEM_STATIC` | 직접 컷(AI 착지 제거), 금칙어 역설 치환(`테이프→접착띠`), `V_det`($0) 선교정, `$0` R2 콘티 & 팩샷 엔드카드 도입, 스테이징 실영상 검수 후 자막 크롭(`0..0.69*h`)·`ThinkingLevel.LOW` 수정 |
| **Track B 정보성 훅 & 3D** | `backend/bridge-dev/b/src/*` (`ideate.ts`, `prompt.ts`, `research.ts`, `cuts.ts`) | `shortform-ad-hooks-blueprint` Track B, 6대 렌즈 씨앗 채점 + `SCENARIO_HEAD` + `SCENE3D_PROMPT` | 유사도 임계값(`0.40~0.60`, 용도 `<=0.35`, 연결 `>=0.60`), 이어받기·닮은 절 반전 2문장 템플릿, Claude/Gemini 스위칭, 자체 모델(FLUX+MiniMax) 연결 |
| **Track C 직관 증명 & 블록아웃** | `backend/bridge-dev/c/src/*`, `blockouts/` | `blender-viral-3d-physics`, `prompt.py`, `blockouts/catalog.json` | 15~20초 POV 문제→증명 구조, 훅 내부 CTA 금지(`after_body` 배치), Blender 블록아웃 첫 프레임 실사화 파이프라인(PR #20) |
| **프론트엔드 UI · 썸네일** | `frontend/src/ui/screens/*`, `libraries/media-tools/ad_thumbnail_builder.py` | `DESIGN.md`, `Flow.stories.tsx`, `thumbnail_ssot.json`, `thumbnail_service.py` | `#1A1A1A` 다크/라이트 톤, 8단계 흐름, 훅 첫 문구 기반 썸네일 2줄 추출(PR #34), 1:1 안전영역(`y=420..1500`) 및 `serif-outline` 오판정 수정 |
| **백엔드 · 인증 · 결제 · QA** | `backend/app/*`, `tests/e2e_scripts/*`, `.github/workflows/*` | `contracts/api-spec.md`, `openapi.json` → Orval, `tests/E2E_TEST_PLAN.md` | Google One Tap + HttpOnly JWT, Paddle Sandbox 웹훅 검증, 크레딧 사전 차감/실패 환불, R2 SQLite 영속화, SSRF 차단, GCP WIF 키리스 인증 |

---

## 팀원 · 역할 분담

| 이름 (GitHub) | 주요 담당 영역 | 대표 PR / 커밋 근거 |
|---|---|---|
| **윤여원** (`@tripleyoung`) | Auth · Paddle Billing · OpenAPI/Orval · Cloud Run/WIF 인프라 · SQLite R2 영속화 · Playwright E2E/대시보드 · Track A 오케스트레이터/`V_det`/오디오/엔드카드 · Admin 원가·지연 분석 | PR #13, #27, #28, #39, #40 (`784fbf0`, `f53e908`, `f3bdf20`, `0ba597d`, `40810cf`, `7ade35a`, `7cad7aa`, `b834b24`) |
| **이시우** (`@dltldn333`) | `bridge-dev` v0.2 · Track B 워커(`research`/`ideate`/3D `cuts`) · `backend/hookpipe` A/B/C 통합 · Modal 자체 호스팅(FLUX+MiniMax 터보) · 본편 훅 이어받기 · 프론트 연동 수정 | PR #1, #2, #3, #10, #15, #17, #19, #21, #22, #25, #26, #29, #30, #32, #33, #34, #35, #36, #38 |
| **강상윤** (`@sykblue` / `Jhon.k`) | 모노레포 루트 분리 & 테스트 재배치 · Track C 워커(`bridge-dev/c`) · Blender 블록아웃 첫 프레임 구도 고정 · C안 실물 증명 검증 및 E2E 녹화 | PR #5, #12, #20 (`2ae706e`, `91a3425`, `f86ddbb`, `4f47cbb`, `5d4b67c`) |
| **`jvvy0901`** *(GitHub ID, 한글 실명 확인 필요)* | `DESIGN.md` 브랜드 디자인 시스템 · Storybook UI 전 화면 · 스플래시/온보딩/홈/내영상/탐색/크레딧/프로필 화면 및 인터랙션 | PR #4, #11, #14, #16, #23, #24 (`0ea17d9`, `4755174`, `d53ae1d`, `4608110`, `abb567d`) |

---

## 수치로 확인 (개선 전후 비교)

동일 제품(`"초강력 방수 테이프"`) 스테이징 실측(`api_usage_events` + `ffprobe`/`ffmpeg`) 기준:

| 지표 | 개선 전 (`v1`, `prj_90e36a42bd2a`) | 중간 (`v2.5`, `prj_4e34d4ca9a56`) | 개선 후 (`v3`, `prj_2993ce7f25de`, PR #39) | 변화 |
|---|---:|---:|---:|---|
| **Track A 1편 완주 원가** | `$0.862528` | `$0.119416` | **`$0.059401`** | **`v1` 대비 -93.1%**, `v2.5` 대비 -50.3% |
| **누적 API 지연 시간** | `170,572ms` (`170.6s`) | `92,052ms` (`92.1s`) | **`48,639ms` (`48.6s`)** | `v2.5` 대비 **`-47.2%`** (`v1` 대비 `-71.5%`) |
| **콘티 4컷 생성 비용** | `$0.1008` (`Nano Banana` 3장) | `$0` (R2 키프레임) | **`$0`** (R2 키프레임) | `-100%` (FFmpeg 4컷 추출) |
| **`body_script` 입력 토큰** | `6,291` (5프레임) | `6,629` (5프레임) | **`4,770`** (3프레임 + Static) | `v2.5` 대비 **`-28.0%`** |
| **팩샷 엔드카드 자막 침범** | 엔드카드 없음 | 하단 자막 유입 + `·` 고아 줄바꿈 | **0건** (`0..0.69*h` 크롭 + `·` 분할) | 시각 결함 0건 |
| **출력 오디오 · 영상 규격** | `27.0s` (아웃트로 없음) | `22.7s` | **`23.47s`, `1080×1920` 30fps, `-14.20 LUFS`** | 3-Bus BGM/SFX + 2.0s 엔드카드 |

### 실서버 Track A 6종 다양성 · 엣지케이스 검증 (`E2E-P09` + `E2E-P09a~d`, 스테이징 8케이스 · 4종 풀 렌더)
- **실행기**: [`tests/e2e_scripts/run_live_track_a_diversity.py`](./tests/e2e_scripts/run_live_track_a_diversity.py) · **대시보드 기록**: [`E2E-P09` (`tests/E2E_TEST_PLAN.md`)](./tests/E2E_TEST_PLAN.md) · 풀 영상 4편: [`13a`](./tests/e2e_recordings/13a_live_track_a_jet_umbrella.mp4) · [`13b`](./tests/e2e_recordings/13b_live_track_a_ps2_cafe.mp4) · [`13c`](./tests/e2e_recordings/13c_live_track_a_office_drama.mp4) · [`13d`](./tests/e2e_recordings/13d_live_track_a_minimal_domino.mp4)
- **검증 결과**: 7종 이종 제품 + Round 2 `"더 뽑기"` 중복 제거(총 8케이스)에서 **활성 템플릿 6/6 전수 히트**, 기대 매칭 **6/6 (100.0%)**, 0–10s 스포일러 **0건**, `V_det` 1-pass **8/8 (100.0%)**, 4종 풀 렌더(`1080×1920`, `-14.0~-14.2 LUFS`) 평균 사이클 원가 **`$0.067511`** (전체 스위트 `$0.426585`) 달성.

---

## 안정성 · 보안 방어 요약

- **SSRF 방어** (`backend/app/product_enrichment.py`): `is_safe_public_url()`로 `http`/`https` 외 스킴 및 `localhost`·사설/내부 IP 대역 접속 차단.
- **업로드 미디어 무결성** (`backend/app/upload_service.py`): Presigned URL 발급 + `ffprobe` 기반 `100MB` 용량 / `5~90초` 길이 / 실제 비디오 스트림 검사(확장자 위장 `.mp4` 차단).
- **크레딧 원자적 차감 & 실패 환불** (`backend/app/project_store.py`): 사전 잔액 확인(`402 INSUFFICIENT_CREDITS`)·차감 후 렌더 실패 또는 취소 시 자동 환불.
- **서버리스 영속화 & 7일 만료** (`backend/app/db_persistence.py`, `retention.py`): Cloud Run 재시작 시 R2 `_state/napda_jobs.db` 자동 복원/백업, TTL 7일 만료 정리(`410`).
- **시크릿 격리**: 모든 키는 `.env`(Git 제외) 또는 GCP Secret Manager·OIDC WIF로 관리하며 저장소에는 `.env.example` 키 이름만 유지.

---

## 로컬 개발 · 실행 · 검증 방법

### 사전 준비
- Python 3.12+, `uv`, Node.js 20.6+, `npm`, `ffmpeg` · `ffprobe`

```bash
git clone https://github.com/muzuksazo/nepda.oficial.git
cd nepda.oficial

# 1) Python 백엔드 가상환경
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r backend/requirements.txt
cp backend/.env.example backend/.env

# 2) 루트(플래너) 및 프론트엔드 의존성
npm ci
npm --prefix frontend ci
cp libraries/planner-api/.env.example libraries/planner-api/.env
```

### 로컬 실행

```bash
# 터미널 1: FastAPI 백엔드 (:8080)
.venv/bin/python -m uvicorn app.server:app --app-dir backend --host 127.0.0.1 --port 8080

# 터미널 2: React + Vite 프론트엔드 (:5173, /v1·/health → :8080 프록시)
npm --prefix frontend run dev

# (선택) 터미널 3: 플래너 API (:8787)
node --env-file=libraries/planner-api/.env --import tsx libraries/planner-api/src/server.ts
```

### 검증 명령

```bash
# Python 오프라인 회귀 전체 (infrastructure, delivery, hookpipe 등)
.venv/bin/python scripts/test-python.py

# 프론트엔드 린트 & 프로덕션 빌드
npm --prefix frontend run lint && npm --prefix frontend run build

# Node 플래너 테스트 & 타입체크
npm test && npm run typecheck && npm run build
```

> 참고: macOS 로컬 FFmpeg에 `libass`(`subtitles` 필터)가 없으면 `tests/hookpipe`의 자막 번인 계약 테스트 1건이 건너뛰거나 실패할 수 있으며, `backend/Dockerfile` 및 GitHub Actions Linux CI에서는 전체 통과합니다.
