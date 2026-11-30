# NAPDA Full-Stack E2E 테스트 계획 및 3인 개발자 분배표

> **E2E 영상 & 도메인별 스크린샷 대시보드**: https://muzuksazo.github.io/nepda.official/ · [사용/업로드 가이드](./e2e_dashboard/README.md)  
> 최종 업데이트: 2026-11-29 (`E2E-P09` + `E2E-P09a~E2E-P09d` + `E2E-P10` 무템플릿 100% Gemini Track A 실서버 풀 영상 반영)  
> 대상 서비스: `frontend/` (React 19 + Vite) ↔ `backend/` (FastAPI) ↔ `libraries/planner-api` (Node) ↔ `libraries/media-tools` (FFmpeg / Pillow)  
> 3인 편성: **나** (**A안**) · **시우님** (**B안**, `FR-003, FR-004, FR-005, FR-010` 전담) · **상윤님** (**C안**)

---

## 1. 로컬 풀스택 vs 실제 배포 서버(Vercel) 테스트 범위 비교

실제 프로덕션 엔드포인트(`https://napda.vercel.app` 및 `https://napda-api.vercel.app/health`)의 실측 상태와 로컬 풀스택 환경의 차이를 기준으로 역할을 나눕니다.

| 비교 항목 | 로컬 풀스택 (`uvicorn` + `vite`) | 실제 배포 서버 (`napda.vercel.app` + `napda-api.vercel.app`) |
|---|---|---|
| **역할** | **전 기능(Full-Feature) 통합 검증 및 기능별 `.mp4` 녹화** | **배포·라우팅·보안·인증·결제·번들 스모크 검증** |
| **테스트 범위** | 넓음 (`E2E-L01 ~ E2E-L13` + `E2E-ABC`) | 배포/네트워크/실계정 중심 (`E2E-P01 ~ E2E-P08`) |
| **미디어 바이너리 (`/health` 실측)** | `ffmpeg`, `ffprobe`, CJK 폰트, `media-tools` 모두 활성 | **현재 미지원** (`ffmpeg: null`, `ffprobe: null`, `font_resolved: null`, `scripts_dir_exists: false`) |
| **DB & 파일 스토리지** | 격리된 임시 SQLite (`DB_PATH`) + 로컬 디스크 → 초기화·검증 100% 재현 | `storage_backend: "local"` (`/tmp/napda/jobs.db`) → 서버리스 콜드스타트 시 영속성 제한 |
| **인증 / 세션** | `issue_session_token` HMAC 쿠키로 로그인·시드·로그아웃 완전 자동화 | 실제 Google One Tap / GIS OAuth 로그인 필요 (비로그인 `401` + 수동/실계정 검증) |
| **결제 (Paddle Sandbox)** | 실제 Sandbox `txn_...` 발급 + 서명 웹훅(`Paddle-Signature`)으로 `0 → 100` 적립 완주 | `GET /v1/billing/config` (`enabled: true`, `c30/c100/c300`) 및 웹훅 서명 검증(`401`/`200`) + 실결제 스모크 |
| **실서버 전용 검증** | 로컬 Vite 프록시만 사용 (`HTTP`) | [frontend/vercel.json](../frontend/vercel.json) `/v1/*`·`/health` 리라이트, HTTPS/Secure 쿠키, CORS, `/privacy.html`, 프로덕션 번들 무결성 |

---

## 2. 전체 E2E 테스트 케이스 매트릭스

### 2-1. 로컬 풀스택 E2E (`E2E-L01 ~ E2E-L13`)

| ID | 관련 FR | 기능 그룹 | 검증 시나리오 및 API / UI 흐름 | 녹화 파일명 규칙 |
|---|---|---|---|---|
| **E2E-L01** | Auth / Privacy | 온보딩 · 개인정보 | `/privacy.html` 200 응답 + 비로그인 `/` 진입 시 `OnboardingScreen` 및 Google 로그인 슬롯 확인 | `01_local_onboarding_privacy.mp4` |
| **E2E-L02** | Auth | 인증 세션 · 프로젝트 시드 | HMAC 세션 쿠키 발급 → `GET /v1/auth/me`, `/v1/hook-types`, `/v1/billing/config`, `POST /v1/projects` 실DB 적재 | *(공통 사전 검증 / 로그)* |
| **E2E-L03** | Core UI | 홈 · 내 영상 (`App.tsx`) | 홈(`0` 크레딧 배지, 배너, 진행 중·완료 실카드) → `내 영상` 탭 → `진행 중` / `완료` 탭 전환 | `02_local_home_my_videos.mp4` |
| **E2E-L04** | Core UI | 탐색 (구 커뮤니티) | `탐색` 탭 진입 → 추천 그리드 렌더링 → `전체` / `A 유형` / `B 유형` / `C 유형` 필터 전환 | `03_local_community_filters.mp4` |
| **E2E-L05** | Core UI | 내 정보 · `#1A1A1A` 테마 | `프로필` 탭(`냅다 E2E 테스터`, `e2e@napda.kr`, 크레딧, `7일` 보관 안내, `1/1` 카운트) → `#1A1A1A` `다크` / `라이트` / `기기 설정` 전환 | `04_local_profile_theme.mp4` |
| **E2E-L06** | `FR-006` | 크레딧 충전 · Paddle · 웹훅 | `충전하기` → `c100`(12,900원) 선택 → `POST /v1/billing/checkout`(`200`, `txn_...`) → Paddle Sandbox 오버레이 확인 → 서명 `POST /v1/billing/webhooks/paddle`(`200`) → UI **`0 → 100`** 반영 | `05_local_billing_paddle_webhook.mp4` |
| **E2E-L07** | Auth | 로그아웃 · 세션 만료 | `프로필` → `로그아웃` 시트 승인 → `POST /v1/auth/logout`(`204`) → `로그인이 풀렸어요` → `/` 온보딩 복귀 | `06_local_logout.mp4` |
| **E2E-L08** | `FR-001~014` UI | 8단계 제작 위저드 UI (`App.tsx` 연동 후) | 홈 `영상 만들기` → 제품 정보 → 훅 유형 → 시나리오 → 콘티 → 촬영 가이드 → 업로드 → 영상 확인 → 썸네일 다운로드 + 크레딧 부족 충전 복귀 ([Flow.stories.tsx](../frontend/src/ui/screens/Flow.stories.tsx) 실앱 이관) | `08_local_wizard_8step.mp4` |
| **E2E-L09a** | **`FR-003` · `FR-005`** | 시나리오 기획 · 훅 검수/교체 (**시우님 전담**) | `POST /v1/projects/{id}/hook-types` → 시나리오 기획(`planner-api`) · 교체 테스트 · 훅 검수 (`tests/planning/`, `libraries/planner-api`) | `09a_local_fr003_fr005_planning.mp4` *(또는 API 리포트)* |
| **E2E-L09b** | **`FR-004`** | 이미지 콘티 생성·수정 (**시우님 전담**) | `storyboards` 생성·조회·수정 API 및 콘티 UI 흐름 검증 (`tests/storyboards/`) | `09b_local_fr004_storyboard.mp4` |
| **E2E-L10** | `FR-001 · 002 · 007 · 009` | 제품·촬영 가이드·업로드 검증 | `POST /v1/product-info` → 촬영 가이드 API → `POST /v1/uploads/presign` → 실제 MP4 업로드(`ffprobe` 길이 5~90초·코덱 스푸핑 차단, `tests/product_info/`, `tests/filming_guide/`, `tests/uploads/`) | `10_local_upload_guide.mp4` |
| **E2E-L11a** | **`FR-005` · `FR-010`** | 훅/이미지/영상 AI 생성 · 예산 상한 (**시우님 전담**) | `POST /v1/jobs` 이미지/영상 생성, 예산 상한·서지컬 재시도, Blender 3D / 비주얼 스타일 프리셋 검증 (`tests/generation/`) | `11a_local_fr010_generation.mp4` |
| **E2E-L11b** | `FR-011` · 조립 | TTS 내레이션 · 본편 FFmpeg 조립 | Inworld/Gemini TTS 단어 정렬·LUFS 마스터링 + `body_pipeline` 본편 조립 (`tests/narration/`, `tests/integration/`) | `11b_local_tts_body_assembly.mp4` |
| **E2E-L12** | `FR-012~014` | 썸네일 · 서명 URL 미디어 전달 | 9:16 썸네일 생성 + 안전 영역 체크 + 서명 URL `Range` 스트리밍 및 변조 차단 (`tests/delivery/`) | `12_local_media_delivery.mp4` |
| **E2E-L13** | `FR-008 · 015` · Infra | 일일 쿼터 · 보관 만료 · 복구 | 일일 3회 한도, 7일 만료(`410`), 고아 잡 복구(`tests/workflow/`, `tests/credits/`) + 테스트 `.env` 격리 수정(`tests/infrastructure/`) | *(자동화 리포트)* |
| **E2E-L14** | Admin · Track A (10종) | 관리자 A안 템플릿 CRUD · 업로드 | `/admin?tab=templates` 자동 시드 10종 그리드·`<video>` 미리보기 → `+ 새 템플릿 업로드`(`POST 201`) → `수정`/`비활성화`(`PATCH 200`)·새로고침 영속성 → `삭제`(`DELETE 200`) | `11_local_admin_templates.mp4` |
| **E2E-L14b** | Admin · Track A (10종) | A안 10종 전수 동적 매트릭스 | `backend/data/templates/track_a/manifest.json` 전수(10/10) 동적 로드 → `ffprobe` 코덱/9:16/길이 + 실 `POST /storyboard` 40장 PNG + `ffmpeg` 1080×1920 호환 검증 (`tests/storyboards/test_track_a_all_templates_matrix.py`) | *(자동화 매트릭스 리포트)* |

---

### 2-2. A / B / C 안 개별 E2E 테스트 (각자 1안씩 담당·녹화)

> **운영 원칙**: A안(**나**) / B안(**시우님**) / C안(**상윤님**) 각자 맡은 유형의 **로컬 풀스택 End-to-End 흐름**(기획/훅 선택 → 생성·조립 → 최종 결과 확인)을 **본인이 직접 테스트 및 개별 `.mp4` 녹화**합니다.

| ID | 훅 유형 (안) | 담당자 | E2E 검증 범위 (로컬 풀스택) | 녹화 파일명 |
|---|---|---|---|---|
| **E2E-ABC-A** | **A안** | **나** | A 유형 훅 선택 → 시나리오/콘티/생성 → A안 훅+본편 결과물·썸네일 확인 | [`abc_A_hook_e2e.mp4`](./e2e_recordings/abc_A_hook_e2e.mp4) |
| **E2E-ABC-B** | **B안** | **시우님** | B 유형 훅 선택 → 시나리오/콘티/생성 → B안 훅+본편 결과물·썸네일 확인 | `abc_B_hook_e2e.mp4` |
| **E2E-ABC-C** | **C안** | **상윤님** | C 유형 훅 선택 → 시나리오/콘티/생성 → C안 훅+본편 결과물·썸네일 확인 | `abc_C_hook_e2e.mp4` |

---

### 2-3. 실제 서버 풀스택 E2E (`E2E-P01 ~ E2E-P10`)

> 대상: `https://napda.vercel.app` (프론트) + `https://napda-api.vercel.app` (백엔드) + `https://napda-backend-staging-pwdvuwrqfa-du.a.run.app` (스테이징 Track A)

| ID | 검증 대상 | 검증 방법 및 통과 기준 | 비고 |
|---|---|---|---|
| **E2E-P01** | 공개 페이지 & 프론트-백엔드 리라이트 | `GET https://napda.vercel.app/health` (`200`, `status: "ok"`), `/privacy.html` (`200`), `/` 온보딩 렌더, 콘솔 `pageerror`·`5xx` 0건 | **현재 통과** (`07_live_prod_smoke.mp4`) |
| **E2E-P02** | 프로덕션 Billing Config & 미인증 가드 | `GET /v1/billing/config` (`enabled: true`, `sandbox`, `c30/c100/c300`), `GET /v1/auth/me` (`401`) | **현재 통과** (`07_live_prod_smoke.mp4`) |
| **E2E-P03** | 실계정 Google One Tap 로그인 & 세션 쿠키 | `https://napda.vercel.app`에서 실제 Google 로그인 → `POST /v1/auth/google` `200` + `napda_session` Secure/HTTPS 쿠키 유지 → 새로고침 후 로그인 유지 확인 | **현재 통과** (`08_live_google_auth.mp4`) |
| **E2E-P04** | 실서버 UI 탐색 · 반응형 · 다크모드 | 로그인 후 `Home` / `MyVideos` / `Community` / `Profile` 실응답 전환, 모바일(`432×932`)·데스크톱 깨짐 0건 | `09_live_ui_navigation.mp4` |
| **E2E-P05** | 실서버 Paddle Sandbox 결제 E2E | `충전하기` → `POST /v1/billing/checkout` → Paddle Sandbox 테스트 카드(`4242...`) 결제 → Paddle 서버 실웹훅 → `GET /v1/billing/orders/{id}?sync=true` → 잔액 증가 확인 | **현재 통과** (`10_live_paddle_checkout.mp4`) |
| **E2E-P06** | 웹훅 HMAC 서명 보안 검증 | 무서명/변조 요청 `POST https://napda-api.vercel.app/v1/billing/webhooks/paddle` → `401 INVALID_WEBHOOK_SIGNATURE`, 정상 서명 → `200` | 자동 검증 스크립트 |
| **E2E-P07** | GitHub Actions CI/CD 자동 배포 게이트 | `.github/workflows/ci.yml` + `cd-backend.yml` 푸시 시 자동 테스트·`napda-api` 배포·스모크 체크 통과 | CI/CD 로그 |
| **E2E-P08a** | 실서버 AI/플래너 기획·생성 API 연동 (**시우님**) | 실배포 서버 환경(`VERTEX_AI` / `GEMINI_API_KEY` / `planner-api`)에서 `FR-003~005, FR-010` 기획·이미지·영상 생성 엔드포인트 스모크 | 실키 연동 후 검증 |
| **E2E-P08b** | *(인프라 확장 후)* 실서버 영상/썸네일 렌더 E2E (**상윤님**) | 외부 스토리지(R2/S3 `STORAGE_BACKEND=s3`) + 영속 DB + 별도 FFmpeg 워커 연동 후 실서버 업로드→렌더→다운로드 E2E | 현재 `ffmpeg: null`로 **보류** |
| **E2E-P09** | 실서버 Track A 6종 템플릿 다양성 · 엣지케이스 매트릭스 요약 | 스테이징 8케이스(7종 제품 + Round 2 중복 제거) 시나리오 매트릭스(`6/6` 전수 히트 · 스포일러 `0` · `V_det` 1-pass `8/8` · 평균 풀 사이클 원가 `$0.067511`) ([`run_live_track_a_diversity.py`](./e2e_scripts/run_live_track_a_diversity.py)) | **현재 통과** (개별 풀 영상은 `E2E-P09a~d`) |
| **E2E-P09a** | 실서버 Track A 풀 영상 · 3D 물리 (`a_jet_umbrella_3d`) | Case 2 방풍 장우산(`prj_95d576c3096b`) 무편집 전편 `25.8s`, `$0.067139`, `-14.2 LUFS` (tail `-39.6 dB`), 스포일러 `0` | **현재 통과** (`13a_live_track_a_jet_umbrella.mp4`) |
| **E2E-P09b** | 실서버 Track A 풀 영상 · PS2 밈 (`a_ps2_eoljukah_cafe`) | Case 5 보냉 텀블러(`prj_b35c70ba6097`) 무편집 전편 `29.17s`, `template_native` (`tts=0`), `$0.047829`, `-14.1 LUFS` (Act 1 `-14.2 LUFS` · tail `-40.2 dB`) | **현재 통과** (`13b_live_track_a_ps2_cafe.mp4`) |
| **E2E-P09c** | 실서버 Track A 풀 영상 · 이직황후 CF 패러디 (`a_office_revenge_drama`) | Case 6 미니 라벨프린터(`prj_72b60502bd7f`) 무편집 전편 `29.8s`, `template_native` (`tts=0` · RPG/GTA HUD 0건), `$0.058259`, `-14.0 LUFS` (Act 1 `-13.7 LUFS` · Act 2 `-14.2 LUFS` · tail `-40.3 dB`) | **현재 통과** (`13c_live_track_a_office_drama.mp4`) |
| **E2E-P09d** | 실서버 Track A 풀 영상 · 최소입력·가격생략 엣지 (`a_domino_docu_3d`) | Case 7 고양이 빗(`prj_de825aa5bf96`) 무편집 전편 `23.23s`, `$0.066924`, `-14.0 LUFS` (tail `-40.2 dB`), 할루시네이션 가격 `0`, 폴백 `프로필 링크에서 확인 →` | **현재 통과** (`13d_live_track_a_minimal_domino.mp4`) |
| **E2E-P10** | 실서버 Track A 무템플릿 100% Gemini 풀 생성 (`use_templates=false`) | 피에브 고체 탈취제(`prj_7e6472c20482` + AI 콘티 재검증 `prj_4d294db6469d`): `prebuilt_clip=0`, Anthropic 호출 `0`, `gemini-4-hydrogen` 신규 컨셉(`용암 위 쇠구슬 코팅 실험`) + AI 콘티(`gemini-nano-banana-2.1`) + AI 클립(`gemini-omni-flash-preview`) + 실촬영 본편·엔드카드, `27.92s`, `$1.684034` (AI 콘티 포함 `~$1.78`), `-14.1 LUFS` | **현재 통과** (`14_live_track_a_zero_template.mp4`) |

---

## 3. 3인 개발자 분배표 (나 · 시우님 · 상윤님)

각자의 영역이 겹치지 않도록 **Auth/Billing/Infra(나)** · **`FR-003, FR-004, FR-005, FR-010` AI 기획·콘티·생성(시우님)** · **Frontend UI/업로드/TTS/전달(상윤님)** 으로 분할하고, **A/B/C 안 E2E는 각자 1개씩(A: 나, B: 시우님, C: 상윤님)** 맡습니다.

### 역할별 담당 매트릭스

| 담당자 | 전담 FR / 영역 | 담당 A/B/C 안 E2E | 담당 로컬 E2E | 담당 실서버 E2E | 주요 코드 / 테스트 경로 | 목표 산출물 (DoD) |
|---|---|---|---|---|---|---|
| **나**<br>Auth · Billing(`FR-006`) · Infra · Live Ops | Google OAuth/세션, Paddle 결제/웹훅, GitHub CI/CD, Vercel 배포·운영, 테스트 `.env` 격리 | **A안** (`E2E-ABC-A`) | `E2E-L01`, `L02`, `L06`, `L07`, `L13`(`.env` 격리) | `E2E-P01`, `P02`, `P03`, `P05`, `P06`, `P07`, `P09`, `P09a~P09d`, `P10` | `backend/app/auth.py`, `paddle_billing.py`, `frontend/src/auth/`, `frontend/src/billing/`, `.github/workflows/`, `tests/credits/`, `tests/infrastructure/`, `tests/e2e_scripts/run_live_track_a_diversity.py` | 인증·결제·실서버 스모크 `.mp4` + `abc_A_hook_e2e.mp4` + `13a~13d_live_track_a_*.mp4` (4편) + `14_live_track_a_zero_template.mp4` + Python 단위테스트 그린 |
| **시우님**<br>**`FR-003 · FR-004 · FR-005 · FR-010` 전담** | **FR-003** 시나리오 기획, **FR-004** 이미지 콘티, **FR-005** 훅 검수·교체·생성, **FR-010** 이미지/영상 AI 생성·예산 상한·재시도·스타일 | **B안** (`E2E-ABC-B`) | `E2E-L09a`, `L09b`, `L11a` | `E2E-P08a` (실서버 기획·AI 생성 연동) | `libraries/planner-api/`, `backend/app/genai_provider.py`, `pipeline.py`, `pipeline_extras_router.py`, `tests/planning/`, `tests/storyboards/`, `tests/generation/` | `FR-003/004/005/010` E2E 녹화·리포트 + `abc_B_hook_e2e.mp4` + `planner-api` / `generation` 테스트 통과 |
| **상윤님**<br>Frontend UI · 나머지 백엔드 파이프라인 (`FR-001·002·007~009·011~015`) | 홈·내 영상·커뮤니티·프로필 UX, 8단계 제작 위저드 `App.tsx` 실연동, 촬영 가이드·업로드(`ffprobe`)·TTS(`FR-011`)·썸네일/전달(`FR-012~014`)·만료/스토리지(`FR-008·015`) | **C안** (`E2E-ABC-C`) | `E2E-L03`, `L04`, `L05`, `L08`, `L10`, `L11b`, `L12`, `L13`(쿼터/만료) | `E2E-P04`, `E2E-P08b`(R2/S3·워커 분리 후) | `frontend/src/App.tsx`, `frontend/src/ui/`, `backend/app/upload_service.py`, `filming_guide_service.py`, `tts_service.py`, `body_pipeline.py`, `thumbnail_service.py`, `media_delivery.py`, `storage.py`, `retention.py`, `tests/uploads/`, `tests/narration/`, `tests/delivery/`, `tests/workflow/` | UI·위저드·업로드·전달 기능별 `.mp4` + `abc_C_hook_e2e.mp4` + `oxlint`/`vite build` 0 error |

### 협업 규칙 (충돌 방지 및 병합 게이트)
1. **PR 전 공통 게이트**:
   - Python: `.venv/bin/python scripts/test-python.py`
   - Node/Planner: `npm test && npm run typecheck && npm run build`
   - Frontend: `npm --prefix frontend run lint && npm --prefix frontend run build`
   - 본인이 수정한 기능의 **개별 `.mp4` 녹화본**을 PR 코멘트 또는 내부 QA 폴더에 첨부 (`pageerror === 0`, 예기치 않은 `5xx === 0`).
2. **녹화 파일 명명 및 저장 규칙**:
   - 공통/인프라/파이프라인: `<순번>_<local|live>_<feature_slug>.mp4` (예: `08_local_wizard_8step.mp4`, `10_live_paddle_checkout.mp4`)
   - A/B/C 안 각자 녹화본: `abc_A_hook_e2e.mp4` (**나**) · `abc_B_hook_e2e.mp4` (**시우님**) · `abc_C_hook_e2e.mp4` (**상윤님**)
   - 경량 E2E 증빙 녹화본(`.mp4`)은 [`tests/e2e_recordings/`](./e2e_recordings/)에 보관(루트 `.gitignore`에서 `!tests/e2e_recordings/*.mp4` 예외 허용)하고, 임시 SQLite DB 및 대용량 원본 미디어는 Git에 커밋하지 않음.
3. **선행 조치 (나 담당 — 완료)**:
   - [test_genai_config.py](./infrastructure/test_genai_config.py) 3건과 [test_backend_api.py](./integration/test_backend_api.py) 1건의 로컬 `backend/.env` 누수 현상을 `Settings(_env_file=None, ...)`로 격리 완료 → Python 회귀 테스트 **54/54 통과**.

---

## 4. 표준 실행 명령어

> **Playwright 묶음(`local` · `staging` · `live`) 사용법은 [frontend/e2e/README.md](../frontend/e2e/README.md)를 보세요.** 평소에는 `npm --prefix frontend run test:e2e:local`(과금 없음)만 돌리면 되고, 실제 AI 생성 확인은 `staging` 묶음에서 합니다.

### 4-1. 오프라인 전체 회귀 + 빌드
```bash
.venv/bin/python scripts/test-python.py
npm test && npm run typecheck && npm run build
npm --prefix frontend run lint && npm --prefix frontend run build
```

### 4-2. 로컬 풀스택 + 실서버 스모크 기능별 E2E 녹화 (아티팩트 출력)
- 격리 포트(`18080` 백엔드, `15173` 프론트엔드) + 임시 `DB_PATH`/`WORK_ROOT`/`OUTPUT_DIR`로 실행하므로 개발 중인 `:5173` 서버 및 로컬 DB를 건드리지 않습니다.
- Playwright `recordVideo`(컨텍스트 기능별 1개씩 생성) → `ffmpeg`로 H.264 `.mp4`(`432×932`) 변환 + `pageerror`/`5xx` 자동 검사.
- **대시보드 등록·업로드 방법**: [tests/e2e_dashboard/README.md](./e2e_dashboard/README.md) 참고 (`tests/e2e_recordings/`에 `.mp4` 추가 + `manifest.json` 갱신 후 푸시 시 GitHub Pages 자동 반영).

---

## 5. 최신 실행 결과 기록 (2026-11-28 `5a4f10b` + `E2E-L14`/`E2E-L14b` A안 템플릿 10종 CRUD·전수 매트릭스 반영 · 6개 도메인 40장 스크린샷)

![E2E 8개 기능 녹화 요약](./e2e_recordings/e2e_features_overview.png)

| 기능 녹화 파일 | 도메인 | 대상 환경 | 재생 시간 / 크기 / 스크린샷 | 검증 결과 | 핵심 확인 사항 |
|---|---|---|---|---|---|
| [`01_local_onboarding_privacy.mp4`](./e2e_recordings/01_local_onboarding_privacy.mp4) | 인증 · 온보딩 | Local (`:15175` → `:18082`) | `7.88s` / 91 KB / 2장 | **PASS** | `/privacy.html` `200`, 비로그인 온보딩 화면·Google 로그인 슬롯, 에러 0건 |
| [`02_local_home_my_videos.mp4`](./e2e_recordings/02_local_home_my_videos.mp4) | 홈 · 내 영상 · 탐색 | Local (`:15175` → `:18082`) | `9.12s` / 82 KB / 3장 | **PASS** | 통합 `내 영상 2` 캐러셀 실DB 시드 2건(진행 중 콘티 + 완료 Storybook `white-label` `100겹` 라임 하이라이트 커버, 무스크림·플레이스홀더 큐브 0건) + 미읽은 배지 `0` |
| [`03_local_community_filters.mp4`](./e2e_recordings/03_local_community_filters.mp4) | 홈 · 내 영상 · 탐색 | Local (`:15175` → `:18082`) | `12.36s` / 201 KB / 4장 | **PASS** | 실DB 공개 프로젝트(`GET /v1/community/videos`) 6건 Storybook Figma 4종 SSOT 커버(`invert-box`·`white-label`·`serif-outline`·`pov-bar` + `#D6FF3F` 하이라이트, 무스크림) + `전체`/`A`/`B`/`C 유형` 필터 정상 |
| [`04_local_profile_theme.mp4`](./e2e_recordings/04_local_profile_theme.mp4) | 프로필 · 테마 설정 | Local (`:15175` → `:18082`) | `10.08s` / 190 KB / 2장 | **PASS** | 크레딧 내역 빈 상태(`아직 텅 비었어요`), `개인정보 처리방침` `/privacy.html` 새 탭 오픈, 회원 탈퇴 고객지원 안내 시트 + `#1A1A1A` `다크`/`라이트`/`기기 설정` 테마 전환 정상 |
| [`05_local_billing_paddle_webhook.mp4`](./e2e_recordings/05_local_billing_paddle_webhook.mp4) | 결제 · 크레딧 (Paddle) | Local (`:15175` → `:18082`) | `12.72s` / 172 KB / 3장 | **PASS** | 0크레딧 `POST /renders` `402 INSUFFICIENT_CREDITS` 가드 + `POST /v1/billing/checkout`(`ord_65401875494b`) + Paddle Sandbox 결제창(`₩12,900`·`계속`) 완전 로드 + 실서명 웹훅 → 잔액 **`0 → 100`** |
| [`abc_A_hook_e2e.mp4`](./e2e_recordings/abc_A_hook_e2e.mp4) (**나 담당 A안**) | 영상 제작 · 8단계 위저드 | Local (`:15175` → `:18082` + Track A) | `63.76s` / 780 KB / 9장 | **PASS** | 실제 앱 8단계 완주: `제품 정보` → `A 유형`(`시안 없이 냅다 만들기` 왕복 검증) → 3D 도미노 1:1 정렬 `시나리오`·**`4/8 그림 콘티`**(4컷 `/v1/media/` 실이미지) → `촬영 가이드` → `pva_sponge_demo.mp4` 업로드 → `GeneratingScreen` → Track A 실렌더(`7/8 영상 확인` `<video>`·MP4 `200`) → `8/8` Storybook Figma 4종 SSOT 클린 키프레임 + `안전 영역 보기` 토글 + 24자 한글 자동 축소(무오버플로) + `white-label` PNG(`>10KB`) + `탐색에도 올리기`(`PATCH /publish`) 영속성 검증 |
| [`11_local_admin_templates.mp4`](./e2e_recordings/11_local_admin_templates.mp4) (**`E2E-L14`**) | 영상 제작 · 8단계 위저드 | Local (`:15175` → `:18082` · `1280×800`) | `17.50s` / 441 KB / 4장 | **PASS** | `/admin?tab=templates` 자동 시드 10종 그리드·`<video>` 미리보기(`200/206`) → `+ 새 템플릿 업로드`(`POST 201`, 11개) → 제목/태그 수정·비활성 토글(`PATCH 200`)·새로고침 영속성(`활성 10 · 비활성 1`) → 삭제(`DELETE 200`, 10개 복귀), 에러 0건 |
| `E2E-L14b` (동적 전수 매트릭스) | 영상 제작 · 8단계 위저드 | Local (`test_track_a_all_templates_matrix.py`) | — | **PASS** | `manifest.json` 10/10 전수 동적 검증: `ffprobe` 코덱/9:16/길이 + 실 `POST /storyboard` 40장 `540×675` PNG + `ffmpeg` `1080×1920` 호환 (`storyboards` 6/6 PASS) |
| [`06_local_logout.mp4`](./e2e_recordings/06_local_logout.mp4) | 인증 · 온보딩 | Local (`:15175` → `:18082`) | `10.72s` / 176 KB / 3장 | **PASS** | `POST /v1/auth/logout` `204` → `로그인이 풀렸어요` → 홈 온보딩 복귀 |
| [`07_live_prod_smoke.mp4`](./e2e_recordings/07_live_prod_smoke.mp4) | 실서버 배포 스모크 | Live (`https://napda.vercel.app`) | `19.92s` / 111 KB / 2장 | **PASS** | `/health` `200`(`status: ok`), `/v1/billing/config` `200`(`paddle`/`sandbox`, 3종), `/v1/auth/me` `401`, `/privacy.html` `200`, `/` 온보딩 정상 |
| [`08_live_google_auth.mp4`](./e2e_recordings/08_live_google_auth.mp4) | 인증 · 온보딩 | Live (`https://napda.vercel.app`) | `9.20s` / 83 KB / 4장 | **PASS** | 실제 Google 계정 GIS 로그인(`POST /v1/auth/google` `200`, `432×932`) → 홈 진입 → 전체 새로고침 후 `napda_session` Secure HTTPS 쿠키 세션 유지 + 프로필(`구글 계정`·`크레딧 0`·개인 이메일 마스킹) 정상 |
| [`10_live_paddle_checkout.mp4`](./e2e_recordings/10_live_paddle_checkout.mp4) | 결제 · 크레딧 (Paddle) | Live (`https://napda.vercel.app`) | `9.20s` / 132 KB / 4장 | **PASS** | Modal Secret(`napda-backend`) Paddle Sandbox 7종 활성화 → `GET /v1/billing/config` `enabled: true` → `c100`(12,900원) `POST /v1/billing/checkout` `200` → Paddle Sandbox(`Test Mode`) 테스트 카드(`4242…`) 결제 성공 → 홈 헤더 & `/v1/billing/wallet` **`0 → 100`** 실시간 적립(`432×932`, 개인 이메일 마스킹) |
| `E2E-P06` (API 보안 검증) | 결제 · 크레딧 (Paddle) | Live (`https://napda-api.vercel.app`) | — | **PASS** | 무서명 `401`, 변조 서명 `401`, 정상 HMAC-SHA256 `200` (`received: true`, `credited: false`) |
| [`08_local_wizard_8step.mp4`](./e2e_recordings/08_local_wizard_8step.mp4) (**`E2E-L08`**) | 영상 제작 · 8단계 위저드 | Local (`:15177` → `:18084`) | `71.64s` / 908 KB / 9장 | **PASS** | 빈 입력 시 `다음` 잠김·뒤로 가도 입력 유지 → 0 크레딧 `크레딧이 조금 모자라요`(필요 12 · 보유 0) 시트, `나중에` 시 `POST /renders` 0건 → `충전하고 만들기` → `c100` 체크아웃 `200` → Paddle Sandbox 테스트 카드 결제 → `충전 완료!` → `영상 만들러 가기` → 고른 영상 그대로 `6/8` 복귀(보유 100) → `POST /renders` `202`(12 차감) → `7/8` 영상 확인, 잔액 `88` |
| [`10_local_upload_guide.mp4`](./e2e_recordings/10_local_upload_guide.mp4) (**`E2E-L10`**) | 영상 제작 · 8단계 위저드 | Local (`:15177` → `:18084`) | `54.56s` / 666 KB / 6장 | **PASS** | `POST /v1/product-info` `200` + 재요청 `cached: true` · `POST /filming-guide` `200` · Presign → 실제 `PUT` → `uploads/complete`: 2초 영상 `400 INVALID_UPLOAD_LIMIT`, 텍스트 위장 `.mp4` `400 INVALID_UPLOAD_MEDIA`, 8.5초 정상 영상 `UPLOADS_READY`(`VALIDATED`), 비로그인 presign `401` · UI `이 영상으론 못 굽겠어요`(현재 2.0초) → `다른 영상 올리기` → 통과 |
| [`12_local_media_delivery.mp4`](./e2e_recordings/12_local_media_delivery.mp4) (**`E2E-L12`**) | 영상 제작 · 8단계 위저드 | Local (`:15177` → `:18084`) | `18.44s` / 318 KB / 4장 | **PASS** | 서명 URL 쿠키 없이 `200` · `Range: bytes=0-1023` → `206` + `Content-Range` · 접미 Range `206` · 범위 초과 `416` · 토큰 서명/본문 변조 `403` · 썸네일 4종 `safe_zone_1_1_ok: true` PNG · UI `안전 영역 보기` 토글 + `7/8` 영상 재생(`1080×1920`, `206`) |
| `E2E-P09` (매트릭스 요약) | 영상 제작 · 8단계 위저드 | Live (Staging Cloud Run) | — (`E2E-P09a~d` 재생) | **PASS** | Track A 8케이스(7종 제품 + Round 2 중복 제거): 활성 템플릿 **6/6** 전수 히트 · 기대 매칭 **6/6 (100.0%)** · Round 2 중복 제거(`a_jet_umbrella_3d → a_dam_tape_3d`) · 0–10s 스포일러 **0/8건** · `V_det` 1-pass **8/8 (100.0%)** · 평균 풀 사이클 원가 `$0.067511` (총 스위트 `$0.426585`) |
| [`13a_live_track_a_jet_umbrella.mp4`](./e2e_recordings/13a_live_track_a_jet_umbrella.mp4) (**`E2E-P09a`**) | 영상 제작 · 8단계 위저드 | Live (Staging Cloud Run) | `25.80s` / 2,532 KB / 2장 | **PASS** | Case 2 (`prj_95d576c3096b` · `a_jet_umbrella_3d` · 3D 물리): 무편집 전편 `540×960` 30fps · 0–10s 스포일러 `0` · `V_det` 1-pass · `$0.067139` · `-14.2 LUFS` (tail `-39.6 dB`) |
| [`13b_live_track_a_ps2_cafe.mp4`](./e2e_recordings/13b_live_track_a_ps2_cafe.mp4) (**`E2E-P09b`**) | 영상 제작 · 8단계 위저드 | Live (Staging Cloud Run) | `29.17s` / 2,378 KB / 2장 | **PASS** | Case 5 (`prj_b35c70ba6097` · `a_ps2_eoljukah_cafe` · PS2 밈 · `template_native`): 무편집 전편 `540×960` 30fps · 훅 TTS `0` · 이중자막 `0` · `$0.047829` · `-14.1 LUFS` (Act 1 `-14.2 LUFS`, tail `-40.2 dB`) |
| [`13c_live_track_a_office_drama.mp4`](./e2e_recordings/13c_live_track_a_office_drama.mp4) (**`E2E-P09c`**) | 영상 제작 · 8단계 위저드 | Live (Staging Cloud Run) | `29.80s` / 2,172 KB / 2장 | **PASS** | Case 6 (`prj_72b60502bd7f` · `a_office_revenge_drama` · 이직황후 (재혼황후 CF 패러디 · 권고사직 반격) · `template_native`): 무편집 전편 `540×960` 30fps · RPG/GTA HUD `0` · 훅 TTS `0` · 이중자막 `0` · `revisions=0` · `$0.058259` · `-14.0 LUFS` (Act 1 `-13.7 LUFS`, Act 2 `-14.2 LUFS`, tail `-40.3 dB`) |
| [`13d_live_track_a_minimal_domino.mp4`](./e2e_recordings/13d_live_track_a_minimal_domino.mp4) (**`E2E-P09d`**) | 영상 제작 · 8단계 위저드 | Live (Staging Cloud Run) | `23.23s` / 1,917 KB / 2장 | **PASS** | Case 7 (`prj_de825aa5bf96` · `a_domino_docu_3d` · 최소입력·가격생략 엣지): 무편집 전편 `540×960` 30fps · 할루시네이션 가격 `0` · 폴백 `프로필 링크에서 확인 →` · `$0.066924` · `-14.0 LUFS` (tail `-40.2 dB`) |
| [`14_live_track_a_zero_template.mp4`](./e2e_recordings/14_live_track_a_zero_template.mp4) (**`E2E-P10`**) | 영상 제작 · 8단계 위저드 | Live (Staging Cloud Run) | `27.93s` / 2,661 KB / 4장 | **PASS** | 무템플릿 100% Gemini (`use_templates: false`, `prj_7e6472c20482` + AI 콘티 재검증 `prj_4d294db6469d`): `prebuilt_clip=0` · Anthropic `0`건 · `용암 위 쇠구슬 코팅 실험` (`gemini-4-hydrogen`) + AI 콘티 (`gemini-nano-banana-2.1`) + AI 클립 (`gemini-omni-flash-preview`) + 실촬영 본편·엔드카드 · `$1.684034` (AI 콘티 포함 `~$1.78`) · `-14.1 LUFS` |

- **오프라인 테스트 현황 (`c11b5c0` 기준)**: Python `delivery` **7/7** · `integration` **2/2** · `infrastructure` **13/13** 통과 (24자 한글 자동 축소·4종 Figma SSOT 안전 영역 검증 포함), Node **7/7 통과**, Frontend `oxlint` 0 error & `vite build` 통과 (`SAMPLE_*` 누수 0건).
- **실서버 대화형 QA 완료**: `E2E-P03` (실계정 Google 로그인/새로고침 세션 유지) **PASS** · `E2E-P05` (실서버 Paddle Sandbox 테스트 카드 결제 및 `+100` 크레딧 실시간 적립) **PASS** · `E2E-P09` + `E2E-P09a~E2E-P09d` + `E2E-P10` (스테이징 Track A 템플릿 다양성 4종 및 무템플릿 100% Gemini 실시간 풀 생성) **PASS** (나 담당 실서버 E2E 전 항목 완료).

### 5-1. `E2E-L08` · `L10` · `L12` 실행 방법과 발견 사항 (2026-11-28, 상윤님 담당분 대리 녹화)

```bash
node tests/e2e_scripts/run_local_l08_l10_l12.mjs
```

- 과금 호출 없음: 목 플래너 + Track A 로컬 템플릿 + `HOOK_WORKER_MODE=off`. 결제는 Paddle Sandbox 결제창에서 Paddle 공개 테스트 카드로 진행.
- `L10`·`L12` 는 `L08` 이 만든 충전 잔액·완료 영상을 이어서 씁니다(순서대로 한 번에 실행).

| 구분 | 우선순위 | 내용 | 상태 |
|---|---|---|---|
| 결함 | P2 | `명조 임팩트`(serif-outline) 썸네일: 테두리 폭을 두 번 더해 오른쪽 끝을 22px 크게 계산 → 안전 영역 안의 정상 썸네일도 `safe_zone_1_1_ok: false` 로 응답 (`3초 만에`/`물기 순삭` 등 5자·10자 줄에서 재현) | **수정** (`libraries/media-tools/ad_thumbnail_builder.py`) + 회귀 테스트 `tests/delivery/test_thumbnails.py` |
| 기획 | P1 | 결제 성공 후 Paddle 성공 창이 앱 화면 위에 그대로 남음. 뒤에는 이미 `충전 완료!` 가 떠 있지만 사용자가 창의 닫기(X)를 직접 눌러야 `영상 만들러 가기` 를 누를 수 있음 → 완료 이벤트에서 결제창을 닫는 것을 권장 | 미수정 (담당자 결정) |
| 확인필요 | P1 | `POST /v1/uploads/presign` 의 타인 경로 차단이 `user-` 로 시작하는 ID 에만 적용됨. 실제 ID(Google `sub`)는 이 형태가 아니어서 `uploads/<다른 사용자 ID>/…` 로도 업로드 주소가 `200` 으로 발급됨 (`backend/app/server.py`) | 미수정 (담당자 결정) |
| 확인필요 | P1 | `uploads/complete` 가 요청 본문의 `local_path` 를 그대로 믿고 서버 파일을 읽음 (`backend/app/upload_service.py`). 운영에서 외부 입력으로 받을 필요가 있는지 확인 필요 | 미수정 (코드 열람으로만 확인, 실행 검증 안 함) |
| 기획 | P2 | `7/8 영상 확인` 의 `전체 30초 안팎` 문구가 실제 길이(이번 실행 17.9초)와 다름 | 미수정 |

### 5-2. `E2E-P09` · `E2E-P09a~d` 실행 방법과 스테이징 Track A 다양성 · 엣지케이스 검증 요약 (2026-11-29)

```bash
NAPDA_E2E_CLIP=/path/to/natural_12s.mp4 .venv/bin/python tests/e2e_scripts/run_live_track_a_diversity.py
```

- **범위**: 7개 이종 제품 + 1개 Round 2 `"더 뽑기"` 중복 제거(`case8_edge_round2_dedup`) = 총 **8 시나리오 호출**(`E2E-P09`), 그중 3개 장르 + 최소 입력(가격 생략) 엣지케이스 **4종 무편집 풀 렌더**(`E2E-P09a~E2E-P09d`) 완주.
- **개별 풀 영상**: [`13a_live_track_a_jet_umbrella.mp4`](./e2e_recordings/13a_live_track_a_jet_umbrella.mp4) (`25.80s`, 2,532 KB) · [`13b_live_track_a_ps2_cafe.mp4`](./e2e_recordings/13b_live_track_a_ps2_cafe.mp4) (`29.17s`, 2,378 KB, `template_native` `tts=0` `$0.047829` `-14.1 LUFS`) · [`13c_live_track_a_office_drama.mp4`](./e2e_recordings/13c_live_track_a_office_drama.mp4) (`29.80s`, 2,172 KB, 이직황후 CF 패러디 · `template_native` `tts=0` `$0.058259` `-14.0 LUFS`) · [`13d_live_track_a_minimal_domino.mp4`](./e2e_recordings/13d_live_track_a_minimal_domino.mp4) (`23.23s`, 1,917 KB).
- **핵심 실측**: 활성 템플릿 **6/6** 전수 히트(`unique_templates_hit_first7=6/6`), 기대 매칭 **6/6 (100.0%)**, 0–10초 훅 스포일러 **0건 (0/8)**, `V_det` 1-pass 통과 **8/8 (100.0%)**, Round 2 중복 제거 통과(`a_jet_umbrella_3d → a_dam_tape_3d`).
- **렌더 · 비용 실측**: 시나리오 평균 원가 `$0.040975` (`58.433s`), 4종 풀 렌더 모두 `1080×1920` `QC_READY` (`-14.0~-14.2 LUFS`, tail 2s `-39.4~-40.2 dB`), 풀 사이클 평균 원가 **`$0.067511`** (`494.201s`), 전체 스위트 총합 **`$0.426585`**.
- **비차단 관찰 (MVP)**:
  - `backend/app/project_schemas.py`의 `ProductCategory = Literal["living", "kitchen", "stationery"]` 제약으로 `fashion`/`tech`/`pet` 요청 시 HTTP 422가 반환되어 테스트에서 `living`/`stationery`로 매핑.
  - 스테이징 Cloud Run CPU FFmpeg 렌더 포함 풀 사이클 평균 지연이 `494.201s`로 측정되어, 향후 동시성 증가 시 전용 FFmpeg 워커 분리가 유효함.

### 5-3. `E2E-P10` 무템플릿 100% Gemini Track A 실시간 풀 생성 검증 (2026-11-29)

- **실서버 검증**: `POST /v1/projects/{pid}/scenarios`에 `{"provider": "google", "use_templates": false}`를 전달해 템플릿(`prebuilt_clip`)과 Anthropic 호출을 전혀 쓰지 않고 Vertex Gemini만으로 Track A 전 과정을 완주(`prj_7e6472c20482`, `staging-26a1431` + AI 콘티 수정 재검증 `prj_4d294db6469d`, `staging-442610b`).
- **무템플릿 시나리오 · AI 콘티 · 풀 렌더 실측**:
  - `gemini-4-hydrogen` 4단계 블라인드 파이프라인이 `"용암 위 쇠구슬 코팅 실험"`(`extreme_physics_experiment`, `blender_3d_physics`)을 자체 발명(`scenario_a` `$0.020103`, `42.649s` wall, 0–8.85s 스포일러 0건).
  - 초기 검증에서 `_extract_track_a_storyboard`가 무템플릿 Track A에도 템플릿 폴더백으로 4컷을 반환하던 P0 결함을 수정(`442610b`)하고 `gemini-nano-banana-2.1` 3장 AI 콘티 생성(`$0.100800`)을 재검증함.
  - 최종 영상 [`14_live_track_a_zero_template.mp4`](./e2e_recordings/14_live_track_a_zero_template.mp4) (`27.92s`, `1080×1920`, `-14.1 LUFS`, tail `-36.4 LUFS` / `-40.4 dB`, 렌더 원가 `$1.684034`, AI 콘티 포함 `~$1.78`, Anthropic 호출 `0`건).
- **솔직한 품질 베이스라인 관찰 (비차단)**:
  - 템플릿형 Track A(`$0.05~$0.06`) 대비 약 30배 비용의 Custom/Zero-Template 티어로 동작하며, Beat 3 `style_ref` 시각 역행, Beat 4 AI 용기의 CGI 광택감, AI 콘티 4컷 일부 분할 프레임, 단일 Inworld TTS 단조로움은 후속 프롬프트·레퍼런스 체인 개선 대상으로 남김.

### 5-4. 남은 8건 마감: staging 실제 생성 B안 · UI 탐색 · API 리포트 (2026-11-29, 시우님·상윤님 담당분 대리 수행)

```bash
npm --prefix frontend run test:e2e:staging
```

- 대상: `https://napda-staging.vercel.app` → `napda-backend-staging`(리비전 `00028`, 이미지 `6229a73`). 실행 전 staging 에 운영과 같은 Vertex 라운드로빈 설정(`dev1` · `dev2`)을 넣었습니다.
- 사용법과 과금 스위치는 [frontend/e2e/README.md](../frontend/e2e/README.md) 참고.

| 케이스 | 방식 | 결과 | 근거 |
|---|---|---|---|
| `E2E-ABC-B` | staging 실제 생성 (과금) | **PASS** | [`abc_B_hook_e2e.mp4`](./e2e_recordings/abc_B_hook_e2e.mp4) `81.87s`. B 유형 → 시나리오 → 콘티 3장 → 가이드 → 15초 본편 업로드 → 렌더 `202` → 서버 9분 10초 만에 `DELIVERABLE_READY`. 완성 영상 `1080×1920` · `31.6s` · `-14.2 LUFS`. 원가 `$2.336`(호출 21건). 프로젝트 `prj_965ba913d4c6` |
| `E2E-P04` | staging UI (과금 없음) | **PASS (staging)** | [`09_staging_ui_navigation.mp4`](./e2e_recordings/09_staging_ui_navigation.mp4). 모바일 `432×932` · 데스크톱 `1280×800` 에서 홈 → 내 영상 → 탐색 → 프로필, 가로 넘침 0px, 다크 전환·유지·복귀, 스크립트 오류 0건. **운영이 아닌 staging 에서 실행** |
| `E2E-P08a` | `E2E-ABC-B` 실행으로 확인 | **PASS (staging)** | 배포 서버 실제 키 경로: Gemini 시나리오 5 · 콘티 3 · 훅 영상 4 · Inworld 음성 8건 전부 `ok`. 운영 서버에서는 실행하지 않음 |
| `E2E-P08b` | `E2E-ABC-B` 실행으로 확인 | **PASS (staging)** | R2 presign → PUT → `VALIDATED` → 렌더 → `/deliverables` → 완성 MP4 16.3MB 내려받기. FFmpeg 는 별도 워커가 아니라 Cloud Run 컨테이너 안에서 실행 |
| `E2E-L09a` | staging 화면 + API (과금) | **PASS** | [`09ab_staging_scenario_storyboard_ui.mp4`](./e2e_recordings/09ab_staging_scenario_storyboard_ui.mp4)(3배속). 화면: 1/8 → B 유형 → 3/8 시나리오 글 실제 표시(99.5s) → 뒤로 갔다 와도 유지. API(`staging/06`): 생성 → 재생성으로 교체 → 선택 반영, 호출 6건 성공 |
| `E2E-L09b` | staging 화면 + API (과금) | **PASS** | 같은 영상. 화면: 4/8 그림 콘티 이미지 3장 · 설명 3개(83.5s) → 5/8 촬영 가이드. API: 콘티 생성 → 조회 3장 `200` → 다시 만들기. 콘티 수정 전용 API 는 없음 |
| `E2E-L11a` | staging 실제 API (과금 없음) | **PASS (리포트)** | 린트 통과 스펙(과금 구간 1개, 예상 15 크레딧)을 `POST /v1/jobs` 에 `max_credits=1` 로 보냄 → 린트 통과 → `GENERATING` 에서 `Estimated credits 15 exceed max_credits cap 1` 로 차단, 생성 호출 0건(`job_013f93494120`). 서지컬 재시도·스타일 프리셋은 `tests/generation` 5/5(가짜 클라이언트)뿐 |
| `E2E-L11b` | API 리포트 | **PASS** | `tests/narration` 2/2 · `tests/integration` 2/2 + staging Inworld 8건, 완성 영상 `-14.2 LUFS` |

**발견 사항**

| 구분 | 우선순위 | 내용 | 상태 |
|---|---|---|---|
| 결함 | P1 | staging 프론트(`napda-staging.vercel.app`)가 옛 빌드라 렌더 4~5분째에 `앗, 영상이 안 구워졌어요`를 띄움(서버는 정상 완성) | **해결** (2026-11-29 main 과 같은 빌드 `index-DnRsSwIv.js` 로 재배포) |
| 확인필요 | P2 | B 유형으로 만든 프로젝트의 `selected_types` 가 `["A"]` 로 남음 (시나리오 `type` 은 `B`). 프로젝트를 다시 열면 화면이 A 유형으로 표시됨 | **화면 수정** (다시 열 때 고른 시나리오의 유형을 먼저 따름). 서버 값은 그대로 |
| 확인필요 | P2 | 훅 영상 클립 호출 4건은 사용량 기록의 `gcp_project` 가 비어 있어 어느 Vertex 계정이 썼는지 알 수 없음 (시나리오·콘티는 `dev1` 7건 · `dev2` 2건으로 기록됨) | 미수정 |
| 결함 | P1 | 생성 API 가 120초를 넘으면 Vercel 프록시가 연결을 끊음. 화면에서는 그림 콘티에 `HTTP 502`가 뜸. 서버는 계속 생성함. 운영도 같은 `vercel.json` 프록시 규칙을 씀 | **화면 수정** (시나리오 글과 그림 콘티 모두 502·504 를 받으면 오류 대신 프로젝트를 다시 읽으며 최대 5분 기다림, 로컬 E2E `local/11-storyboard-proxy-timeout`). 프록시 제한 자체는 그대로 |
| 결함 | P2 | 옛 생성 경로 `POST /v1/jobs` 가 `LINT_FAILED` 로 죽음: `scripts/ad_gate_a_lint.py` 280행 예외 | 미수정 |
| 확인필요 | P2 | 옛 생성 경로의 예산 상한 판정이 참조 이미지 생성 뒤에 있어, 참조 이미지가 있는 스펙은 상한에 걸려도 이미지 비용이 먼저 나감 (`backend/app/genai_provider.py`, 코드 열람으로 확인) | 미수정 |
| 기획 | P2 | 그림 콘티 화면 문구는 `네 컷이면 끝나요`인데 콘티는 3장 | **수정** (실제 받은 장수로 표시, 그리는 중에는 수를 말하지 않음) |
| 기획 | P2 | 시나리오 글은 약 80초, 콘티는 약 50초 동안 뼈대 화면만 보임. 진행 상황 안내가 없음 | 미수정 |

### 5-5. 화면 약속 대 실제 · 비용 정책 점검 (2026-11-30, 사용자 제보 3건 + 독립 비평 2건)

제보 3건은 이번에 고쳤고, 독립 비평(코드 열람, 실행 없음)에서 나온 나머지는 미수정으로 남깁니다.

| 구분 | 우선순위 | 내용 | 상태 |
|---|---|---|---|
| 결함 | P0 | 만드는 중 화면이 `약 2분 남았어요` · `20%`에서 멈춤. 화면이 고정값을 썼고, 서버 단계 이름(`UPLOADS` · `HOOK` · `BODY`)을 화면이 알아듣지 못함. 실제는 9분 10초 | **수정** (남은 시간·퍼센트 제거, `보통 5~10분 걸려요. N분 N초 지났어요.` + 서버 단계 반영. 6/8 예상 시간도 `보통 5~10분`) |
| 결함 | P0 | 썸네일을 고르기 전인데 7/8 영상에 표지가 이미 붙어 있음. 첫 결과 조회 때 서버가 기본 썸네일을 만들며 영상 앞에 붙였음 | **수정** (기본 썸네일은 이미지만 만들고 영상에는 붙이지 않음) |
| 결함 | P0 | 썸네일을 고쳐도 받는 영상의 표지가 안 바뀜. 서버는 바꾸지만 58초가 걸리는데(staging 실측), `완료`는 기다리지 않고 넘어가고 `영상 내려받기`는 옛 주소를 받았음 | **수정** (`영상 내려받기` · `완료`가 표지 적용이 끝난 뒤의 영상을 씀, 그동안 `표지 붙이는 중…` 표시) |
| 결함 | P1 | 프로젝트를 지우면 일일 생성 한도 기록도 지워져 한도가 0으로 되돌아감 | **수정** (삭제해도 사용 기록 유지) |
| 결함 | P1 | 올리는 중인데 `앞에 1개가 먼저 만들어지는 중이에요`라는 지어낸 대기 순번을 보여 줌 | **수정** (`영상 올리는 중`) |
| 정책 | P0 | `POST /v1/projects/{id}/hooks` 는 영상 모델(건당 약 2.1달러)을 부르는데 크레딧을 차감하지 않음. 화면은 이 API 를 쓰지 않지만 로그인한 사용자가 직접 부를 수 있음 | 미수정 (결정 필요) |
| 정책 | P1 | 시나리오 글 · 그림 콘티는 사용자에게 무료이고, 회사에는 호출당 약 0.02~0.11달러 · 0.10달러가 듦. 횟수 제한이 없었음 | **일부 수정** (시나리오는 프로젝트당 12개 상한 `max_scenarios_per_project`, 넘으면 모델 호출 전에 `429 SCENARIO_LIMIT_REACHED`. 그림 콘티는 시나리오당 한 번만 그리고 재요청에는 저장된 그림을 돌려줌 → 프로젝트당 콘티 생성도 12회로 묶임. 하루 상한과 숫자는 결정 필요) |
| 정책 | P1 | 렌더를 시작한 뒤 취소하면 크레딧은 전액 환불되지만 이미 만든 클립 비용은 나감 | 미수정 (결정 필요) |
| 기획 | P1 | `영상 완성 시 12 크레딧` · `영상 제작 완료 시 차감`이라고 쓰지만 실제로는 만들기를 누를 때 차감하고 실패하면 환불 | 미수정 |
| 기획 | P1 | 일일 생성 한도(기본 3회)를 어느 화면도 알려 주지 않음. 한도에 걸리면 `냅다 쪽 문제예요`로 보임 | 미수정 |
| 기획 | P1 | `전체 30초 안팎`은 보장되지 않음. 설정상 최대 약 39초, 실측 17.9초 · 31.6초 | 미수정 |
| 기획 | P1 | `다 되면 알림으로 알려 드려요`는 탭이 열려 있을 때만 성립 (서버 알림 없음, 30분 뒤 조회 중단) | 미수정 (추정) |
| 기획 | P2 | 표지 없는 원본 영상은 재생 정보가 파일 끝에 있어 7/8 에서 재생 준비가 조금 늦음 | 미수정 |
| 기획 | P2 | 표지를 붙이는 데 58초가 걸림 (영상 전체를 다시 인코딩 + 시안 4종 미리보기 생성) | 미수정 |
