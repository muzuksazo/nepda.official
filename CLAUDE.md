# CLAUDE.md — 냅다 (NAPDA) AI 작업 지침서

이 문서는 **Claude Code / Antigravity** 등 AI 코딩 에이전트가 이 저장소(`nepda.oficial`)에서 작업할 때 반드시 따라야 하는 기술 스택, 폴더 구조, 절대 규칙, 검증 명령어 및 에이전트 협업 규칙을 정의합니다.

---

## 1. 검증된 기술 스택 (매니페스트 기준)

### Frontend (`frontend/package.json`)
- **코어**: React `^19.3.1`, React DOM `^19.3.1`, TypeScript `~7.0.2`, Vite `^8.3.6` (`@vitejs/plugin-react ^6.1.2`)
- **상태·데이터·API 코드젠**: `@tanstack/react-query ^5.108.4`, Orval `^8.49.0` (`contracts/openapi.json` → `frontend/src/api/generated/`), `lucide-react ^1.80.0`
- **UI 문서화·테스트·린트**: Storybook `^10.6.9` (`@storybook/react-vite`, `addon-a11y`, `addon-docs`, `addon-mcp`, `addon-vitest`), Vitest + `@vitest/browser-playwright`, Playwright, `oxlint ^1.90.0`

### Backend & Media Pipeline (`backend/requirements.txt`, `backend/Dockerfile`)
- **런타임 · 웹 프레임워크**: Python `3.12`, FastAPI `>=0.115.0`, Uvicorn `>=0.32.0`, Pydantic `>=2.9.0`, Pydantic Settings `>=2.6.0`
- **영속성 · 스토리지**: SQLite WAL (`backend/app/project_store.py`, `store.py`) + Cloudflare R2 S3 호환 백업/스토리지 (`boto3 >=1.35.0`)
- **AI · 미디어 생성**:
  - `google-genai >=3.0.0` (Vertex AI WIF / AI Studio: `gemini-4-neon`, `gemini-4-hydrogen`, `gemini-3.5-flash`, `gemini-nano-banana-2.1`, `gemini-omni-flash-preview`, `gemini-3.8-flash-tts`)
  - `anthropic >=2.14` (`claude-opus-5-5`, `claude-sonnet-5-5` 등 시나리오 워커)
  - `modal >=1.0` (서버리스 CPU 백엔드 및 GPU `napda-flux3-klein` / `napda-minimax`)
  - `Inworld TTS` (`inworld-tts-2`, `httpx >=0.27.0`)
  - `FFmpeg` / `FFprobe`, `Pillow >=10.0.0`, `numpy >=1.26.0`
- **인증 · 결제**: `google-auth >=2.35.0` (Google One Tap JWT 검증), HMAC-SHA256 `napda_session` 쿠키, Paddle Billing v2 (`httpx` + Webhook 서명 검증)

### Node Planner & Prototypes (`package.json`)
- **Workspaces**: `libraries/planner-api` (Node `>=20.6`, `tsx`, TypeScript 기획 API `:8787`)
- **Legacy Prototype**: `prototypes/hookcut/` (`scripts/build-prototype.mjs`, 루트 `api/`)

---

## 2. 저장소 폴더 구조

```text
nepda.oficial/
├── frontend/                   # React 19 + Vite 8 + Storybook 10 모바일 우선 UI & Admin
│   ├── src/
│   │   ├── admin/              # AdminUsagePage, AdminTemplatesPanel, AdminAccountsPanel
│   │   ├── api/generated/      # Orval 자동 생성 React Query 훅/타입 (직접 수정 금지)
│   │   ├── auth/               # Google One Tap GIS 인증 컨텍스트
│   │   ├── billing/            # Paddle Checkout 연동
│   │   └── ui/                 # 컴포넌트, 8단계 위저드 화면, 썸네일 렌더러, Storybook
│   └── orval.config.ts         # contracts/openapi.json → src/api/generated 코드젠 설정
├── backend/
│   ├── app/                    # FastAPI 코어 (인증, 프로젝트, 결제, 어드민, R2 SQLite 영속화)
│   ├── hookpipe/               # A/B/C 훅 오케스트레이션, 본편 컷편집, 엔드카드, 3-bus 오디오
│   ├── bridge-dev/             # A/B/C 훅 워커 독립 구현 (a/, b/, c/) 및 WORKER_CONTRACT.md
│   └── requirements.txt
├── contracts/
│   ├── api-spec.md             # REST API v0.2 명세서
│   └── openapi.json            # 백엔드/프론트엔드 단일 진실 원천 OpenAPI 3.1 스키마
├── libraries/
│   ├── planner-api/            # TypeScript 기획 API 서버
│   └── media-tools/            # FFmpeg/PIL 기반 분석·검수·음성·조립·썸네일 CLI
├── skills/                     # 도메인 전용 에이전트 스킬 4종
├── tests/                      # PRD FR 영역별 자동화 테스트 (15개 디렉터리) & E2E 대시보드
├── infra/                      # Modal FLUX GPU 앱 등 배포 인프라
├── scripts/                    # test-python.py, test-node.mjs, generate-backend-openapi.py
└── .github/workflows/          # CI, Frontend CI, CD Cloud Run, CD Modal, CD Backend, Pages E2E
```

---

## 3. 절대 규칙 (Zero-Tolerance Rules)

1. **`verified_facts` 외 과장·가격·스펙 발명 절대 금지**:
   - 제품 시나리오, 본편 대본(`body_edit.py`), 썸네일, 팩샷 엔드카드 문구는 반드시 입력된 `verified_facts`와 `price_or_offer` 안에서만 작성합니다.
   - 미확인 수치(`100%`, `완벽 방수`, `기적의`, `국내 최초`, 임의 할인율 등)는 `a_templates.py`, `body_edit.py`, `ad_gate_a_lint.py`에서 차단합니다.
2. **시크릿·자격 증명·Presigned URL 커밋 금지**:
   - 실제 API 키, Bearer 토큰, JWT, `R2_ACCESS_KEY_ID` / `R2_SECRET_ACCESS_KEY`, `SESSION_SECRET`, R2 Presigned URL 쿼리스트링을 코드·문서·테스트 픽스처에 절대 기록하지 않습니다.
   - 환경변수 예시가 필요할 때는 `backend/.env.example`의 키 이름만 참조합니다.
3. **`main` 브랜치 직접 푸시 금지 (브랜치 + PR 필수)**:
   - 모든 작업은 `feat/*`, `fix/*`, `perf/*`, `docs/*` 등 작업 브랜치에서 수행하고 Pull Request로 `CI` / `Frontend CI` 통과 후 머지합니다.
4. **A·B·C 워커 책임 경계 준수 (`backend/bridge-dev/WORKER_CONTRACT.md`)**:
   - 백엔드 코어(`backend/app/`)는 DB, 인증, 파일 저장, 라우팅, 본편 결합만 담당하며 A/B/C 각 유형의 고유 프롬프트·유사도·금칙어 규칙을 임의로 뭉개지 않습니다.
   - 훅 워커(`bridge-dev/{a,b,c}/`)는 시나리오·콘티·훅 생성 3개 계약만 구현하며 DB 직접 접근이나 타 유형 규칙 수정을 하지 않습니다.
5. **OpenAPI ↔ Orval 코드젠 패리티 유지**:
   - 백엔드 API 스키마(`backend/app/project_schemas.py` 또는 라우터)를 변경할 때는 반드시 `contracts/openapi.json` 및 `frontend/src/api/generated/`를 함께 갱신합니다(`tests/infrastructure/test_openapi_codegen_parity.py`로 자동 검증).
   - `frontend/src/api/generated/` 내부 파일은 수동 편집하지 않고 `npm --prefix frontend run api:generate`로 재생성합니다.
6. **생성·인프라 변경 시 Ground Truth 우선**:
   - 존재하지 않는 파일, 패키지, API, 메트릭을 추측하지 않고 실제 소스 파일(`frontend/package.json`, `backend/requirements.txt`, `backend/app/project_store.py` 등)을 먼저 읽은 뒤 작업합니다.

---

## 4. 로컬 실행 & 검증 명령어

### 초기 환경 설정
```bash
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r backend/requirements.txt
npm ci
npm --prefix frontend ci
cp backend/.env.example backend/.env
cp libraries/planner-api/.env.example libraries/planner-api/.env
```

### 로컬 개발 서버 실행
```bash
# 터미널 1 — FastAPI 백엔드 (:8080)
.venv/bin/python -m uvicorn app.server:app --app-dir backend --host 127.0.0.1 --port 8080

# 터미널 2 — Vite 프론트엔드 (:5173)
npm --prefix frontend run dev

# 터미널 3 — Planner API (:8787, 필요 시)
node --env-file=libraries/planner-api/.env --import tsx libraries/planner-api/src/server.ts

# Storybook UI 컴포넌트 개발 (:6006)
npm --prefix frontend run storybook
```
(`Makefile`의 `make dev-worker`, `make dev-planner`, `make check-health` 단축 명령도 사용 가능합니다.)

### 필수 검증 명령어 (커밋·PR 전 실행)
```bash
# 1) 백엔드 전체 회귀 및 OpenAPI 패리티 테스트 (Linux CI 기준 211/211 통과)
.venv/bin/python scripts/test-python.py

# 특정 PRD 영역만 빠르게 실행할 때:
.venv/bin/python scripts/test-python.py infrastructure
.venv/bin/python scripts/test-python.py delivery

# 2) 프론트엔드 린트 (oxlint) & TypeScript/Vite 프로덕션 빌드
npm --prefix frontend run lint
npm --prefix frontend run build

# 3) OpenAPI / Orval 코드젠 동기화
.venv/bin/python scripts/generate-backend-openapi.py
npm --prefix frontend run api:generate

# 4) Node 워크스페이스 (planner-api) 검증
npm test
npm run typecheck
npm run build
```
> **macOS 로컬 참고**: macOS 기본 Homebrew `ffmpeg`에 `libass`(`subtitles` 필터)가 없으면 `tests/hookpipe/test_units.py`의 자막 번인 테스트 1건이 로컬 환경 차이로 실패할 수 있습니다. CI(`ubuntu-latest` + `apt install ffmpeg fonts-noto-cjk`)에서는 전체 `211/211`이 통과합니다.

---

## 5. `skills/` · 서브에이전트 / Swarm Critic 게이트 활용법

### 저장소 내장 도메인 스킬 (`skills/`)
영상 기획·3D 물리·편집·저작권 안전 작업 시 아래 4개 스킬 문서를 먼저 읽고 규칙을 따릅니다.
- [`skills/shortform-ad-hooks-blueprint/SKILL.md`](skills/shortform-ad-hooks-blueprint/SKILL.md): A/B/C 직교 훅 분화 매트릭스, 30초 내러티브 에스컬레이션, `verified_facts` 광고법 가드, `smart-crop`/`blur-bleed` 프레이밍 규칙
- [`skills/principle-only-hook-abstraction/SKILL.md`](skills/principle-only-hook-abstraction/SKILL.md): 레퍼런스 표면 명사/IP 복제 금지(`reference_surface_taboo`) 및 보유 메커니즘 추상화
- [`skills/shortform-ad-remix-director/SKILL.md`](skills/shortform-ad-remix-director/SKILL.md): 11단계 스튜디오 파이프라인(Gate F/S/A/B + 사용자 크레딧 승인 게이트 + 3-bus 오디오 `-14.0 LUFS` + 실제 재생/시트 육안 검수)
- [`skills/blender-viral-3d-physics/SKILL.md`](skills/blender-viral-3d-physics/SKILL.md): Blender 5.1 EEVEE 9:16 3D 물리 훅, glTF 쿼터니언 트랩 방지, 4프레임 시각 게이트

### 서브에이전트 & Swarm Critic 게이트 운용 원칙
1. **작성자-비평가 분리 (Blind Critic Gate)**:
   - Track A 런타임 오케스트레이터(`backend/hookpipe/a_templates.py`)는 기획자(`gemini-4-neon`) → 결정론적 린트(`_violations`) / 규칙 통과 시 패스트패스(PR #32) → 5축 비평가(`gemini-4-neon`) → 실행자(`gemini-4-hydrogen`) 순으로 역할을 분리합니다.
   - 개발 워크플로에서도 **구현 에이전트(Worker)** 와 **검수 에이전트(Critic)** 를 분리하여 스코프 오염·회귀 누락·프론트-백엔드 스키마 불일치를 교차 검증합니다.
2. **Swarm 병렬 분할 규칙**:
   - 여러 문서를 작성하거나 백엔드·프론트엔드·테스트를 동시에 수정할 때는 **소유 파일(File Ownership)을 겹치지 않게 분할**하고, 작업 완료 후 테스트·린트·빌드 실측 결과를 근거로 보고합니다.
   - 변경 전후 원가·지연·토큰 수치는 반드시 `GET /v1/admin/usage/summary` 또는 `GET /v1/admin/usage/projects/{project_id}` 실측 JSON으로 확인합니다.
