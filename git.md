# Git 협업 규칙 및 배포 파이프라인 (`git.md`)

냅다(NAPDA) 저장소([`muzuksazo/nepda.oficial`](https://github.com/muzuksazo/nepda.oficial))의 브랜치 전략, 커밋/PR 규약, CI/CD 자동 검증·배포 파이프라인, 보안 파일 차단 규칙 및 실제 팀 머지 충돌 방지 사례를 정리합니다.

---

## 1. 브랜치 전략 및 `main` 보호 원칙

1. **`main` 직푸시(Direct Push) 금지**:
   - `main`은 항상 **운영 배포 가능한 상태**를 유지합니다.
   - 모든 변경은 작업 브랜치에서 커밋한 뒤 Pull Request를 생성하고, GitHub Actions CI 통과 및 리뷰 후 머지합니다.
2. **브랜치 네이밍 컨벤션**:
   | 접두사 | 용도 | 실제 PR 브랜치 예시 |
   | --- | --- | --- |
   | `feat/*` | 신규 기능 개발 | `feat/backend-video-pipeline`, `feat/frontend-storybook`, `feat/my-videos-delete`, `feat/admin-stage-cycle-latency` |
   | `fix/*` | 버그 수정·품질 보정 | `fix/body-narration-flow`, `fix/a-template-fast`, `fix/thumbnail-hook-text`, `fix/gemini-storyboard-first-frame` |
   | `perf/*` | 비용·지연·캐시 최적화 | `perf/track-a-cache-vdet-admin-unit-cost` |
   | `docs/*` | 문서·E2E 녹화·제출물 | `docs/e2e-abc-c`, `docs/project-2-submission-docs` |
   | `test/*` | 테스트 보강·E2E 케이스 | `test/e2e-remaining-cases` |

---

## 2. 커밋 메시지 컨벤션

Conventional Commits 스타일을 기본으로 사용합니다.

```text
<type>(<scope>): <변경 내용 요약>
```
- **주요 `type`**: `feat`, `fix`, `perf`, `refactor`, `test`, `docs`, `chore`
- **주요 `scope`**: `backend`, `frontend`, `hookpipe`, `track-a`, `admin`, `thumbnail`, `community`, `my-videos`, `bridge-dev`, `tests`
- **실제 커밋 예시**:
  - `feat(backend): persist SQLite state and usage telemetry to R2 across Cloud Run restarts` (`f53e908`)
  - `feat(track-a): restore direct-cut grammar, $0 R2 keyframe storyboard, and Neon-Critic orchestrator` (`0ba597d`)
  - `fix(hookpipe): use ThinkingLevel.LOW for Gemini 3/4 models instead of thinking_budget` (`7ade35a`)
  - `perf: add Track A prefix cache + V_det, 3-frame body, endcard fixes, and Admin unit cost tables` (`7cad7aa`)
  - `feat(admin): add per-cycle stage cumulative latency average and share` (`b834b24`)

---

## 3. PR → 자동 CI 검증 → 리뷰 → CD 배포 파이프라인

### PR 단계 자동 검증 (Pull Request to `main`)
| 워크플로 | 파일 | 실행 조건 | 검증 항목 |
| --- | --- | --- | --- |
| **CI** | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | `main` push & PR | ① `ubuntu-latest`에 `ffmpeg` + `fonts-noto-cjk` 설치 후 `.venv/bin/python scripts/test-python.py`(**211 tests** + OpenAPI-Orval 패리티), Vercel ASGI 진입점 import 검사<br>② Node 22: `npm test`, `npm run typecheck`, `npm run build`, `npm run build:prototype` |
| **Frontend CI** | [`.github/workflows/ci-frontend.yml`](.github/workflows/ci-frontend.yml) | `main` push & PR | Node 26: `frontend/`에서 `npm ci` → `npm run lint` (`oxlint src`) → `npm run build` (`tsc -b && vite build`) |
| **Vercel Preview** | Vercel GitHub 연동 | PR 푸시마다 자동 | 프론트엔드 프리뷰 URL 자동 생성 및 배포 검증 |

### `main` 머지 후 자동 CD 배포 (Push to `main`)
| 워크플로 | 파일 | 트리거 경로 | 배포 대상 및 사후 검증 |
| --- | --- | --- | --- |
| **CD Cloud Run** | [`.github/workflows/cd-cloudrun.yml`](.github/workflows/cd-cloudrun.yml) | `backend/**`, `libraries/media-tools/**`, `scripts/hookpipe_smoke.py` | Python 211 테스트 통과 → **GCP WIF OIDC** 키리스 인증 → Docker `linux/amd64` 빌드 & Artifact Registry 푸시 → Cloud Run `napda-backend`(`asia-northeast3`) 배포 → `/health`, `/v1/billing/config`, `/v1/auth/me` 스모크 체크 |
| **CD Modal** | [`.github/workflows/cd-modal.yml`](.github/workflows/cd-modal.yml) | `backend/**`, `infra/modal-flux3/**` 등 | 변경 경로 감지 → `verify-backend` 통과 → `modal deploy backend/modal_app.py` 및 GPU 앱 `infra/modal-flux3/modal_app.py` 배포 → `/health` 체크 |
| **Frontend Deployment Check** | [`.github/workflows/cd-frontend.yml`](.github/workflows/cd-frontend.yml) | Vercel `vercel.deployment.success` 이벤트 | `node frontend/scripts/check-deployment.mjs`로 운영 프론트엔드 HTML·에셋·백엔드 프록시 검증 |
| **CD Backend (Vercel)** | [`.github/workflows/cd-backend.yml`](.github/workflows/cd-backend.yml) | `main` push | Vercel 백엔드 배포 및 검증 |
| **Deploy E2E Dashboard** | [`.github/workflows/pages-e2e.yml`](.github/workflows/pages-e2e.yml) | `tests/e2e_dashboard/**`, `tests/e2e_recordings/**` | GitHub Pages(`https://muzuksazo.github.io/nepda.official/`) 자동 배포 |

---

## 4. 시크릿 · 대용량 미디어 `.gitignore` 차단 규칙

[`.gitignore`](.gitignore)를 통해 민감 정보, 대용량 미디어 산출물, 로컬 DB가 저장소에 커밋되는 것을 원천 차단합니다.

- **환경변수·시크릿 차단**: `.env`, `.env.*` 차단 (단, 키 이름 템플릿인 `!.env.example`, `!backend/.env.example`, `!libraries/planner-api/.env.example`만 예외 허용).
- **DB·가상환경·빌드 산출물 차단**: `*.db`, `*.db-wal`, `*.db-shm`, `.venv/`, `node_modules/`, `dist/`, `.vercel`, `__pycache__/`, `*.pyc`.
- **대용량 영상·오디오·3D 원본 차단**: `*.mp4`, `*.mov`, `*.MOV`, `*.wav`, `*.caf`, `*.mp3`, `*.m4a`, `*.zip`, `*.blend`, `*.glb`, `*.hdr`, `backend/data/*`.
  - **예외 허용**: E2E 대시보드 녹화본(`!tests/e2e_recordings/*.mp4`) 및 Track A 기본 템플릿(`!backend/data/templates/track_a/*.mp4`, `manifest.json`)만 명시적으로 추적합니다.

---

## 5. 실제 팀 협업 PR 워크플로 & 머지 충돌 예방 사례

### 주요 머지된 PR 협업 흐름 (#1 ~ #40)
- **계약 우선 병렬 개발 (PR #1 ~ #15)**:
  - 팀원 각자가 동일 API 계약(`contracts/api-spec.md`, `WORKER_CONTRACT.md`) 위에서 **A/B/C 훅 워커**, **백엔드 코어**(PR #13: 인증·프로젝트·업로드·크레딧·7일 만료), **프론트엔드 Storybook 디자인 시스템**(PR #4, #11, #14, #16, #23, #24), **B 훅 파이프라인·Modal 배포**(PR #3, #10, #15, #17, #19, #21), **C 훅 Blender 블록아웃·Gemini 연동**(PR #5, #12, #20, #29)을 독립 브랜치로 병렬 개발해 충돌 없이 통합했습니다.
- **E2E 검증 · 품질 개선 사이클 (PR #25 ~ #38)**:
  - 렌더 폴링 타임아웃/대기 개선(PR #25, #26), 8개 기능 E2E 녹화·대시보드 반영(PR #27, #28), 본편 나레이션 훅 연결(PR #30), Track A 규칙 패스트패스(PR #32), 시나리오 대사/썸네일 훅 문구/내 영상 삭제/커뮤니티 제작자 이름 수정(PR #33~#36, #38)이 작은 PR 단위로 연속 반영되었습니다.

### 실제 머지 충돌 예방 및 복구 사례 (11/29 PR #30/#32 vs 로컬 작업 충돌 방지 → PR #39/#40)
1. **상황**:
   - 11월 28~29일 사이 Track A 비용 최적화 및 Admin 단위 원가 집계를 로컬에서 작업하는 동안, 팀원이 원격 `origin/main`에 **PR #30**(`bf1f002`: `body_edit.py`의 `hook_lines` 본편 이어받기 및 `body_max_target_sec=15.0`)과 **PR #32**(`e7f6cd0`: `a_templates.py` 규칙 통과 시 비평 생략 패스트패스)를 먼저 머지했습니다.
   - 같은 파일(`backend/app/config.py`, `backend/hookpipe/a_templates.py`, `backend/hookpipe/body_edit.py`)을 수정하던 중 `main`에 직접 커밋·푸시할 경우 머지 충돌 및 선행 PR 덮어쓰기 위험이 발생했습니다.
2. **해결 절차 (`git stash` + `git pull --ff-only` + 스코프 분리 피처 브랜치)**:
   ```bash
   # 1) 로컬 WIP 안전 대피
   git stash push -u -m "wip: track-a perf & admin unit cost"

   # 2) main을 원격과 fast-forward 동기화 (PR #30, #32 반영)
   git checkout main
   git pull --ff-only origin main

   # 3) 전용 피처 브랜치 분기 후 변경분 복원 및 충돌 수동 통합
   git checkout -b perf/track-a-cache-vdet-admin-unit-cost
   git stash pop
   ```
   - 이후 PR #30(`body_max_target_sec=15.0`, `hook_lines` 캐시 키)과 PR #32(`critic_verdict.skipped=True`) 로직을 100% 보존한 상태로 Track A 프리픽스 캐싱 + `V_det` + 3프레임 본편 + Admin 사이클/단계별 평균 단가를 통합했습니다.
   - 또한 통합 중 발견된 PR #30 유래 기존 테스트 버그(`test_render_and_attach.py:494`에서 B·C 시나리오 대사가 동일해 본편 캐시가 중복 적중하던 문제)까지 수정 커밋(`d142f68`)으로 정리해 **PR #39**(`0170b88`) 및 후속 **PR #40**(`d2cd9cb`: 사이클당 단계별 누적 지연/비중) 모두 CI Green으로 안전하게 머지했습니다.
