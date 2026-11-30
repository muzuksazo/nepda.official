# Track A 훅 오케스트레이터 프롬프트 변천 (`v1 → v2 → v3`)

대상 구현:
- 오케스트레이터·프롬프트·`V_det` 수선기: [`backend/hookpipe/a_templates.py`](../backend/hookpipe/a_templates.py)
- `$0` R2 키프레임 콘티 추출기: [`backend/app/projects_router.py`](../backend/app/projects_router.py) (`_extract_track_a_storyboard`)
- 회귀·원시 연산자 테스트: [`tests/infrastructure/test_track_a_critic_orchestrator.py`](../tests/infrastructure/test_track_a_critic_orchestrator.py), [`tests/infrastructure/test_primitive_cost_operator.py`](../tests/infrastructure/test_primitive_cost_operator.py)

---

## 1. 버전별 핵심 문제와 변경 이유 (`WHY`)

### `v1`: 단일 샷 `PICK_SYSTEM` + AI 착지 클립 (`prj_90e36a42bd2a`)
- **구조**: `gemini-4-hydrogen`가 단일 프롬프트(`PICK_SYSTEM`, `PICK_SCHEMA`)로 템플릿 선택과 Beat 3 `landing`(3.0~7.0초 AI 영상 클립) 작성을 한 번에 처리하고, 콘티 단계에서 `gemini-nano-banana-2.1`로 3컷 이미지를 생성한 뒤, 영상 렌더 단계에서 `gemini-omni-flash-preview`로 착지 클립(7초)을 생성했습니다.
- **실측 실패 원인**:
  1. **고비용 AI 클립·콘티 낭비**: 미리 만든 3D 템플릿이 있는데도 Beat 3 착지 클립(7초 `$0.70`)과 콘티 3장(`$0.1008`)에 비용이 집중되어 1편 총 원가가 **`$0.862528`** (`11` calls, 누적 지연 `170,572ms`)까지 치솟았습니다.
  2. **금칙어 역설 (Taboo-Filter Paradox)**: 제품명 `"초강력 방수 테이프"`의 일반 명사 `"테이프"`를 `product_taboo_keywords`에 넣었더니, 댐 균열에 테이프를 붙이는 최적 템플릿 `a_dam_tape_3d`까지 스포일러 위반으로 회피하고 엉뚱한 도미노 템플릿(`a_domino_docu_3d`)을 선택하는 **교통경찰(Traffic-Cop) 드리프트 버그**가 발생했습니다.
  3. **문법 이탈**: Track A의 핵심인 `템플릿(8~10초) → 0.3초 정지 → 실제 제품 본편 직접 컷` 리듬 대신 AI 착지 클립이 중간에 끼어들며 실사 톤이 깨졌습니다.

### `v2`: Neon 기획 · 5축 Critic · 직접 컷 · `$0` R2 콘티 (`0ba597d`, `40810cf`)
- **변경 내용 (`WHY`)**:
  - **역할 분리 (`PLAN_SYSTEM` / `CRITIC_SYSTEM` / `REVISE_SYSTEM`)**: 기획과 5축 비평(`bridge_logic`, `tone_and_twist`, `double_zero_spoiler`, `visual_single_shot`, `fact_grounding`)을 `gemini-4-neon`에, 수정 실행을 `gemini-4-hydrogen`에 위임했습니다.
  - **금칙어 역설 해소 (`_split_taboo_keywords`)**: 브랜드명·복합 제품명은 `strict_spoilers`로 엄격 차단하되, 템플릿 고유 개념에 원래 들어있는 단일 일반 명사(`테이프` 등)는 `overlapping_words`로 분리해 템플릿을 버리지 않고 Beat 1 나레이션·자막에서만 `'접착띠'`/`'한 겹씩'`으로 치환하도록 설계했습니다.
  - **직접 컷 복원 (`hook_a_ai_landing=False`)**: Beat 3 AI 착지 클립을 제거하고 Beat 1(8~10초, 85~95% 밀착 나레이션 + `caption_cues` 2~3개) + Beat 2(`0.3s` 정지) → `twist_callback_line`으로 본편 첫 문장에 직결시켰습니다.
  - **`$0` R2 키프레임 콘티**: `_extract_track_a_storyboard`가 템플릿 MP4의 `12% / 38% / 66% / 90%` 지점에서 4장의 `540×675` PNG를 FFmpeg로 추출해 이미지 모델 과금을 `$0`으로 낮췄습니다.
- **중간 실측 (`prj_4e568b564102` → `prj_4e34d4ca9a56`)**:
  - `prj_4e568b564102`: `$0.162896` (`7` calls, `111,480ms`, `a_dam_tape_3d` 정확 매칭, `접착띠` 치환 성공).
  - `prj_4e34d4ca9a56` (`40810cf` 이후): `$0.119416` (`9` calls, `92,052ms`). 다만 자막 23자(22자 초과) 같은 단순 서식 위반에도 `critic_gate` → `execute_revise` → `critic_gate` LLM 왕복 2~3회가 추가 소비되는 병목이 남아 있었습니다.

### `v3`: `ThinkingLevel.LOW` + 정적 Prefix + `V_det` + 비평 Fast-Path (`7ade35a`, PR #32, PR #39)
- **변경 내용 (`WHY`)**:
  1. **Gemini 4 사고 설정 수정 (`7ade35a`, `build_gemini_thinking_config`)**: `40810cf`에서 `thinking_budget=1024`를 넣었다가 Gemini 4 모델에서 HTTP 400 오류가 발생함을 실서버에서 확인하고, `gemini-4` / `gemini-3` 계열은 `ThinkingConfig(thinking_level=ThinkingLevel.LOW)`로 분기하도록 즉시 수정했습니다.
  2. **결정론적 규칙 통과 시 비평 생략 (PR #32 `52dbf82`)**: `_violations()`와 겹침 검사를 통과한 기획은 `critic_gate` LLM 호출 없이 `critic_verdict.skipped = True`로 즉시 통과시켜 직렬 지연을 제거했습니다.
  3. **정적 카탈로그 Prefix + `V_det` 0원 대수 수선기 (PR #39 `7cad7aa`)**:
     - `_build_static_catalog_system()`으로 정렬된 템플릿 카탈로그·출력 모드·규칙을 `system_instruction`에 고정하고, `_plan_user_prompt()`에는 제품별 동적 정보만 남겼습니다.
     - `repair_plan_deterministically()`(`V_det`)가 이모지 제거, `OVERLAP_PARAPHRASE_MAP` 치환(`테이프→접착띠`, `우산→천막`, `스펀지→폼 블록` 등), `_wrap_caption_to_budget()` 2줄/22자 멱등 줄바꿈, `front_caption_cues` 2~3개 패딩을 LLM 호출 0회(`$0`)로 선교정합니다. 단, `strict_spoilers`는 절대 마스킹하지 않아 스포일러 감사를 유지합니다.

---

## 2. 실제 프롬프트 발췌 (`backend/hookpipe/a_templates.py`)

### `v1` 레거시 단일 샷 (`PICK_SYSTEM`, 라인 269–280)
```text
당신은 숏폼 광고 Track A(무맥락 반전) 작가입니다.
앞부분은 제품과 무관한 장면(이미 만들어 둔 템플릿)이고, 당신은 1) 제품에 맞는 템플릿을 고르고 2) 마지막 '실물 착지' 장면 하나를 씁니다.
규칙:
- abstract_law: 제품·카테고리·사용 공간 단어가 0% 인 순수 물리·심리 법칙 한 줄을 먼저 뽑습니다.
- template_id: 그 법칙과 가장 잘 이어지는 템플릿을 목록에서 정확히 하나 고릅니다 (목록의 id 그대로).
- landing: 앞부분의 법칙을 받아 실제 제품으로 담백하게 착지하는 장면 하나. 검증된 사실에 있는 내용만 말합니다.
```

### `v3` 기획 프롬프트 (`PLAN_SYSTEM` 핵심부, 라인 208–231)
```text
당신은 바이럴 숏폼 광고 Track A(무맥락 다큐/밈 반전) 수석 기획자입니다.
앞부분은 제품과 무관한 3D 물리 실험/밈 템플릿(8~10초) + 0.3초 정지 인터럽트이고,
그 직후 실제 업로드 촬영본(본편)으로 컷하면서 재치 있는 반전 콜백 한 줄로 제품 실물을 공개합니다.

규칙:
1. abstract_law: 제품·브랜드·카테고리 단어가 0%인 순수 물리/심리 법칙 한 줄.
2. template_id: 목록 중 제품 핵심 기능과 시각적·물리적 연결이 가장 찰떡인 템플릿 ID를 정확히 하나 고릅니다.
   - 중요(금칙어 역설 금지): 제품명 속 일반 명사(예: '테이프', '우산', '컵')가 템플릿 고유 소재와 겹치더라도
     가장 잘 맞는 템플릿을 절대 포기하지 마세요! 대신 Beat 1 나레이션·자막에서만 그 겹치는 단어를
     자연스럽게 바꿔 쓰세요 (예: '테이프' → '접착띠' 또는 '한 겹씩', '우산' → '천막').
...
4. front_narration: Beat 1 템플릿 영상 전체(85~95% 길이)를 꽉 채워 읽는 생생한 한국어 다큐/밈 나레이션.
   - 10초 클립 기준 48~62음절(초당 4.5~6.2음절, 최대 6.5음절/초)로 2~3초 공백(dead air)이 생기지 않게 씁니다.
...
6. twist_callback_line: 0.3초 정지 직후 실제 제품 본편 첫 장면에 떨어지는 재치 있고 능청스러운 한국어 한 문장 반전 콜백.
```

### `v3` 5축 비평가 (`CRITIC_SYSTEM` 핵심부, 라인 233–254)
```text
5대 평가 축:
1. bridge_logic (템플릿-제품 브리지 논리):
   - 억지 연결이거나 더 잘 맞는 템플릿을 놓쳤으면 감점/불합격.
   - 예: 방수 테이프인데 댐 균열 템플릿(a_dam_tape_3d)을 놔두고 엉뚱한 도미노를 골랐다면 FAIL.
2. tone_and_twist (Track A 톤 & 반전 펀치)
3. double_zero_spoiler (반전 전 Double-Zero 스포일러 검사)
4. visual_single_shot (시각 단일 컷 청결도)
5. fact_grounding (검증 사실 근거)
```

---

## 3. 개선 전후 정량 비교 (스테이징 실측, 동일 제품 `"초강력 방수 테이프"`)

| 지표 | `v1` (`prj_90e36a42bd2a`) | `v2` (`prj_4e568b564102`) | `v2.5` (`prj_4e34d4ca9a56`) | `v3` (`prj_2993ce7f25de`, PR #39) | 개선 폭 (`v1 → v3` / `v2.5 → v3`) |
|---|---:|---:|---:|---:|---|
| 선택 템플릿 | `a_domino_docu_3d` (미스매치) | `a_dam_tape_3d` (적중) | `a_dam_tape_3d` (적중) | `a_dam_tape_3d` (적중) | 금칙어 역설 0건 |
| 총 원가 (USD) | `$0.862528` | `$0.162896` | `$0.119416` | **`$0.059401`** | **`-93.1%`** (`v2.5` 대비 `-50.3%`) |
| 총 API 호출 수 | 11 calls | 7 calls | 9 calls | **6 calls** | `a_template` 1회 통과 (`Critic 0회`) |
| 누적 API 지연 | `170,572ms` (`170.6s`) | `111,480ms` (`111.5s`) | `92,052ms` (`92.1s`) | **`48,639ms` (`48.6s`)** | `v2.5` 대비 **`-47.2%`** (`v1` 대비 `-71.5%`) |
| `a_template` 호출/비용 | 1회 / `$0.021339` | 2회 / `$0.097872` | 4회 / `$0.091043` | 1회 / `$0.035481` | `V_det`로 재호출 제거 |
| 총 Thinking 토큰 | 5,542 | 13,664 | 4,308 | **2,698** | `v2.5` 대비 **`-37.4%`** |
| 콘티 + AI 클립 비용 | `$0.1008` + `$0.7000` | `$0` + `$0` | `$0` + `$0` | **`$0` + `$0`** | 직접 컷 + R2 키프레임 대체 |
| 최종 영상 스펙 | 27.0s (엔드카드 없음) | 20.3s | 22.7s (엔드카드 자막 침범) | **23.47s (`-14.20 LUFS`, 자막 침범 0)** | 오디오·팩샷 엔드카드 완성 |

> **투명한 실측 메모 (`cached_tokens`)**: `prj_2993ce7f25de` (Cold Run 1) 및 직후 실행한 `prj_ccb8e3e8da60` (Warm Run 2, `input_tokens = 2,844`, `$0.040197`, `46,102ms`) 모두에서 `cached_tokens = 0`이 기록되었습니다. `_build_static_catalog_system()`으로 정적 Prefix 분리는 완료되었으나, `~2.85k` 입력 토큰이 Vertex AI Implicit Prompt Caching의 최소 임계 토큰 수에 미달하거나 서버리스 리플리카 분산 라우팅으로 인해 자동 캐시 적중이 발생하지 않은 것으로 확인됩니다. 그럼에도 `V_det` + `ThinkingLevel.LOW` + 규칙 통과 Fast-Path만으로 `-50.3%` 추가 원가 절감과 `-47.2%` 지연 단축을 달성했습니다.
