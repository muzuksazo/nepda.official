# Playwright E2E 사용법

냅다 E2E는 세 묶음입니다. **평소에는 `local`만 돌리면 됩니다.** 돈이 드는 실제 AI 생성은 `staging`에서만 합니다.

| 묶음 | 대상 | 로그인 | 과금 | 언제 쓰나 |
|---|---|---|---|---|
| `local` (11개) | 내 PC에 자동으로 뜨는 격리 서버 | 자동 (테스트용 세션) | 없음 | 개발 중, PR 올리기 전 |
| `staging` (8개) | `napda-staging.vercel.app` | 자동 (staging 세션) | 기본 없음, `@paid` 4개만 있음 | 실제 AI·R2·Cloud Run 확인 |
| `live` (3개) | `napda.vercel.app` (운영) | Google 로그인 1회 저장 | 위저드 스펙만 있음 | 배포 직후 확인 |

## 1. 처음 한 번만

저장소 루트에서 실행합니다.

```bash
uv venv .venv --python 3.12
```

```bash
uv pip install --python .venv/bin/python -r backend/requirements.txt
```

```bash
npm --prefix frontend ci
```

```bash
npm --prefix frontend exec playwright install chromium
```

`local` 묶음은 `ffmpeg`와 `ffprobe`가 PATH에 있어야 합니다.

## 2. 실행

```bash
npm --prefix frontend run test:e2e:local
```

```bash
npm --prefix frontend run test:e2e:staging
```

```bash
npm --prefix frontend run test:e2e:live
```

단계별로 화면을 보면서 돌리려면 Playwright UI를 엽니다. 왼쪽 목록에서 ▶를 누르면 실행되고, 오른쪽에서 단계별 화면과 네트워크 요청을 되감아 볼 수 있습니다.

```bash
npm --prefix frontend run test:e2e:ui
```

## 3. 내 담당만 골라 돌리기

스펙마다 담당자와 영역 태그가 붙어 있습니다. Playwright UI 검색창에 태그를 입력하거나 `--grep`을 씁니다.

| 태그 | 뜻 |
|---|---|
| `@owner-me` | 윤여원 (A안 · 인증 · 결제 · 인프라) |
| `@owner-siwoo` | 시우님 (B안 · 시나리오 · 콘티) |
| `@owner-sangyoon` | 상윤님 (C안 · UI · 업로드 · 미디어) |
| `@auth` `@billing` `@explore` `@wizard` `@media` `@admin` `@smoke` | 영역 |
| `@local` `@staging` `@live` | 묶음 |
| `@paid` | 실제 AI를 호출해 돈이 드는 스펙 |

```bash
npm --prefix frontend run test:e2e:local -- --grep @owner-sangyoon
```

## 4. `local` — 과금 없는 기본 묶음

- 실행하면 임시 SQLite DB, 가짜 플래너, 백엔드, 프론트를 자동으로 띄우고 끝나면 지웁니다. 저장소 파일은 건드리지 않습니다.
- 로그인, 로그아웃, 크레딧 부족(402), 8단계 위저드, 업로드 검증, 썸네일·Range 재생, 관리자 템플릿을 다룹니다.
- 포트 `18791` · `18086` · `15179`를 고정으로 씁니다. **두 군데서 동시에 돌리면 `EADDRINUSE`로 전부 실패합니다.** Playwright UI를 켜 둔 채 터미널에서 또 돌리지 마세요.
- 11개 전체가 약 6분 걸립니다.

## 5. `staging` — 실제 클라우드 확인

- Google 로그인 없이 자동으로 로그인합니다. staging 전용 시크릿으로 테스트 세션을 만들기 때문에 **GCP Secret Manager의 `napda-staging-session-secret` 읽기 권한**이 필요합니다. 권한이 없으면 윤여원에게 요청하세요.
- 권한 대신 값을 직접 받았다면 환경변수 `NAPDA_SESSION_SECRET`으로 넘겨도 됩니다. 파일에 적거나 커밋하지 마세요.
- 세션 쿠키가 기록에 남지 않도록 `staging` 묶음은 trace를 끕니다. 영상과 스크린샷은 남습니다.

| 스펙 | 과금 | 내용 |
|---|---|---|
| `01-preflight` | 없음 | 서버 상태, Vertex 라운드로빈 계정 2개 이상, A/B/C 작업자, 키 준비 |
| `02-auth-session` | 없음 | 자동 로그인 → 홈 → 1/8 제품 정보 |
| `03-paid-hook-wizard` (B안, C안) | **있음** | 실제 생성으로 1/8 → 7/8 완주 |
| `04-ui-navigation` | 없음 | 로그인 후 홈 · 내 영상 · 탐색 · 프로필, 모바일·데스크톱, 다크모드 (`E2E-P04`) |
| `05-completed-project-review` | 없음 | 완성 프로젝트 다시 열기 → 8/8 썸네일 4종 → 7/8 재생. `E2E_STAGING_PRODUCT_NAME` 을 줘야 실행 |
| `06-planning-storyboard-api` | **있음** (약 0.2달러) | 시나리오 생성 → 교체 → 선택 → 콘티 생성 · 조회 · 다시 만들기 (`E2E-L09a` · `L09b`). 백엔드 주소로 직접 호출 |
| `07-scenario-storyboard-ui` | **있음** (약 0.2달러) | 화면으로 유형 선택 → 시나리오 글 → 그림 콘티 → 촬영 가이드 (`E2E-L09a` · `L09b`). 영상 생성은 안 함 |

### 과금 스펙 돌리기 (B안 · C안 담당자용)

기본 실행에서는 건너뜁니다. 돌릴 때만 스위치를 켭니다.

```bash
E2E_ALLOW_PAID=1 E2E_UPLOAD_CLIP=/절대/경로/본편.mp4 npm --prefix frontend run test:e2e:staging -- --grep E2E-ABC-B
```

- C안은 `--grep E2E-ABC-C`로 바꿉니다.
- `E2E_UPLOAD_CLIP`: 8초 이상 본편 영상 경로.
- `E2E_STAGING_USER_ID`, `E2E_STAGING_EMAIL`: 크레딧이 있는 내부 테스트 계정. 지정하지 않으면 `e2e-staging-smoke` 계정으로 들어가며 크레딧이 없어 6/8에서 막힙니다.
- `NAPDA_ADMIN_BEARER`: 넘기면 끝에서 프로젝트 원가를 조회해 `E2E_COST_CAP_USD`(기본 3.5달러)를 넘으면 실패 처리합니다.
- 영상 모델은 초당 과금이라 한 건에 2~3달러가 나올 수 있습니다. 돌리기 전에 `01-preflight`가 통과하는지 먼저 보세요.
- B안은 2026-11-29 에 한 번 돌렸습니다: 원가 2.34달러, 서버 렌더 9분 10초. C안은 아직 실행하지 않았습니다.
- 생성 API 가 120초를 넘으면 Vercel 프록시가 끊어 화면에 `HTTP 502`가 뜰 수 있습니다. `07` 스펙은 사용자처럼 `다시 시도하기`를 눌러 이어 가고, 그 사실을 결과에 남깁니다.
- staging 프론트는 수동 배포입니다(`cd frontend && vercel deploy --prod`). main 과 빌드가 다르면 화면 결과가 달라지니 돌리기 전에 맞춰 주세요. 2026-11-29 에 main 과 같은 빌드로 맞췄습니다.

## 6. `live` — 운영 서버

- `01-prod-smoke`, `02-explore-playback`은 로그인 없이 바로 돕니다.
- `03-create-video-wizard`는 로그인이 필요합니다. 아래 명령으로 브라우저가 열리면 Google 로그인을 한 번 합니다. 세션은 `frontend/.playwright/auth.json`(gitignore됨)에 저장되고 7일간 재사용됩니다.

```bash
npm --prefix frontend run test:e2e:auth
```

- 이 스펙은 운영 서버에서 실제 시나리오·콘티 생성을 호출합니다. 과금 확인이 목적이면 `staging`을 쓰세요.
- 운영 `SESSION_SECRET`으로 세션을 만드는 방식은 쓰지 않습니다.

## 7. 결과 보기

- 실패하면 `frontend/test-results/<스펙 이름>/`에 스크린샷, 영상, `error-context.md`가 남습니다.
- HTML 보고서는 아래 명령으로 엽니다.

```bash
npm --prefix frontend exec playwright show-report
```

- `test-results/`, `playwright-report/`, `.playwright/`는 커밋되지 않습니다.

## 8. 새 스펙 추가 규칙

1. 과금이 없으면 `e2e/local/`, 실제 클라우드가 필요하면 `e2e/staging/`에 둡니다.
2. 제목 뒤에 `{ tag: ['@owner-…', '@영역', '@묶음'] }`을 붙입니다. 돈이 들면 `@paid`도 붙이고 `test.skip(!PAID_ALLOWED, …)`로 막습니다.
3. `local`은 `e2e/local/fixtures.ts`의 `test`를, `staging`은 `e2e/staging/fixtures.ts`의 `test`를 import합니다.
4. 실제 키, 토큰, 서명된 URL을 스펙이나 픽스처에 적지 않습니다.

## 9. 대시보드와의 관계

[E2E 녹화 대시보드](https://muzuksazo.github.io/nepda.official/)는 `tests/e2e_recordings/`의 영상과 `manifest.json`을 보여 줍니다. 이 Playwright 묶음을 돌린다고 대시보드가 자동으로 바뀌지는 않습니다. 케이스 목록과 결과 기록은 [tests/E2E_TEST_PLAN.md](../../tests/E2E_TEST_PLAN.md)를 따릅니다.
