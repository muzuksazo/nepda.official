# 제품 요구사항 명세서 (PRD) — 냅다 (NAPDA)

> **기준일**: 2026-11-29 (`main` 브랜치 `d2cd9cb`, API 명세 `v0.2` 기준)  
> **배포 환경**: 운영 [napda.vercel.app](https://napda.vercel.app) · 스테이징 [napda-staging.vercel.app](https://napda-staging.vercel.app) · E2E QA 대시보드 [muzuksazo.github.io/nepda.official](https://muzuksazo.github.io/nepda.official/)  
> **원본 참조**: [루트 README](README.md) · [API 명세](contracts/api-spec.md) · [워커 계약](backend/bridge-dev/WORKER_CONTRACT.md) · [훅 작업자 PRD v0.2](backend/bridge-dev/PRD.md)

---

## ① 문제 정의 & 타깃 사용자

### 해결하려는 문제
1. **릴스 첫 3초 이탈(Scroll-past) 문제**: 인스타그램 릴스 등 세로 숏폼(`9:16`) 환경에서 시작부터 광고처럼 보이는 영상은 시청자가 3초 이내에 넘겨버린다.
2. **기획·제작 비용 및 시간 병목**: 셀러와 소상공인은 제품 시연 촬영본은 직접 찍을 수 있어도, 시선을 붙잡는 앞부분 **훅(Hook)** 을 매번 기획하고 3D/AI 연출·음성·자막·컷편집까지 외주나 수작업으로 소화할 시간과 예산이 부족하다.
3. **불필요한 영상 생성 낭비**: 시나리오·콘티를 먼저 검증하지 않고 곧바로 유료 영상 생성 모델을 호출하면 의도와 다른 클립이 나와 크레딧과 대기 시간이 낭비된다.

### 타깃 사용자 및 제품 범위
| 항목 | MVP 기준 | 코드/명세 근거 |
| --- | --- | --- |
| **핵심 사용자** | 숏폼 광고를 직접 기획·촬영·게시하는 셀러 및 소상공인 | `README.md` |
| **제품 카테고리** | 자취·생활(`living`), 주방(`kitchen`), 문구(`stationery`) | `backend/app/project_schemas.py` (`ProductInput`) |
| **게시 플랫폼** | 인스타그램 릴스 (`1080x1920`, `9:16`, 30fps CFR, `-14.0 LUFS`) | `backend/hookpipe/media.py`, `WORKER_CONTRACT.md` |
| **서비스 형태** | 모바일 우선(Mobile-first) 반응형 웹 애플리케이션 + Admin 관제 | `frontend/src/App.tsx`, `frontend/src/admin/AdminUsagePage.tsx` |

---

## ② 서비스 범위 & MVP 핵심 흐름

냅다는 시나리오와 촬영 가이드를 먼저 확인한 뒤 촬영본을 연결하는 **가이드 먼저형(Guide-First) 8단계 위저드**를 기본 경로로 제공합니다. 또한 시안 검토를 건너뛰고 바로 업로드·렌더로 진입하는 **건너뛰기(`skip_drafts`)** 경로를 함께 지원합니다.

### 가이드 먼저형 8단계 위저드 (`frontend/src/App.tsx` `CreationStep`)

```text
[1. 제품 정보 입력 (product)]
   └─▶ [2. A·B·C 훅 유형 선택 (hook)] ──(skip_drafts)──────────────┐
          │                                                       │
          ▼                                                       ▼
[3. 글 시나리오 확인 (scenario)] ──▶ [4. 이미지 콘티 확인 (storyboard, 선택)]
          │                                                       │
          ▼                                                       │
[5. 촬영 가이드 확인 (guide)] ──▶ [6. 촬영본 업로드 (upload)] ◀─────┘
                                         │
                                         ▼
                     [7. 훅+본편+팩샷 엔드카드 렌더 (generating)]
                                         │
                                         ▼
                     [8. 결과 재생 (review) → 썸네일·내려받기 (thumbnail)]
```

| 단계 | 화면 / 상태 | 주요 API 및 동작 |
| --- | --- | --- |
| **1. 제품 정보 입력** | `ProductInfoScreen` (`PRODUCT_SAVED`) | 제품명, 카테고리, 핵심 특징(`verified_facts`), 가격/혜택(`price_or_offer`), 타깃, 선택 URL(`source_url`) 입력 → `POST /v1/product-info` 캐싱 및 `POST /v1/projects` 생성 |
| **2. A·B·C 유형 선택** | `HookTypeScreen` | `GET /v1/hook-types`로 교체 테스트 설명 확인 후 A·B·C 중 선택. `skip_drafts` 선택 시 6단계로 직행 |
| **3. 글 시나리오 확인** | `ScenarioScreen` (`SCENARIOS_READY`) | `POST /v1/projects/{id}/scenarios` 호출(유형별 워커/오케스트레이터), 실제 TTS 나레이션·장면 구성 확인 및 **"더 뽑기"**(`round` 누적), `select` 확정 |
| **4. 이미지 콘티 확인** | `StoryboardScreen` (`STORYBOARD_READY`) | 선택형 '그림으로 보기' (`POST /v1/projects/{id}/scenarios/{sid}/storyboard`). Track A는 R2 사전 추출 키프레임으로 `$0` 콘티 제공 |
| **5. 촬영 가이드 확인** | `ShootingGuideScreen` (`GUIDE_READY`) | `POST /v1/projects/{id}/filming-guide`로 컷별 권장 촬영 시간·구도 안내(찍고 돌아와 **내 영상**에서 이어하기 가능) |
| **6. 촬영본 업로드** | `UploadVideoScreen` (`UPLOADS_READY`) | `POST /v1/uploads/presign`으로 R2 Presigned PUT 업로드 후 `POST /v1/projects/{id}/uploads/complete`로 용량·길이·비율 검증 |
| **7. 훅+본편+엔드카드 렌더** | `GeneratingScreen` (`RENDERING`) | `POST /v1/projects/{id}/renders` → 훅 영상/오디오 + 본편(`body_edit.py`, 10~15초) + `$0` 팩샷 엔드카드(`2.0s`) + 3-bus 오디오(`-14.0 LUFS`) + 썸네일 커버 프리펜드(`0.4s`) |
| **8. 결과 재생·썸네일·내려받기** | `VideoReviewScreen` · `ThumbnailDownloadScreen` (`DELIVERABLE_READY`) | `GET /v1/projects/{id}/deliverables` 조회, 4종 썸네일 스타일(`invert-box`, `white-label`, `serif-outline`, `pov-bar`) 문구·강조 편집(`POST /v1/projects/{id}/thumbnail`), MP4/SRT/PNG 내려받기, 커뮤니티 공개(`PATCH /v1/projects/{id}/publish`) |

### 부가 서비스 화면
- **홈 · 커뮤니티 피드** (`HomeScreen`, `CommunityScreen`, `CommunityViewerScreen`): 공개된 릴스 광고 탐색, 제작자 프로필 조회(`GET /v1/community/videos`)
- **내 영상 관리** (`MyVideosScreen`): 진행 중/완료 프로젝트 이어하기 및 일괄/개별 삭제(`DELETE /v1/projects/{id}`)
- **크레딧 지갑 · 충전** (`CreditChargeScreen`, `CreditHistoryScreen`, `ChargeResultScreen`): Google 계정당 무료 1편(`INITIAL_FREE_VIDEOS=1`) + 일일 3회 한도(`DAILY_RENDER_LIMIT=3`) + Paddle Sandbox 결제(`/v1/billing/*`)
- **Admin 관제 페이지** (`frontend/src/admin/AdminUsagePage.tsx`): 프로젝트·사이클(트랙별)·단계별 원가/지연/토큰/산출물 매칭, Vertex 라운드로빈 계정별 원가, Track A R2 템플릿 CRUD, 내부 계정 관리

---

## ③ A · B · C 교체 테스트 정의

냅다는 훅의 기획 문법을 제품 연관도와 **교체 테스트(훅만 떼어 다른 제품 광고 본편에 옮겨 붙일 수 있는가)** 로 명확히 분리합니다 (`contracts/api-spec.md`, `backend/bridge-dev/WORKER_CONTRACT.md`, `backend/app/projects_router.py` `HOOK_TYPE_CATALOG`).

| 유형 | `track_archetype` | 제품과의 관계 | 교체 테스트 판정 기준 | 핵심 제약 및 파이프라인 |
| --- | --- | --- | --- | --- |
| **A안 (무맥락 반전)** | `A_bgrade_reversal` | 제품과 직접 관련 없는 상황·장르로 시작 | 훅만 봐서는 제품을 유추할 수 없으며, **그대로 다른 제품 광고에 연결 가능** | 반전 전 `product_taboo_keywords`·`category_taboo_keywords`·`reference_surface_taboo` **0%** 준수, `0.18~0.32s` `silence_gap` 후 본편 직접 컷(또는 AI 착지) |
| **B안 (정보성 오프셋)** | `B_info_hook_offset` | 자연·물리·생활 원리 정보로 시작해 전환 장면에서 제품과 연결 | 전환 장면(`silence_gap` 앞뒤 `0.8s`/`0.6s`)만 수정하면 **다른 제품 광고로 이식 가능** | 시작 유사도 `hook_similarity_score` `0.40~0.60`, 인접 브릿지 유사도 `>= 0.70`, `"~습니다"` 다큐체, 반전 전 제품명 차단 |
| **C안 (직관 증명)** | `C_direct_proof` | 타깃 불편과 제품 핵심 장점을 첫 컷부터 직결 | 첫 3초만 봐도 제품/카테고리가 유추되어 **다른 제품으로 옮겨 붙이기 어려움** | `verified_facts` `[F##]` 직접 인용, 실물 동작 증명 선배치, Blender 블록아웃 첫 프레임 구도 참고(PR #20) 및 단일 CTA |

> **설계 원칙**: 한 프로젝트에서 A·B·C 유형 설명을 비교해 고를 수 있지만, 비용 통제를 위해 **한 번의 렌더에서 A·B·C 세 편을 동시에 모두 영상으로 생성하는 것은 범위에서 제외**합니다.

---

## ④ 기능 요구사항 (FR-001 ~ FR-015) 및 구현 상태

| ID | 기능 요구사항 | 구현 엔드포인트 / 모듈 | 현재 구현 상태 |
| --- | --- | --- | --- |
| **FR-001** | 제품 정보 입력 + URL 기반 사실 보강 + 1시간 캐싱 | `POST /v1/product-info`, `POST /v1/projects`, `backend/app/product_enrichment.py` | **구현 완료** (SSRF 방어 + `product_info_cache` 3600초 TTL) |
| **FR-002** | A·B·C 훅 유형 메타 설명 및 선택 | `GET /v1/hook-types`, `HookTypeScreen.tsx` | **구현 완료** (`HOOK_TYPE_CATALOG` 교체 테스트 메타 제공) |
| **FR-003** | 제품 정보 기반 시나리오 생성 & "더 뽑기" 누적 | `POST /v1/projects/{id}/scenarios`, `POST .../select`, `backend/hookpipe/` | **구현 완료** (`round` 누적, A/B/C 워커 + fallback, Track A 오케스트레이터) |
| **FR-004** | 선택형 이미지 콘티('그림으로 보기') 생성 | `POST /v1/projects/{id}/scenarios/{sid}/storyboard` | **구현 완료** (Track A `$0` R2 키프레임, Track B/C 이미지 생성·스틸컷 첫 프레임 연동) |
| **FR-005** | 훅 + TTS 단독 생성 및 중간 시안 건너뛰기(`skip_drafts`) | `POST /v1/projects/{id}/hooks`, `GET .../hooks/{hook_id}`, `skip_drafts` | **구현 완료** (`OUTPUT_DIR/{project_id}/{hook_id}/` + R2 업로드 + `skip_drafts` 경로) |
| **FR-006** | 실행 전 예상 크레딧 안내, 무료 한도 및 지갑/결제 | `POST /v1/projects/{id}/estimate`, `/v1/billing/*`, `DAILY_RENDER_LIMIT=3` | **구현 완료** (`credit_wallets`, `credit_ledger`, Paddle Sandbox 연동, 내부 계정 면제) |
| **FR-007** | 시나리오 기반 장면별 촬영 가이드 생성 | `POST /v1/projects/{id}/filming-guide`, `filming_guide_service.py` | **구현 완료** (목표 본편 길이 및 컷별 촬영 가이드 반환) |
| **FR-008** | Google One Tap 로그인 & 프로젝트 이어하기 | `POST /v1/auth/google`, `GET /v1/auth/me`, `GET /v1/projects`, `GET /v1/projects/{id}` | **구현 완료** (`napda_session` 7일 HttpOnly 쿠키, R2 SQLite 복원) |
| **FR-009** | 촬영본 멀티클립 R2 업로드, `ffprobe` 검증 & 본편 컷편집 | `POST /v1/uploads/presign`, `POST .../uploads/complete`, `POST .../body`, `body_edit.py` | **구현 완료** (1~20개, 100MB/파일, 5~90초 총 길이 검증, 10~15초 본편 자동 컷편집) |
| **FR-010** | 훅 + 본편 + 팩샷 엔드카드 결합 및 비동기 렌더 | `POST /v1/projects/{id}/renders`, `POST .../renders/cancel`, `HookPipeline` | **구현 완료** (훅+본편+2.0초 엔드카드+자막 번인+취소 시 환불) |
| **FR-011** | 한국어 숏폼 TTS 내레이션 & 3-bus 오디오 믹싱 | `tts_service.py` (`Inworld TTS-2` / `Gemini TTS`), `audio_mix.py` | **구현 완료** (VO 사이드체인 덕킹, BGM/SFX 3-bus, 2-pass `-14.0 LUFS` 마스터링) |
| **FR-012** | 결과 영상 스트리밍 재생 및 워닝/상태 동기화 | `GET /v1/projects/{id}/deliverables`, `GET /v1/media/{token}` | **구현 완료** (Range 스트리밍 및 R2 Presigned GET 재서명) |
| **FR-013** | 썸네일 4종 생성·문구 커스터마이징 & 파일 내려받기 | `POST /v1/projects/{id}/thumbnail`, `thumbnail_service.py` | **구현 완료** (`cover.png`, `master_with_cover.mp4`, `master.mp4`, `final.srt`) |
| **FR-014** | AI 라벨 안내(`AI 연출 포함`) & 7일 보관 후 자동 만료 | `retention.py` (`RETENTION_TTL_DAYS=7`), `AIDisclosureInfo` | **구현 완료** (만료 시 `410 PROJECT_EXPIRED` 및 `prune_expired_data` 일괄 삭제) |
| **FR-015** | 업로드 먼저형(보류) / 가이드 먼저형 완주 & 커뮤니티 공유 | `PATCH /v1/projects/{id}/publish`, `GET /v1/community/videos`, `DELETE /v1/projects/{id}` | **가이드 먼저형 + 커뮤니티 구현 완료** / **업로드 먼저형은 의도적 보류** |

---

## ⑤ 성공 지표 & 개선 전후 실측 요약

### Track A (무맥락 반전) 1편 제작 원가·지연 개선 추이 (실측, `admin_summary_staging.json`)
| 단계 / 버전 | 아키텍처 핵심 변경 | 1편당 원가 (USD) | 총 API 지연 | 비고 / 실측 근거 |
| --- | --- | --- | --- | --- |
| **v1 (초기, `prj_90e36a42bd2a`)** | Hydrogen 단일 LLM + Omni AI 착지 클립 생성 | `$0.8625` | `170.6s` (`170,572ms`) | 착지 AI 클립 비용 지배 + 스토리보드 트래픽 캅 오류 |
| **v2 (`0ba597d`, `prj_4e568b564102`)** | Neon Planner + 5축 Critic + `$0` R2 키프레임 콘티 + 본편 직접 컷 | `$0.1629` | `111.5s` (`111,480ms`) | AI 착지 클립 제거(`-81.1%` 원가) |
| **v3 (`7ade35a`, `prj_4e34d4ca9a56`)** | Gemini 3/4 `ThinkingLevel.LOW` 적용 + 상업용 엔드카드 | `$0.1194` | `92.1s` (`92,052ms`) | 사고 토큰 과금 절감 및 400 오류 해결 |
| **v4 (`0170b88`, PR #39, `prj_2993ce7f25de`)** | 정적 카탈로그 `system_instruction` 프리픽스 캐시 구조 + `$0` 결정론적 검증 `V_det` + PR #32 규칙 통과 시 비평 생략 + 3프레임 본편(`20%/50%/80%`, `scale=240:-2`) | **`$0.059401`** (**-93.1%**) | **`48.6s`** (`48,639ms`, v3 대비 **-47.2%** / v1 대비 **-71.5%**) | 스테이징 E2E 벤치마크 `prj_2993ce7f25de` 실측 (`admin_usage_run1.json`) |

### 단계별 상세 실측 (`prj_2993ce7f25de`, 총 6회 호출 / 48.6초 / `$0.059401`)
| 단계 (`stage`) | 모델 | 호출 수 | 입력/출력/사고 토큰 또는 매체량 | 실측 원가 (USD) |
| --- | --- | :---: | --- | :---: |
| `a_template` (A안 템플릿 매칭) | `gemini-4-neon` | 1 | `2,852` / `409` / `1,386` tok | `$0.035481` |
| `body_script` (본편 대본·컷 기획) | `gemini-4-hydrogen` | 1 | `4,770` / `330` / `1,312` tok | `$0.019470` |
| `tts` (훅 나레이션 TTS) | `inworld-tts-2` | 1 | `88` chars | `$0.002200` |
| `body_tts` (본편 나레이션 TTS) | `inworld-tts-2` | 3 | `90` chars (`29+26+35`) | `$0.002250` |
| **합계** | — | **6** | 캐시 히트 `0`, 에러 `0` | **`$0.059401`** |

### 품질 · 운영 안정성 · 자동 검증 지표
- **운영 관제 실측 (`admin_summary_v2_prod.json`)**: 프로덕션 7개 프로젝트 / 122회 AI API 호출 기준 **에러 0건(`error_calls=0`)**, **단가 누락 0건(`unpriced_calls=0`)**. 트랙별 완료 사이클 평균 원가 A안 `$0.39819`(최소 `$0.10195`), B안 `$2.234934`, C안 `$3.073132`.
- **팩샷 엔드카드 하단 자막 유입**: `endcard.py`에 세로 자막 영역 제거 상단 크롭(`0 .. 0.69*h`)을 적용해 **자막 침범 0건** 확보.
- **백엔드 회귀 & OpenAPI 패리티 테스트**: GitHub Actions Linux CI(`CI` run `46210110753`, `d2cd9cb`) 기준 **211/211 테스트 통과 (`466.16s`)**.
- **프론트엔드 빌드 & 린트**: `npm --prefix frontend run lint` (`oxlint src`: 0 errors) 및 `npm --prefix frontend run build` (`tsc -b && vite build`: PASS).

### Track A 다품목 다양성 & 엣지케이스 실서버 검증 (`E2E-P09`, 스테이징 8케이스 · 4종 풀 렌더)
실행 스크립트: [`tests/e2e_scripts/run_live_track_a_diversity.py`](tests/e2e_scripts/run_live_track_a_diversity.py) · [E2E 대시보드 `E2E-P09`](https://muzuksazo.github.io/nepda.official/)

| 케이스 ID | 제품명 (API 카테고리) | 선택 템플릿 (`a_genre_archetype`) | 0–10s 스포일러 / `V_det` | 풀 렌더 결과 (`1080×1920`, `QC_READY`) |
| --- | --- | --- | :---: | --- |
| `case1_domino` | 접이식 대용량 수납박스 (`living`) | `a_domino_docu_3d` (`mock_documentary`, 적중) | `0` / 1-pass | 시나리오 `$0.037113` (`19.022s`) |
| `case2_wind_umbrella` | 카본 10살 방풍 장우산 (`living`) | `a_jet_umbrella_3d` (`mock_documentary`, 적중) | `0` / 1-pass | **`25.8s` · `-14.2 LUFS` · tail `-39.6 dB` · `$0.067139`** (`666.074s`, `cached_tokens=811`) |
| `case3_dam_silicone` | 싱크대 배수구 방수 실리콘 매트 (`living`) | `a_dam_tape_3d` (`mock_documentary`, 적중) | `0` / 1-pass | 시나리오 `$0.041484` (`22.747s`) |
| `case4_subway_backpack` | 초경량 출퇴근 슬림 백팩 (`living` ← `fashion` 매핑) | `a_ps2_subway_rush` (`absurd_skit`, 적중) | `0` / 1-pass | 시나리오 `$0.036279` (`89.254s`) |
| `case5_cafe_tumbler` | 24시간 보냉 스텐 텀블러 (`living`) | `a_ps2_eoljukah_cafe` (`absurd_skit` · `template_native`, 적중) | `0` / 1-pass (`tts=0`) | **`29.17s` · `-14.1 LUFS` (Act 1 `-14.2 LUFS`) · tail `-40.2 dB` · `$0.047829`** (`377.811s`) |
| `case6_office_labeler` | 무선 데스크 미니 라벨프린터 (`stationery` ← `tech` 매핑) | `a_office_revenge_drama` (`이직황후` CF 패러디 · `absurd_skit` · `template_native`, 적중) | `0` / 1-pass (`tts=0`) | **`29.8s` · `-14.0 LUFS` (Act 1 `-13.7 LUFS` · Act 2 `-14.2 LUFS`) · tail `-40.3 dB` · `$0.058259`** (`414.281s`, `prj_72b60502bd7f`) |
| `case7_edge_minimal` | 고양이 저자극 죽은털 제거 빗 (`living` ← `pet` 매핑, 가격 생략·특징 1개) | `a_domino_docu_3d` (`mock_documentary`) | `0` / 1-pass | **`23.233s` · `-14.0 LUFS` · tail `-40.2 dB` · `$0.066924`** (`383.42s`) |
| `case8_edge_round2_dedup` | `case2_wind_umbrella` Round 2 "더 뽑기" | `a_dam_tape_3d` (!= `a_jet_umbrella_3d`) | `0` / 1-pass | 중복 제거 통과 (`$0.041664`, `19.724s`) |

- **집계 요약**: 활성 템플릿 **6/6** 전수 히트(`unique_templates_hit_first7=6/6`) · 기대 매칭 **6/6 (100.0%)** · 스포일러 토큰 **0건 (`0/8`)** · `V_det` 1-pass **8/8 (100.0%, `revisions=0`)** · 시나리오 평균 `$0.040975` (`58.433s`) · 4종 풀 사이클 평균 **`$0.067511`** (`494.201s`) · 전체 스위트 총 원가 **`$0.426585`**.
- **무템플릿 100% Gemini Track A 베이스라인 (`E2E-P10`)**: `POST /v1/projects/{pid}/scenarios`에 `use_templates: false` 옵션(`provider: "google"`) 추가 후 스테이징에서 템플릿·Anthropic 0건으로 4단계 블라인드 파이프라인(`gemini-4-hydrogen`, `"용암 위 쇠구슬 코팅 실험"`) + AI 콘티(`gemini-nano-banana-2.1`) + 720p 풀 렌더(`27.92s`, `1080×1920`, `-14.1 LUFS`) 완주 확인. 총 원가 `$1.684034`(AI 콘티 포함 `~$1.78`)로 템플릿형(`$0.05~$0.06`) 대비 ~30배 비용의 Custom/Zero-Template 티어로 동작함([`tests/e2e_recordings/14_live_track_a_zero_template.mp4`](tests/e2e_recordings/14_live_track_a_zero_template.mp4)).
- **비차단 MVP 관찰 사항**:
  1. `ProductCategory` Enum(`backend/app/project_schemas.py`: `Literal["living", "kitchen", "stationery"]`)이 `fashion`/`tech`/`pet` 요청 시 HTTP 422를 반환하여 매핑 후 검증함(최종 프로젝트 시 카테고리 확장 여지).
  2. 스테이징 Cloud Run CPU FFmpeg 렌더 시간(`355.443s~441.519s`, 풀 사이클 평균 `494.201s`)이 길어 향후 동시 부하 증가 시 비동기 워커 분리가 권장됨.

---

## ⑥ 예외 상황 · 안정성 방어 정의

| 위협 / 예외 상황 | 방어 메커니즘 | 구현 위치 |
| --- | --- | --- |
| **SSRF (내부망/메타데이터 URL 탈취)** | `source_url` 입력 시 `http`/`https` 스킴만 허용, `localhost`/`.local`/`.internal` 차단, `socket.getaddrinfo`로 해석된 모든 IP에 `ip.is_global` 검증, 리다이렉트 최대 4홉마다 재검사, `1MB` 바이트 상한 및 `5s` 타임아웃 | `backend/app/product_enrichment.py` (`is_safe_public_url`, `_fetch_safe_html`) |
| **비정상 업로드 / 길이·용량 초과** | 클립 1~20개 제한, 파일당 `100MB`(`104,857,600` bytes) 상한, `ffprobe` 실측 기반 총 길이 `5.0~90.0초` 검증(`400 INVALID_UPLOAD_LIMIT`), 가로(`16:9`)·길이 편차는 비차단 `warnings[]` 반환 후 `blur-bleed` 자동 보정 | `backend/app/upload_service.py` (`validate_and_complete_uploads`) |
| **렌더 실패·취소 시 크레딧 손실 및 폭주 과금** | 렌더 접수 전 `deduct_wallet_credits` 원자적 사전 차감, 실패(`FAILED`) 또는 사용자 취소(`CANCELED`) 시 `jobs.refunded_credits` 확인 후 `_refund_job_credits_once`로 정확히 1회 자동 환불. 일일 `DAILY_RENDER_LIMIT=3` 및 훅당 최대 AI 클립 `45초` 상한(`HOOK_MAX_CLIP_SEC_PER_HOOK=45`) 적용 | `backend/app/projects_router.py`, `backend/app/config.py` |
| **시크릿 노출 · 권한 우회** | `.gitignore`로 `.env*` 및 대용량 미디어(`*.mp4`, `*.db`) 차단, GCP Secret Manager / GitHub Secrets / Modal Secret / Vercel Env 격리, Workload Identity Federation(WIF OIDC) 키리스 인증, HMAC-SHA256 서명 `HttpOnly` 세션 쿠키(`napda_session`), `_get_owned_project` 소유자 격리 및 `ADMIN_EMAILS`/`API_BEARER_TOKEN` 어드민 분리 | `backend/app/auth.py`, `backend/app/admin_router.py`, `.gitignore` |
| **서버 재시작 유실 · 7일 만료 데이터 잔존** | 시작 시 R2 `_state/napda_jobs.db` 복원 + `recover_orphaned_jobs`로 중단된 `QUEUED`/`RUNNING` 작업 실패 처리 및 복구, 변경 시 2초 디바운스 + 종료 시 `flush()` 백업. 생성 후 `7일`(`RETENTION_TTL_DAYS=7`) 경과 시 `410 PROJECT_EXPIRED` 차단 및 `prune_expired_data`로 R2 객체·로컬 파일·DB 행 일괄 삭제 | `backend/app/db_persistence.py`, `backend/app/retention.py` |

---

## ⑦ 제외 범위 · 설계 트레이드오프 · 회고

### 이번 2차 프로젝트 제외 범위
- **유료 실결제 오픈**: Paddle Billing v2 연동(`create_transaction`, Webhook 서명 검증, `credit_ledger` 멱등 적립)은 Sandbox(`PADDLE_ENVIRONMENT=sandbox`)로 검증 완료했으며, 실사업자 정산 오픈은 제외.
- **인스타그램 자동 게시 & 네이티브 앱**: 릴스 파일·자막·썸네일 내려받기 및 `AI 연출 포함` 가이드까지만 제공.
- **타사 인기 영상 V2V 리스킨 & 자체 파인튜닝**: 저작권·초상권 리스크 방지를 위해 원리 추상화(`skills/principle-only-hook-abstraction`) 기반 자체/합법 생성만 허용.
- **업로드 먼저형 흐름**: 가이드 먼저형 완주 검증을 우선하기 위해 의도적으로 보류.

### 핵심 설계 트레이드오프
1. **SQLite WAL + R2 스냅샷 vs 관리형 RDBMS**: Cloud Run 무상태 컨테이너 환경에서 초기 구축 속도와 운영비(`$0` DB 호스팅)를 얻기 위해 SQLite WAL과 R2 스냅샷(`sqlite3.Connection.backup`)을 채택했습니다. 단일 인스턴스·적정 동시성에서는 안정적이나, 다중 인스턴스 수평 확장 시 쓰기 경합이 발생할 수 있으므로 최종 프로젝트 단계에서 Cloud SQL(PostgreSQL) 마이그레이션을 검토합니다.
2. **Track A 사전 제작 3D 템플릿 vs 매회 실시간 AI 영상 생성**: 매번 AI 영상 모델을 호출하는 대신 R2에 적재된 물리 3D 템플릿 + 정적 카탈로그 프롬프트 + 결정론적 검증(`V_det`) + 본편 직접 컷을 결합해 1편 원가를 `$0.8625 → $0.0594`(-93.1%)로 낮췄습니다. 소재 고갈을 막기 위해 Admin UI에서 템플릿을 직접 등록/관리할 수 있는 CRUD를 함께 구현했습니다.
3. **자체 호스팅 GPU(Modal FLUX + MiniMax) + Vertex AI 라운드로빈**: 단일 API 쿼터/과금 집중을 피하기 위해 `GCP_VERTEX_ROUTING_MODE=round_robin` 다중 프로젝트 분산과 Modal 서버리스 GPU(`HOOK_MEDIA_ENGINE=selfhosted`) 스위치를 병행 설계했습니다.

### 회고 및 최종 프로젝트 다음 단계
- **Track B / C 원가 최적화 이식**: Track A에서 검증한 정적 시스템 프리픽스 캐시, 결정론적 린트 게이트, 최소 프레임 본편 분석을 Track B(`$2.23/건`)와 Track C(`$3.07/건`)에도 확장해 전체 평균 사이클 원가를 추가 절감할 예정입니다.
- **비동기 큐 분리 및 DB 확장**: Cloud Run 백그라운드 태스크를 Cloud Tasks/Pub/Sub + PostgreSQL로 분리해 다중 인스턴스 오토스케일링 시에도 멱등한 상태 전이를 보장할 계획입니다.
- **프론트엔드 E2E 자동화 확대**: 현재 Playwright E2E 녹화·검증과 Storybook 컴포넌트를 연결했으며, 최종 단계에서는 CI 단계에서 모바일 뷰포트 회귀 테스트를 완전 자동화할 계획입니다.
