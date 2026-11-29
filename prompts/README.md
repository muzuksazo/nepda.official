# 프롬프트 설계 · 변천 아카이브 (`prompts/`)

냅다(NAPDA)의 AI 파이프라인은 **초기 원시 프롬프트(`v1`) → 구조화·비평 게이트(`v2`) → 결정론적 수선기·Prefix 캐싱·최소 사고 토큰 최적화(`v3`)** 로 진화했습니다.  
이 디렉터리는 각 프롬프트가 **왜 바뀌었는지**와 **개선 전후 실측 지표**를 소스 코드와 실제 스테이징/프로덕션 텔레메트리(`api_usage_events`)를 근거로 기록합니다.

> **보안 원칙**: 모든 문서·예시에는 실제 API 키, Bearer 토큰, JWT, R2 서명 쿼리 문자열(`?X-Amz-...`)을 포함하지 않습니다.

---

## 프롬프트 인벤토리

| 파일 | 대상 단계 | 모델 | 버전 변천 | 핵심 성과 |
|---|---|---|---|---|
| [track-a-hook-orchestrator.md](./track-a-hook-orchestrator.md) | Track A 템플릿 기획 · 5축 비평 · 결정론적 수선 (`backend/hookpipe/a_templates.py`, `backend/app/projects_router.py`) | Planner/Critic: `gemini-4-neon`<br>Executor: `gemini-4-hydrogen` | `v1` 단일 샷 + AI 착지 클립 → `v2` Neon 기획·5축 비평·직접 컷·`$0` R2 콘티 (`0ba597d`) → `v3` `ThinkingLevel.LOW` (`7ade35a`) + `system_instruction` 정적 카탈로그 + `V_det` + 규칙 통과 시 비평 생략 (PR #32, PR #39) | Track A 1편 완주 원가 **`$0.8625` → `$0.1629` → `$0.1194` → `$0.059401` (-93.1%)**, 총 API 지연 **`92.1s → 48.6s` (-47.2%)**, 스포일러 0% & `$0` R2 콘티 |
| [body-commercial-arc.md](./body-commercial-arc.md) | 본편 대본·컷 기획 + `$0` 팩샷 엔드카드 (`backend/hookpipe/body_edit.py`, `backend/hookpipe/endcard.py`) | `gemini-4-hydrogen` (설정 시 `claude-opus-5-5` 전환 가능) | `v1` 훅 무관·CTA 금지 10초 설명 → `v2` 3단 커머셜 아크 + `price_or_offer` + `cta_badge` + `$0` 2.0초 팩샷 엔드카드 (`40810cf`) → `v3` `hook_lines` 이어받기(10~15초, PR #30) + `BODY_SYSTEM_STATIC` + 3프레임(`20%/50%/80%`, `scale=240:-2`) + 엔드카드 하단 자막 크롭 제거 (PR #39) | `body_script` 입력 토큰 **`6,629 → 4,770` (-28.0%)**, 단가 `$0.0235 → $0.0195`, 엔드카드 인셋 자막 유입 **0건**, 중점(`·`) 고아 줄바꿈 제거 |
| [track-b-c-and-thumbnail.md](./track-b-c-and-thumbnail.md) | Track B 지식 이야기(`bridge-dev/b`), Track C 실물 증명·블록아웃(`bridge-dev/c`), 영상 프롬프트(`hookpipe/prompts.py`), 썸네일(`thumbnail_service.py`) | B: `claude-opus-5-5` / `claude-sonnet-5-5`<br>C: `claude-opus-5-5` / `gemini-4-hydrogen`<br>영상/이미지: `gemini-omni-*`, `gemini-nano-banana-2.1` | B: 6대 렌즈 씨앗 채점 + 이어받기/닮은 절 (`ideate.ts`, `prompt.ts`)<br>C: POV 문제-증명 + Blender 블록아웃 첫 프레임 (PR #20)<br>썸네일: 제품명 기본값 → 훅 첫 문구 추출 (PR #34) + `serif-outline` 안전영역 오판정 수정 (`14fcbeb`) | B 완료 3건 평균 `$2.23`, C 완료 1건 `$3.07`; 블록아웃 기반 9:16 구도 고정; 썸네일 4종 Figma SSOT 1:1 안전영역(`y=420..1500`) 준수 |

---

## 공통 설계 원칙

1. **사실 기반(`verified_facts`) 엄수**: 모든 트랙과 본편 프롬프트는 사용자가 입력하거나 출처 검증을 거친 `verified_facts` 및 `price_or_offer` 외의 수치·효과·할인·최상급 표현을 생성하지 않도록 스키마와 린트 규칙으로 잠급니다.
2. **LLM 대신 결정론적 연산자 우선**:
   - 이모지 제거, 자막 2줄·22자 줄바꿈, 템플릿 고유 어휘 치환(`테이프 → 접착띠`) 등 대수적으로 교정 가능한 결함은 LLM 재호출 없이 0원 수선기(`V_det`)가 즉시 교정합니다.
   - Track A 콘티 4컷(`_extract_track_a_storyboard`)과 2.0초 팩샷 엔드카드(`endcard.py`), 9:16 커버 썸네일(`ad_thumbnail_builder.py`)은 이미지 생성 모델 대신 FFmpeg·Pillow로 결정론적으로 합성해 원가를 `$0`으로 유지합니다.
3. **정적 Prefix 분리 (`system_instruction`)**: 반복되는 카탈로그·불변 규칙은 `system_instruction`에 정렬 고정하고, 제품별 동적 데이터만 사용자 프롬프트에 배치해 Vertex AI Implicit Prompt Caching 친화적 구조를 유지합니다.
4. **지연·실패 비용 방어**: Gemini 3/4 계열의 `ThinkingLevel.LOW` 적용(`7ade35a`)과 결정론적 규칙 통과 시 비평 생략(`PR #32`)으로 불필요한 사고 토큰과 직렬 대기 시간을 제거했습니다.
