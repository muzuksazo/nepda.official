# 데이터베이스 및 영속성 아키텍처 (`db.md`)

냅다(NAPDA) 백엔드는 **SQLite WAL (Write-Ahead Logging)** 기반 단일 데이터베이스 파일(`Settings.db_path`, 기본 `backend/data/jobs.db` / Vercel `/tmp/napda/jobs.db`)에 총 **14개 테이블**을 운영하며, 무상태 Cloud Run 컨테이너 재시작에 대비해 **Cloudflare R2 스냅샷 백업·복원**을 결합합니다.

---

## 1. 전체 테이블 목록 (총 14개)

| 출처 모듈 | 테이블 수 | 테이블 목록 |
| --- | :---: | --- |
| [`backend/app/project_store.py`](backend/app/project_store.py) (`ProjectStore`) | **12** | `users`, `projects`, `scenarios`, `render_usage`, `product_info_cache`, `hooks`, `credit_wallets`, `billing_orders`, `credit_ledger`, `paddle_webhook_events`, `api_usage_events`, `internal_accounts` |
| [`backend/app/store.py`](backend/app/store.py) (`JobStore`) | **2** | `jobs`, `past_campaigns` |

> 두 스토어 모두 `sqlite3.connect(..., timeout=30.0)` 및 `PRAGMA journal_mode=WAL;`을 활성화하고 `threading.Lock()`으로 스레드 안전성을 보장합니다.

---

## 2. ERD (`Mermaid erDiagram`)

```mermaid
erDiagram
    users ||--o{ projects : "owns (user_id)"
    users ||--o{ render_usage : "tracks daily quota"
    users ||--o{ product_info_cache : "caches product info"
    users ||--o{ hooks : "owns hook jobs"
    users ||--|| credit_wallets : "has wallet"
    users ||--o{ billing_orders : "places orders"
    users ||--o{ credit_ledger : "records credit delta"
    users ||--o{ api_usage_events : "triggers AI calls"
    users ||--o| internal_accounts : "exempted via email"

    projects ||--o{ scenarios : "contains (project_id)"
    projects ||--o{ hooks : "renders hooks (project_id)"
    projects ||--o{ render_usage : "logs render (project_id)"
    projects ||--o{ api_usage_events : "attributes cost (project_id)"
    projects ||--o| jobs : "latest_job_id"

    scenarios ||--o{ hooks : "selected scenario (scenario_id)"
    billing_orders ||--o| paddle_webhook_events : "transaction_id"
    billing_orders ||--o| credit_ledger : "reference_id = order_id"

    users {
        TEXT user_id PK
        TEXT email
        TEXT name
        TEXT picture
        TEXT created_at
        TEXT last_login_at
    }

    projects {
        TEXT id PK
        TEXT user_id
        TEXT status
        TEXT flow_mode
        TEXT product_json
        TEXT selected_types_json
        TEXT selected_scenario_id
        INTEGER scenario_round
        TEXT filming_guide_json
        TEXT uploads_json
        TEXT latest_job_id
        TEXT expires_at
        TEXT created_at
        TEXT updated_at
        TEXT body_json
        TEXT thumbnail_json
        INTEGER is_public
        TEXT public_caption
    }

    scenarios {
        TEXT scenario_id PK
        TEXT project_id
        TEXT hook_type
        TEXT payload_json
        TEXT storyboard_json
        TEXT created_at
    }

    render_usage {
        INTEGER id PK
        TEXT user_id
        TEXT project_id
        TEXT job_id
        TEXT day_utc
        TEXT created_at
    }

    product_info_cache {
        TEXT product_info_id PK
        TEXT user_id
        TEXT normalized_hash
        TEXT product_json
        TEXT source_url
        TEXT cached_at
        TEXT expires_at
    }

    hooks {
        TEXT hook_id PK
        TEXT project_id
        TEXT user_id
        TEXT scenario_id
        TEXT job_id
        TEXT status
        TEXT tts_json
        TEXT output_dir
        TEXT files_json
        TEXT error
        TEXT created_at
        TEXT updated_at
    }

    credit_wallets {
        TEXT user_id PK
        INTEGER balance
        INTEGER free_videos_remaining
        TEXT created_at
        TEXT updated_at
    }

    billing_orders {
        TEXT order_id PK
        TEXT user_id
        TEXT package_id
        INTEGER credits
        INTEGER amount_krw
        TEXT currency
        TEXT paddle_price_id
        TEXT paddle_transaction_id UK
        TEXT status
        TEXT created_at
        TEXT updated_at
        TEXT completed_at
    }

    credit_ledger {
        TEXT entry_id PK
        TEXT user_id
        INTEGER delta
        INTEGER balance_after
        TEXT reason
        TEXT reference_id
        TEXT metadata_json
        TEXT created_at
    }

    paddle_webhook_events {
        TEXT event_id PK
        TEXT event_type
        TEXT transaction_id
        TEXT payload_json
        TEXT processed_at
    }

    api_usage_events {
        TEXT event_id PK
        TEXT created_at
        TEXT user_id
        TEXT project_id
        TEXT job_id
        TEXT hook_type
        TEXT stage
        TEXT step_name
        TEXT provider
        TEXT model
        INTEGER input_tokens
        INTEGER output_tokens
        INTEGER cached_tokens
        INTEGER thinking_tokens
        TEXT media_unit
        REAL media_qty
        REAL estimated_cost_usd
        TEXT unit_price_label
        TEXT pricing_version
        INTEGER latency_ms
        INTEGER cache_hit
        TEXT status
        TEXT metadata_json
    }

    internal_accounts {
        TEXT email PK
        TEXT note
        TEXT created_at
        TEXT updated_at
    }

    jobs {
        TEXT id PK
        TEXT campaign_id
        TEXT status
        TEXT stage
        TEXT payload_json
        TEXT lint_json
        TEXT generation_json
        TEXT artifacts_json
        TEXT error
        INTEGER deducted_credits
        INTEGER refunded_credits
        TEXT created_at
        TEXT updated_at
    }

    past_campaigns {
        TEXT campaign_id PK
        TEXT a_genre_archetype
        TEXT spec_path
        TEXT created_at
    }
```

---

## 3. 테이블별 상세 스키마 (코드 기준 원문)

### A. `backend/app/project_store.py` (12개 테이블)

#### 1) `users` — Google 계정 사용자
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `user_id` | `TEXT` | `PRIMARY KEY` | Google ID Token `sub` 클레임 |
| `email` | `TEXT` | `NOT NULL` | 사용자 이메일 |
| `name` | `TEXT` | — | 표시 이름 (`ensure_user`로 세션 복구 시 자동 보충) |
| `picture` | `TEXT` | — | 프로필 이미지 URL |
| `created_at` | `TEXT` | `NOT NULL` | 최초 생성 시각 (UTC ISO-8601) |
| `last_login_at` | `TEXT` | `NOT NULL` | 마지막 로그인 시각 |

#### 2) `projects` — 프로젝트 상태 및 산출물 메타
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `id` | `TEXT` | `PRIMARY KEY` | 프로젝트 ID (`prj_...`) |
| `user_id` | `TEXT` | `NOT NULL` | 소유자 `users.user_id` |
| `status` | `TEXT` | `NOT NULL` | `PRODUCT_SAVED`, `SCENARIOS_READY`, `STORYBOARD_READY`, `GUIDE_READY`, `UPLOADS_READY`, `HOOK_RENDERING`, `HOOK_READY`, `RENDERING`, `DELIVERABLE_READY`, `FAILED` |
| `flow_mode` | `TEXT` | `NOT NULL` | `guide_first` \| `skip_drafts` |
| `product_json` | `TEXT` | `NOT NULL` | 제품 정보 JSON (`ProductInput`) |
| `selected_types_json` | `TEXT` | `NOT NULL` | 선택한 훅 유형 배열 (`["A"]` 등) |
| `selected_scenario_id` | `TEXT` | — | 확정 시나리오 ID |
| `scenario_round` | `INTEGER` | `NOT NULL DEFAULT 0` | "시나리오 더 뽑기" 누적 회차 (`ALTER TABLE` 호환 마이그레이션 포함) |
| `filming_guide_json` | `TEXT` | — | 장면별 촬영 가이드 JSON |
| `uploads_json` | `TEXT` | — | 업로드 검증 결과·클립 메타 JSON |
| `latest_job_id` | `TEXT` | — | 최근 렌더 작업 ID (`jobs.id`) |
| `expires_at` | `TEXT` | `NOT NULL` | 만료 시각 (생성일 + `7일`) |
| `created_at` | `TEXT` | `NOT NULL` | 생성 시각 |
| `updated_at` | `TEXT` | `NOT NULL` | 수정 시각 |
| `body_json` | `TEXT` | — | (`ALTER TABLE` 추가) 본편 편집 결과·R2 객체 키 JSON |
| `thumbnail_json` | `TEXT` | — | (`ALTER TABLE` 추가) 썸네일 객체 키·스타일·문구·커버 프리펜드 메타 |
| `is_public` | `INTEGER` | `NOT NULL DEFAULT 0` | (`ALTER TABLE` 추가) 커뮤니티 공개 여부 (`0`/`1`) |
| `public_caption` | `TEXT` | — | (`ALTER TABLE` 추가) 커뮤니티 공유 캡션 |
- **인덱스**: `idx_projects_user_updated ON projects(user_id, updated_at DESC)`

#### 3) `scenarios` — 생성된 훅 시나리오 & 콘티
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `scenario_id` | `TEXT` | `PRIMARY KEY` | 시나리오 ID (`sc_...`) |
| `project_id` | `TEXT` | `NOT NULL` | 소속 프로젝트 ID |
| `hook_type` | `TEXT` | `NOT NULL` | `A` \| `B` \| `C` |
| `payload_json` | `TEXT` | `NOT NULL` | `ScenarioItem` 전체 JSON (`beats`, `ad_spec` 등) |
| `storyboard_json` | `TEXT` | — | 콘티 `frames[]` JSON |
| `created_at` | `TEXT` | `NOT NULL` | 생성 시각 |
- **인덱스**: `idx_scenarios_project ON scenarios(project_id, created_at ASC)`

#### 4) `render_usage` — 일일 무료 생성 한도(`DAILY_RENDER_LIMIT`) 추적
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `id` | `INTEGER` | `PRIMARY KEY AUTOINCREMENT` | 순번 |
| `user_id` | `TEXT` | `NOT NULL` | 사용자 ID |
| `project_id` | `TEXT` | `NOT NULL` | 프로젝트 ID |
| `job_id` | `TEXT` | `NOT NULL` | 작업 ID |
| `day_utc` | `TEXT` | `NOT NULL` | UTC 날짜 (`YYYY-MM-DD`) |
| `created_at` | `TEXT` | `NOT NULL` | 기록 시각 |
- **인덱스**: `idx_render_usage_user_day ON render_usage(user_id, day_utc)`

#### 5) `product_info_cache` — 제품 정보 정규화 해시 캐시 (기본 1시간 TTL)
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `product_info_id` | `TEXT` | `PRIMARY KEY` | 캐시 ID (`pinfo_...`) |
| `user_id` | `TEXT` | `NOT NULL` | 사용자 ID |
| `normalized_hash` | `TEXT` | `NOT NULL` | 정규화된 제품 입력+URL 해시 |
| `product_json` | `TEXT` | `NOT NULL` | 보강된 `ProductInput` JSON |
| `source_url` | `TEXT` | — | 선택적 제품 URL |
| `cached_at` | `TEXT` | `NOT NULL` | 캐시 저장 시각 |
| `expires_at` | `TEXT` | `NOT NULL` | 만료 시각 (`PRODUCT_INFO_CACHE_TTL_SEC=3600`) |
- **인덱스**: `idx_product_info_user_hash ON product_info_cache(user_id, normalized_hash)`

#### 6) `hooks` — v0.2 단독 훅+TTS 작업 상태 및 출력 파일
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `hook_id` | `TEXT` | `PRIMARY KEY` | 훅 ID (`hook_...`) |
| `project_id` | `TEXT` | `NOT NULL` | 프로젝트 ID |
| `user_id` | `TEXT` | `NOT NULL` | 사용자 ID |
| `scenario_id` | `TEXT` | `NOT NULL` | 대상 시나리오 ID |
| `job_id` | `TEXT` | `NOT NULL` | 연결 작업 ID |
| `status` | `TEXT` | `NOT NULL` | `queued` \| `running` \| `done` \| `failed` |
| `tts_json` | `TEXT` | `NOT NULL` | TTS 옵션 JSON (`enabled`, `voice`) |
| `output_dir` | `TEXT` | `NOT NULL` | 저장 경로 (`OUTPUT_DIR/{project_id}/{hook_id}`) |
| `files_json` | `TEXT` | `NOT NULL` | `hook_video`, `tts_audio`, `subtitles_srt`, `scenario_json`, `storyboard_images[]` |
| `error` | `TEXT` | — | 실패 메시지 |
| `created_at` | `TEXT` | `NOT NULL` | 생성 시각 |
| `updated_at` | `TEXT` | `NOT NULL` | 수정 시각 |
- **인덱스**: `idx_hooks_project_created ON hooks(project_id, created_at DESC)`

#### 7) `credit_wallets` — 사용자 크레딧 지갑
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `user_id` | `TEXT` | `PRIMARY KEY` | 사용자 ID |
| `balance` | `INTEGER` | `NOT NULL DEFAULT 0` | 보유 크레딧 잔액 |
| `free_videos_remaining` | `INTEGER` | `NOT NULL DEFAULT 1` | 초기 무료 체험 횟수 (`INITIAL_FREE_VIDEOS=1`) |
| `created_at` | `TEXT` | `NOT NULL` | 생성 시각 |
| `updated_at` | `TEXT` | `NOT NULL` | 수정 시각 |

#### 8) `billing_orders` — Paddle 결제 주문
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `order_id` | `TEXT` | `PRIMARY KEY` | 내부 주문 ID |
| `user_id` | `TEXT` | `NOT NULL` | 구매자 ID |
| `package_id` | `TEXT` | `NOT NULL` | `c30` \| `c100` \| `c300` |
| `credits` | `INTEGER` | `NOT NULL` | 충전 크레딧 수 |
| `amount_krw` | `INTEGER` | `NOT NULL` | 결제 금액 (KRW) |
| `currency` | `TEXT` | `NOT NULL DEFAULT 'KRW'` | 통화 |
| `paddle_price_id` | `TEXT` | `NOT NULL` | Paddle Price ID |
| `paddle_transaction_id` | `TEXT` | `UNIQUE` | Paddle Transaction ID |
| `status` | `TEXT` | `NOT NULL` | `pending` \| `completed` \| 기타 상태 |
| `created_at` | `TEXT` | `NOT NULL` | 생성 시각 |
| `updated_at` | `TEXT` | `NOT NULL` | 수정 시각 |
| `completed_at` | `TEXT` | — | 완료 시각 |
- **인덱스**: `idx_billing_orders_user_created ON billing_orders(user_id, created_at DESC)`

#### 9) `credit_ledger` — 크레딧 원장 (이중 적립 방지)
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `entry_id` | `TEXT` | `PRIMARY KEY` | 원장 ID (`led_...`) |
| `user_id` | `TEXT` | `NOT NULL` | 사용자 ID |
| `delta` | `INTEGER` | `NOT NULL` | 변동량 (`+` 충전, `-` 차감) |
| `balance_after` | `INTEGER` | `NOT NULL` | 반영 후 잔액 |
| `reason` | `TEXT` | `NOT NULL` | 사유 (`paddle_charge` 등) |
| `reference_id` | `TEXT` | `NOT NULL` | 참조 주문/작업 ID (`UNIQUE(reason, reference_id)` 멱등성 보장) |
| `metadata_json` | `TEXT` | `NOT NULL DEFAULT '{}'` | 부가 메타 JSON |
| `created_at` | `TEXT` | `NOT NULL` | 기록 시각 |
- **인덱스**: `idx_credit_ledger_user_created ON credit_ledger(user_id, created_at DESC)`

#### 10) `paddle_webhook_events` — Paddle 웹훅 멱등 처리 로그
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `event_id` | `TEXT` | `PRIMARY KEY` | Paddle Webhook Event ID |
| `event_type` | `TEXT` | `NOT NULL` | 이벤트 유형 (`transaction.completed` 등) |
| `transaction_id` | `TEXT` | — | Paddle Transaction ID |
| `payload_json` | `TEXT` | `NOT NULL` | 수신 웹훅 원본 JSON |
| `processed_at` | `TEXT` | `NOT NULL` | 처리 시각 |

#### 11) `api_usage_events` — AI 모델 호출 원가·지연·산출물 텔레메트리
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `event_id` | `TEXT` | `PRIMARY KEY` | 이벤트 ID (`usg_...`) |
| `created_at` | `TEXT` | `NOT NULL` | 호출 시각 |
| `user_id` | `TEXT` | — | 호출 사용자 ID |
| `project_id` | `TEXT` | — | 연관 프로젝트 ID |
| `job_id` | `TEXT` | — | 연관 작업 ID |
| `hook_type` | `TEXT` | — | `A` \| `B` \| `C` |
| `stage` | `TEXT` | `NOT NULL` | `a_template`, `scenario_a/b/c`, `storyboard`, `ref_image`, `video_clip`, `tts`, `body_script`, `body_tts` |
| `step_name` | `TEXT` | — | 세부 단계 (`plan_template`, `beat_1`, `line_1`, `body_cuts_script` 등) |
| `provider` | `TEXT` | `NOT NULL` | `google` \| `anthropic` \| `inworld` |
| `model` | `TEXT` | `NOT NULL` | 호출 모델 ID |
| `input_tokens` | `INTEGER` | `NOT NULL DEFAULT 0` | 입력 토큰 수 |
| `output_tokens` | `INTEGER` | `NOT NULL DEFAULT 0` | 출력 토큰 수 |
| `cached_tokens` | `INTEGER` | `NOT NULL DEFAULT 0` | 캐시 적중 입력 토큰 수 (90% 할인 적용) |
| `thinking_tokens` | `INTEGER` | `NOT NULL DEFAULT 0` | 사고(Thinking) 토큰 수 |
| `media_unit` | `TEXT` | — | `image` \| `sec` \| `char` |
| `media_qty` | `REAL` | — | 매체 수량 (이미지 장수, 영상 초, 글자 수) |
| `estimated_cost_usd` | `REAL` | — | 추정 비용 (USD) |
| `unit_price_label` | `TEXT` | — | 적용 단가 라벨 (`$1.5/$7.5 / 1M tok` 등) |
| `pricing_version` | `TEXT` | `NOT NULL DEFAULT '2026-11'` | 단가표 버전 |
| `latency_ms` | `INTEGER` | `NOT NULL DEFAULT 0` | 소요 시간 (ms) |
| `cache_hit` | `INTEGER` | `NOT NULL DEFAULT 0` | 캐시 히트 여부 (`0`/`1`) |
| `status` | `TEXT` | `NOT NULL DEFAULT 'ok'` | `ok` \| `error` |
| `metadata_json` | `TEXT` | `NOT NULL DEFAULT '{}'` | `vertex_profile`, `gcp_project`, `object_key`, `prompt_preview`, `response_preview` 등 |
- **인덱스**:
  - `idx_api_usage_created ON api_usage_events(created_at DESC)`
  - `idx_api_usage_project ON api_usage_events(project_id, created_at ASC)`
  - `idx_api_usage_provider_model ON api_usage_events(provider, model, created_at DESC)`

#### 12) `internal_accounts` — 일일 한도·크레딧 차감 면제 내부 테스트 계정
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `email` | `TEXT` | `PRIMARY KEY` | 정규화된 소문자 이메일 |
| `note` | `TEXT` | — | 메모 |
| `created_at` | `TEXT` | `NOT NULL` | 등록 시각 |
| `updated_at` | `TEXT` | `NOT NULL` | 수정 시각 |

---

### B. `backend/app/store.py` (2개 테이블)

#### 13) `jobs` — 비동기 렌더 작업 및 크레딧 차감/환불 원장
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `id` | `TEXT` | `PRIMARY KEY` | 작업 ID (`job_...`) |
| `campaign_id` | `TEXT` | `NOT NULL` | 캠페인/프로젝트 식별자 |
| `status` | `TEXT` | `NOT NULL` | `QUEUED`, `RUNNING`, `QC_READY`, `CANCELED`, `FAILED` |
| `stage` | `TEXT` | `NOT NULL` | 현재 파이프라인 단계 |
| `payload_json` | `TEXT` | `NOT NULL` | 요청 페이로드 JSON |
| `lint_json` | `TEXT` | — | 정적 규칙 검증 결과 |
| `generation_json` | `TEXT` | — | 생성 로그·스펙 JSON |
| `artifacts_json` | `TEXT` | — | 산출물 객체 키(`rendered[]`, `thumbnails[]`, `spec`, `srt` 등) |
| `error` | `TEXT` | — | 실패 사유 |
| `deducted_credits` | `INTEGER` | `NOT NULL DEFAULT 0` | (`ALTER TABLE` 추가) 사전 차감 크레딧 |
| `refunded_credits` | `INTEGER` | `NOT NULL DEFAULT 0` | (`ALTER TABLE` 추가) 실패/취소 환불 완료 크레딧 |
| `created_at` | `TEXT` | `NOT NULL` | 생성 시각 |
| `updated_at` | `TEXT` | `NOT NULL` | 수정 시각 |
- **인덱스**: `idx_jobs_created_at ON jobs(created_at DESC)`

#### 14) `past_campaigns` — Track A 캠페인 장르 이력 (교차 캠페인 중복 방지)
| 컬럼명 | 타입 | 제약/기본값 | 설명 |
| --- | --- | --- | --- |
| `campaign_id` | `TEXT` | `PRIMARY KEY` | 캠페인 ID |
| `a_genre_archetype` | `TEXT` | — | 사용된 A안 장르 아키타입 |
| `spec_path` | `TEXT` | `NOT NULL` | 스펙 경로 |
| `created_at` | `TEXT` | `NOT NULL` | 기록 시각 |

---

## 4. R2 영속화 아키텍처 (`backend/app/db_persistence.py`)

Cloud Run은 컨테이너 재시작 또는 스케일 인/아웃 시 로컬 파일시스템이 초기화되므로, 원격 스토리지(`STORAGE_BACKEND=r2` 또는 `s3`)가 활성화된 경우 SQLite DB와 내부 계정 목록을 Cloudflare R2에 자동 동기화합니다.

```text
[컨테이너 기동 (create_app)]
   │
   ├─▶ hydrate_sqlite_from_storage(cfg.db_path, storage)
   │      └─ R2 `_state/napda_jobs.db` 다운로드 → SQLite 매직바이트 & `PRAGMA quick_check == "ok"` 검증 후 원자적 교체
   ├─▶ hydrate_internal_accounts_from_storage()
   │      └─ R2 `_admin/internal_accounts.json` 복원
   └─▶ recover_orphaned_jobs() (lifespan startup)
          └─ 직전 비정상 종료로 남은 `QUEUED`/`RUNNING` 작업·훅을 `FAILED`로 정리
   
[런타임 쓰기 발생]
   ├─▶ ProjectStore / JobStore `_notify_write()` 또는 HTTP `POST|PUT|PATCH|DELETE` 미들웨어
   └─▶ SqliteStorageSyncer.schedule_sync() (2.0초 디바운스 타이머)
          └─ `sqlite3.Connection.backup()` 온라인 스냅샷 생성 → R2 `_state/napda_jobs.db` 업로드

[컨테이너 종료 (lifespan shutdown)]
   └─▶ db_syncer.flush() → 잔여 변경분 즉시 R2 플러시
```

---

## 5. 접근 제어 및 데이터 격리

| 경계 | 구현 메커니즘 | 검증 위치 |
| --- | --- | --- |
| **사용자 인증** | `POST /v1/auth/google`로 Google ID Token 검증 후 HMAC-SHA256 서명 토큰 발급(`HttpOnly` 쿠키 `napda_session` + `Bearer access_token`, 기본 TTL 7일) | `backend/app/auth.py` |
| **프로젝트 소유권 격리** | 모든 `/v1/projects/{project_id}/*` 및 `/v1/product-info` 요청은 `_get_owned_project()`에서 `WHERE id = ? AND user_id = ?`로 조회. 타인 소유 시 존재 여부 노출 없이 `404 PROJECT_NOT_FOUND` 반환 | `backend/app/projects_router.py` |
| **업로드 키 격리** | `POST /v1/uploads/presign`에서 `sanitize_object_key()`로 경로 탈출을 막고 `uploads/user-*` 경로의 `user_id` 불일치 시 `403 FORBIDDEN` 차단 | `backend/app/server.py` |
| **커뮤니티 공개 경계** | `is_public = 1`로 명시적 동의(`PATCH /v1/projects/{id}/publish`)된 프로젝트만 `GET /v1/community/videos`에 노출 (비공개 프로젝트 및 이메일 미노출) | `backend/app/projects_router.py` |
| **Admin 분리** | `/v1/admin/*` 및 `/v1/jobs*`는 `ADMIN_EMAILS` 허용 목록에 속한 Google 로그인 사용자 또는 `API_BEARER_TOKEN`(`hmac.compare_digest`)만 접근 허용 | `backend/app/admin_router.py`, `backend/app/server.py` |

---

## 6. 7일 보관 정책 & 자동 만료 정리 (`backend/app/retention.py`)

- **만료 기간**: 프로젝트 생성 시 `expires_at = created_at + RETENTION_TTL_DAYS` (기본 **7일**) 설정.
- **실시간 접근 차단**: `_get_owned_project()`가 `is_project_expired(proj)`를 확인해 만료된 프로젝트 접근 시 `410 GONE (PROJECT_EXPIRED)` 반환.
- **일괄 물리 삭제 (`prune_expired_data`)**:
  - `python -m app.cli prune-expired` (`backend/app/cli.py`) 또는 사용자 직접 삭제(`DELETE /v1/projects/{id}` → `purge_project_data`) 시 실행.
  - `_collect_project_object_keys()`가 업로드 클립, 콘티 이미지, 훅 파일, 본편 클립, 썸네일, 잡 아티팩트를 모두 수집해 **R2 스토리지 객체**, **로컬 `work_root`/`output_dir` 폴더**, **SQLite 관련 행(`delete_project_cascade`)** 및 만료된 `product_info_cache`를 일괄 삭제.
