"""Adversarial & invariant proofs for the Track A cost/cache operators (Prefix Cache + V_det + Body 3-frame + 90% cache billing)."""

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Tuple
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402
from app.usage_telemetry import estimate_cost_usd  # noqa: E402
from hookpipe.a_templates import (  # noqa: E402
    CAPTION_MAX_CHARS,
    EMOJI_RE,
    OVERLAP_PARAPHRASE_MAP,
    PLAN_SYSTEM,
    REVISE_SYSTEM,
    _assemble,
    _build_static_catalog_system,
    _overlapping_leaks_in_front,
    _split_taboo_keywords,
    _violations,
    _wrap_caption_to_budget,
    make_template_scenario,
    repair_plan_deterministically,
)
from hookpipe.body_edit import (  # noqa: E402
    BODY_SYSTEM_STATIC,
    FRAME_SPOTS,
    FRAME_SPOTS_3,
    _frame_spots_for_settings,
    body_cache_key,
    gemini_script_writer,
)
from tests.support.tempdirs import temporary_directory  # noqa: E402


TAPE_PRODUCT: Dict[str, Any] = {
    "name": "초강력 방수 테이프",
    "brand": "닥터픽스",
    "category": "생활용품",
    "verified_facts": [
        "물 새는 파이프에 감아 즉시 밀봉할 수 있다",
        "실내외 배관과 호스 보수에 사용할 수 있다",
    ],
}

TUMBLER_PRODUCT: Dict[str, Any] = {
    "name": "무소음 진공 텀블러",
    "brand": "보온랩",
    "category": "주방용품",
    "verified_facts": [
        "12시간 동안 얼음이 녹지 않는 이중 진공 구조다",
        "바닥 실리콘 패드로 책상에 내려놓아도 소리가 나지 않는다",
    ],
}


def _make_catalog_dir(root: Path) -> Path:
    lib = root / "track_a_cat"
    templates = [
        {
            "template_id": "a_domino_docu_3d",
            "abstract_law": "작은 힘이 연쇄 증폭되면 거대한 충격을 만든다",
            "genre": "mock_documentary",
            "hook_title": "50층 거대 도미노 물리 실험",
            "tags": ["도미노", "연쇄", "증폭"],
            "beats": [
                {
                    "order": 1,
                    "role": "어긋난 시작",
                    "duration_sec": 9.88,
                    "visual": "Sunlit desert 3D domino chain crashing",
                    "narration": "일 센티미터 도미노를 두 배씩 키워 스무 개만 세우면, 마지막 조각은 아파트 오십 층 높이가 됩니다. 지면에 닿는 순간 지반이 흔들립니다.",
                    "caption": "1cm 도미노를 2배씩\n스무 개만 세우면,",
                    "caption_cues": [
                        "1cm 도미노를 2배씩\n스무 개만 세우면,",
                        "마지막 조각은 아파트 50층\n높이가 됩니다",
                        "지면에 닿는 순간, 반경 1km\n지반이 흔들립니다",
                    ],
                    "shows_product": False,
                    "clip": "a_domino_docu_3d/beat_01.mp4",
                },
                {
                    "order": 2,
                    "role": "패턴 인터럽트",
                    "duration_sec": 0.3,
                    "hold": True,
                    "visual": "정지",
                    "narration": "",
                    "caption": "",
                    "shows_product": False,
                    "clip": None,
                },
            ],
        },
        {
            "template_id": "a_dam_tape_3d",
            "abstract_law": "버티지 못하는 임시방편은 압력이 차오르는 순간 통째로 터진다",
            "genre": "mock_documentary",
            "hook_title": "100톤 수압 댐 균열 테이프 100겹 실험 (3D)",
            "tags": ["누수", "방수", "테이프", "밀봉", "수압"],
            "beats": [
                {
                    "order": 1,
                    "role": "어긋난 시작",
                    "duration_sec": 10.0,
                    "visual": "3D physics experiment inside a towering concrete dam wall with grey strips over a crack",
                    "narration": "댐 균열을 테이프 백 겹으로 막아두면 어떻게 될까요? 수압이 차오르는 순간 딱 삼 초 만에 통째로 터집니다. 임시방편으로 덮기만 하면 결국 더 크게 터집니다.",
                    "caption": "댐 균열을 테이프 100겹으로\n막아두면 어떻게 될까요?",
                    "caption_cues": [
                        "댐 균열을 테이프 100겹으로\n막아두면 어떻게 될까요?",
                        "수압이 차오르는 순간,\n딱 3초 만에 통째로 터집니다",
                        "임시방편으로 덮기만 하면\n결국 더 크게 터집니다",
                    ],
                    "shows_product": False,
                    "clip": "a_dam_tape_3d/beat_01.mp4",
                },
                {
                    "order": 2,
                    "role": "패턴 인터럽트",
                    "duration_sec": 0.3,
                    "hold": True,
                    "visual": "정지",
                    "narration": "",
                    "caption": "",
                    "shows_product": False,
                    "clip": None,
                },
            ],
        },
    ]
    for tpl in templates:
        for b in tpl["beats"]:
            if b.get("clip"):
                p = lib / b["clip"]
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"mp4")
    (lib / "catalog.json").write_text(
        json.dumps({"version": 1, "templates": templates}, ensure_ascii=False),
        encoding="utf-8",
    )
    return lib


def _dam_template(lib: Path) -> Dict[str, Any]:
    catalog = json.loads((lib / "catalog.json").read_text(encoding="utf-8"))
    return next(t for t in catalog["templates"] if t["template_id"] == "a_dam_tape_3d")


def _clean_plan(**overrides: Any) -> Dict[str, Any]:
    base: Dict[str, Any] = {
        "abstract_law": "버티지 못하는 임시방편은 압력이 차오르는 순간 한꺼번에 터진다",
        "template_id": "a_dam_tape_3d",
        "bridge_reason": "수압이 몰리는 댐 균열 실험이 배관 누수 밀봉 실물과 바로 이어진다",
        "hook_title": "100톤 수압 댐 균열 100겹 실험",
        "replacement_test_note": "압력 누수 법칙이라 다른 밀폐·보수 제품에도 그대로 적용된다",
        "product_taboo_keywords": ["초강력 방수 테이프", "방수", "테이프", "파이프", "닥터픽스"],
        "front_narration": "거대한 댐 균열을 접착띠 백 겹으로 덧대 두면 버틸 수 있을까요? 수압이 차오르는 순간 딱 삼 초 만에 통째로 터져 버립니다. 임시방편은 결국 더 크게 무너집니다.",
        "front_caption_cues": [
            "댐 균열을 접착띠 100겹으로\n막아두면 어떻게 될까요?",
            "수압이 차오르는 순간,\n딱 3초 만에 통째로 터집니다",
            "임시방편으로 덮기만 하면\n결국 더 크게 무너집니다",
        ],
        "twist_callback_line": "죄송해요, 물 새는 파이프 한 번에 감는 거 보여주려고 댐에 백 겹이나 붙였습니다.",
    }
    base.update(overrides)
    return base


def _fail_verdict(defect: str, fix: str) -> Dict[str, Any]:
    return {
        "passed": False,
        "scores": {
            "bridge_logic": 4,
            "tone_and_twist": 2,
            "double_zero_spoiler": 3,
            "visual_single_shot": 5,
            "fact_grounding": 4,
        },
        "defects": [defect],
        "fix_instructions": fix,
    }


class TestPrimitiveCostOperator(unittest.TestCase):
    def test_settings_body_frames_cache_key_and_cached_token_billing(self) -> None:
        settings = Settings(_env_file=None, gemini_api_key="test")
        self.assertEqual(settings.body_frame_count, 3)
        self.assertAlmostEqual(settings.body_max_target_sec, 15.0)
        self.assertEqual(OVERLAP_PARAPHRASE_MAP["테이프"], "접착띠")

        self.assertEqual(_frame_spots_for_settings(settings), FRAME_SPOTS_3)
        self.assertEqual(_frame_spots_for_settings(SimpleNamespace()), FRAME_SPOTS)

        with temporary_directory() as td:
            clip = Path(td) / "clip.mp4"
            clip.write_bytes(b"mp4")
            k3 = body_cache_key([clip], TAPE_PRODUCT, settings, "Kore")
            k5 = body_cache_key([clip], TAPE_PRODUCT, Settings(_env_file=None, body_frame_count=5), "Kore")
            self.assertNotEqual(k3, k5)

            frame_path = Path(td) / "f.jpg"
            frame_path.write_bytes(b"jpg")
            captured_cfg: List[Any] = []

            class FakeModels:
                def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
                    captured_cfg.append(config)
                    return SimpleNamespace(text='{"lines": []}', usage_metadata=None)

            with patch("app.genai_provider.build_genai_client", return_value=SimpleNamespace(models=FakeModels())):
                gemini_script_writer(settings)("prompt", [{"clip": 1, "t": 0.5, "path": str(frame_path)}])
            self.assertEqual(captured_cfg[0].system_instruction, BODY_SYSTEM_STATIC)

        # Cached input 90% discount (0.10x) vs uncached list price
        usd_uncached, lbl_uncached = estimate_cost_usd(
            "gemini-4-neon", input_tokens=1_000_000, output_tokens=100_000, cached_tokens=0
        )
        self.assertAlmostEqual(usd_uncached or 0.0, 4.5, places=6)
        self.assertEqual(lbl_uncached, "$3/$15 / 1M tok")

        usd_cached, lbl_cached = estimate_cost_usd(
            "gemini-4-neon", input_tokens=1_000_000, output_tokens=100_000, cached_tokens=800_000
        )
        # 200k * $3/1M ($0.6) + 800k * $0.3/1M ($0.24) + 100k * $15/1M ($1.5) = $2.34
        self.assertAlmostEqual(usd_cached or 0.0, 2.34, places=6)
        self.assertEqual(lbl_cached, "$3/$15 / 1M tok (cache 90% off)")

    def test_v_det_adversarial_counterexample_fuzzer_idempotence_and_monotonicity(self) -> None:
        with temporary_directory() as td:
            lib = _make_catalog_dir(Path(td))
            dam_tpl = _dam_template(lib)
            worker_input = {"project_id": "prj_fuzz01", "round": 1, "product_info": TAPE_PRODUCT}

            # 1) Direct caption wrapper boundary tests
            adversarial_captions = [
                "100톤 수압 댐 틈새에 접착띠 100겹?",  # 23 chars (just 1 char over 22)
                "수압이 차오르는 순간 딱 삼 초 만에 거대한 콘크리트 댐 전체가 무너져 버립니다",  # 43+ single-line
                "매우 긴 한 줄 자막 테스트 문장입니다 여기까지 마흔여섯 글자가 넘는지 확인해요!!",  # 46-char single-line
                "첫째 줄 짧은 자막\n둘째 줄 짧은 자막\n셋째 줄 짧은 자막",  # 3-line caption
                "가" * 28,  # 28-char spaceless token
                "🔥댐 균열에 테이프 100겹😱\n지금 바로 확인해 보세요💧",  # emojis + >22
            ]
            for raw_cap in adversarial_captions:
                wrapped = _wrap_caption_to_budget(raw_cap)
                self.assertFalse(EMOJI_RE.search(wrapped), f"Emoji leaked in {wrapped!r}")
                lines = wrapped.split("\n")
                self.assertLessEqual(len(lines), 2, f"Too many lines: {wrapped!r}")
                for ln in lines:
                    self.assertLessEqual(len(ln), CAPTION_MAX_CHARS, f"Line >22 chars: {ln!r}")
                self.assertEqual(_wrap_caption_to_budget(wrapped), wrapped)

            # 2) Full plan adversarial repair: 23-char + 46-char + 3-line + 28-char spaceless + emojis + '테이프' overlap + >3 cues
            adversarial_plan = _clean_plan(
                front_narration="🔥거대한 댐 균열을 테이프 백 겹으로 덧대 두면 버틸 수 있을까요? 수압이 차오르는 순간 딱 삼 초 만에 통째로 터져 버립니다. 임시방편은 결국 더 크게 무너집니다.💧",
                front_caption_cues=[
                    "🔥100톤 수압 댐 틈새에 테이프 100겹?",  # 23 chars + emoji + overlap
                    "매우 긴 한 줄 자막 테스트 문장입니다 여기까지 마흔여섯 글자가 넘는지 확인해요!!",  # 46-char
                    "첫째 줄 짧은 자막\n둘째 줄 짧은 자막\n셋째 줄 짧은 자막",  # 3-line
                    "가" * 28,  # 28-char spaceless (> 3 cues)
                ],
                twist_callback_line="😱죄송해요, 물 새는 파이프 한 번에 감는 거 보여주려고 댐에 백 겹이나 붙였습니다.",
            )
            snapshot = copy.deepcopy(adversarial_plan)

            sc_before = _assemble(worker_input, str(lib), dam_tpl, adversarial_plan, ai_landing=False)
            taboo = [str(w) for w in adversarial_plan["product_taboo_keywords"]] + [TAPE_PRODUCT["name"]]
            v_before = _violations(sc_before, taboo, ai_landing=False, template=dam_tpl, product=TAPE_PRODUCT)
            _, overlapping_words = _split_taboo_keywords(TAPE_PRODUCT, taboo, dam_tpl)
            leaks_before = _overlapping_leaks_in_front(sc_before, overlapping_words)
            self.assertGreater(len(v_before), 0)
            self.assertIn("테이프", leaks_before)

            repaired, repair_log = repair_plan_deterministically(adversarial_plan, dam_tpl, TAPE_PRODUCT)
            self.assertEqual(adversarial_plan, snapshot)
            self.assertTrue(repair_log)

            sc_after = _assemble(worker_input, str(lib), dam_tpl, repaired, ai_landing=False)
            v_after = _violations(sc_after, taboo, ai_landing=False, template=dam_tpl, product=TAPE_PRODUCT)
            leaks_after = _overlapping_leaks_in_front(sc_after, overlapping_words)
            self.assertEqual(v_after, [], f"Unexpected remaining violations: {v_after}")
            self.assertEqual(leaks_after, [], f"Unexpected remaining overlap leaks: {leaks_after}")
            self.assertLessEqual(len(v_after), len(v_before))
            self.assertNotIn("테이프", sc_after["beats"][0]["narration"])
            self.assertIn("접착띠", sc_after["beats"][0]["narration"])

            # Idempotence: V_det(V_det(x)) == V_det(x)
            repaired_twice, second_log = repair_plan_deterministically(repaired, dam_tpl, TAPE_PRODUCT)
            self.assertEqual(repaired_twice, repaired)
            self.assertEqual(second_log, [])

            # 3) Pad < 2 cues from template defaults (and paraphrase '테이프' -> '접착띠')
            one_cue_plan = _clean_plan(front_caption_cues=["수압이 차오르면 통째로 터집니다"])
            padded_plan, pad_log = repair_plan_deterministically(one_cue_plan, dam_tpl, TAPE_PRODUCT)
            self.assertIn("pad_cues:template_default", pad_log)
            self.assertEqual(len(padded_plan["front_caption_cues"]), 2)
            self.assertNotIn("테이프", " ".join(padded_plan["front_caption_cues"]))
            self.assertEqual(repair_plan_deterministically(padded_plan, dam_tpl, TAPE_PRODUCT)[0], padded_plan)

    def test_strict_spoiler_is_never_masked_by_v_det_and_escalates(self) -> None:
        with temporary_directory() as td:
            lib = _make_catalog_dir(Path(td))
            dam_tpl = _dam_template(lib)
            settings = Settings(_env_file=None, hook_a_templates=str(lib))

            for spoiler in ("닥터픽스", "방수"):
                leaked_plan = _clean_plan(
                    front_narration=f"거대한 댐 균열을 {spoiler} 테이프 백 겹으로 덧대 두면 버틸 수 있을까요? 수압이 차오르는 순간 딱 삼 초 만에 통째로 터져 버립니다. 임시방편은 결국 더 크게 무너집니다.",
                )
                repaired, _ = repair_plan_deterministically(leaked_plan, dam_tpl, TAPE_PRODUCT)
                # Strict spoiler MUST NOT be removed/masked by V_det
                self.assertIn(spoiler, repaired["front_narration"])
                # While overlapping generic noun '테이프' IS paraphrased
                self.assertNotIn("테이프", repaired["front_narration"])

                calls: List[str] = []

                def fake_plan(_sys: str, _prompt: str, p: Dict[str, Any] = leaked_plan) -> Dict[str, Any]:
                    calls.append("plan")
                    return p

                def fake_critic(_sys: str, prompt: str) -> Dict[str, Any]:
                    calls.append("critic")
                    self.assertIn("스포일러", prompt)
                    return _fail_verdict("스포일러 누출", "스포일러를 제거하세요.")

                def fake_exec(_sys: str, user_prompt: str) -> Dict[str, Any]:
                    calls.append("exec")
                    self.assertIn("스포일러", user_prompt)
                    return _clean_plan()

                out = make_template_scenario(
                    {"project_id": "prj_spoiler", "round": 1, "product_info": TAPE_PRODUCT, "previous_scenarios": []},
                    settings,
                    None,
                    Path(td) / f"work_{spoiler}",
                    planner=fake_plan,
                    critic=fake_critic,
                    executor=fake_exec,
                )
                self.assertEqual(calls, ["plan", "critic", "exec"])
                self.assertEqual(out["scenarios"][0]["ad_spec"]["critic_verdict"]["revisions"], 1)

    def test_prefix_cache_byte_identical_system_instruction_across_products_and_rounds(self) -> None:
        with temporary_directory() as td:
            lib = _make_catalog_dir(Path(td))
            settings = Settings(_env_file=None, hook_a_templates=str(lib))
            captured: List[Tuple[str, str]] = []

            def fake_plan(system_instruction: str, user_prompt: str) -> Dict[str, Any]:
                captured.append((system_instruction, user_prompt))
                if "이미 사용한 템플릿 제외: a_dam_tape_3d" in user_prompt:
                    return _clean_plan(
                        template_id="a_domino_docu_3d",
                        front_narration="일 센티미터 조각을 두 배씩 키워 스무 개만 세우면 마지막 조각은 아파트 오십 층 높이가 됩니다. 지면에 닿는 순간 지반이 흔들립니다.",
                        front_caption_cues=[
                            "1cm 블록을 2배씩\n스무 개만 세우면,",
                            "마지막 조각은 아파트 50층\n높이가 됩니다",
                        ],
                        product_taboo_keywords=["무소음 진공 텀블러", "텀블러", "보온랩"],
                    )
                return _clean_plan()

            # Product 1, Round 1
            make_template_scenario(
                {"project_id": "prj_p1", "round": 1, "product_info": TAPE_PRODUCT, "previous_scenarios": []},
                settings,
                None,
                Path(td) / "w1",
                planner=fake_plan,
                executor=lambda _s, _p: (_ for _ in ()).throw(AssertionError("should not revise")),
            )
            # Product 2, Round 1
            make_template_scenario(
                {"project_id": "prj_p2", "round": 1, "product_info": TUMBLER_PRODUCT, "previous_scenarios": []},
                settings,
                None,
                Path(td) / "w2",
                planner=fake_plan,
                executor=lambda _s, _p: (_ for _ in ()).throw(AssertionError("should not revise")),
            )
            # Product 2, Round 2 (one template used)
            make_template_scenario(
                {
                    "project_id": "prj_p2",
                    "round": 2,
                    "product_info": TUMBLER_PRODUCT,
                    "previous_scenarios": [{"type": "A", "ad_spec": {"template_id": "a_dam_tape_3d"}}],
                },
                settings,
                None,
                Path(td) / "w3",
                planner=fake_plan,
                executor=lambda _s, _p: (_ for _ in ()).throw(AssertionError("should not revise")),
            )
            # Product 2, Round 3 (all templates exhausted -> excluded_template_ids=() so never asks to exclude all)
            make_template_scenario(
                {
                    "project_id": "prj_p2",
                    "round": 3,
                    "product_info": TUMBLER_PRODUCT,
                    "previous_scenarios": [
                        {"type": "A", "ad_spec": {"template_id": "a_dam_tape_3d"}},
                        {"type": "A", "ad_spec": {"template_id": "a_domino_docu_3d"}},
                    ],
                },
                settings,
                None,
                Path(td) / "w4",
                planner=fake_plan,
                executor=lambda _s, _p: (_ for _ in ()).throw(AssertionError("should not revise")),
            )

            self.assertEqual(len(captured), 4)
            sys_1, user_1 = captured[0]
            sys_2, user_2 = captured[1]
            sys_3, user_3 = captured[2]
            sys_4, user_4 = captured[3]

            # Exact byte-identical system_instruction across products and rounds
            self.assertEqual(sys_1, sys_2)
            self.assertEqual(sys_2, sys_3)
            self.assertEqual(sys_3, sys_4)
            self.assertIn("a_dam_tape_3d", sys_1)
            self.assertIn("a_domino_docu_3d", sys_1)
            self.assertNotIn("초강력 방수 테이프", sys_1)
            self.assertNotIn("무소음 진공 텀블러", sys_1)

            # Dynamic user prompts carry per-product facts and excluded templates only when non-exhaustive
            self.assertIn("초강력 방수 테이프", user_1)
            self.assertIn("무소음 진공 텀블러", user_2)
            self.assertNotIn("이미 사용한 템플릿 제외", user_2)
            self.assertIn("이미 사용한 템플릿 제외: a_dam_tape_3d", user_3)
            self.assertNotIn("이미 사용한 템플릿 제외", user_4)

            # Reversed catalog input order produces byte-identical static system_instruction for both PLAN & REVISE
            catalog = json.loads((lib / "catalog.json").read_text(encoding="utf-8"))
            reversed_tpls = list(reversed(catalog["templates"]))
            self.assertEqual(
                _build_static_catalog_system(PLAN_SYSTEM, catalog["templates"], ai_landing=False),
                _build_static_catalog_system(PLAN_SYSTEM, reversed_tpls, ai_landing=False),
            )
            self.assertEqual(
                _build_static_catalog_system(REVISE_SYSTEM, catalog["templates"], ai_landing=False),
                _build_static_catalog_system(REVISE_SYSTEM, reversed_tpls, ai_landing=False),
            )

    def test_one_pass_call_count_dominance_and_critic_revise_escalation(self) -> None:
        with temporary_directory() as td:
            lib = _make_catalog_dir(Path(td))
            settings = Settings(_env_file=None, hook_a_templates=str(lib))
            inp = {"project_id": "prj_dom", "round": 1, "product_info": TAPE_PRODUCT, "previous_scenarios": []}

            # Case A: Clean plan -> exact 1 LLM call (plan=1, critic=0, exec=0) with skipped=True
            counts_a = {"plan": 0, "critic": 0, "exec": 0}
            out_a = make_template_scenario(
                inp,
                settings,
                None,
                Path(td) / "wa",
                planner=lambda _s, _p: (counts_a.__setitem__("plan", counts_a["plan"] + 1) or _clean_plan()),
                critic=lambda _s, _p: (counts_a.__setitem__("critic", counts_a["critic"] + 1) or {}),
                executor=lambda _s, _p: (counts_a.__setitem__("exec", counts_a["exec"] + 1) or _clean_plan()),
            )
            self.assertEqual(counts_a, {"plan": 1, "critic": 0, "exec": 0})
            verdict_a = out_a["scenarios"][0]["ad_spec"]["critic_verdict"]
            self.assertTrue(verdict_a["passed"])
            self.assertTrue(verdict_a["skipped"])
            self.assertEqual(verdict_a["revisions"], 0)
            self.assertNotIn("det_repairs", verdict_a)

            # Case B: Production (critic=None): 23-char caption + emoji + '테이프' overlap -> repaired by V_det in 1 LLM call!
            counts_b = {"plan": 0, "exec": 0}
            mech_bad = _clean_plan(
                front_narration="🔥거대한 댐 균열을 테이프 백 겹으로 덧대 두면 버틸 수 있을까요? 수압이 차오르는 순간 딱 삼 초 만에 통째로 터져 버립니다. 임시방편은 결국 더 크게 무너집니다.",
                front_caption_cues=[
                    "100톤 수압 댐 틈새에 테이프 100겹?",  # 23 chars + overlap
                    "수압이 차오르는 순간,\n딱 3초 만에 통째로 터집니다",
                ],
            )
            with patch("hookpipe.a_templates._make_gemini_json_caller") as mock_caller_factory:
                mock_caller_factory.return_value = lambda _s, _p: (_ for _ in ()).throw(
                    AssertionError("critic/executor caller must not be invoked when V_det passes")
                )
                out_b = make_template_scenario(
                    inp,
                    settings,
                    None,
                    Path(td) / "wb",
                    planner=lambda _s, _p: (counts_b.__setitem__("plan", counts_b["plan"] + 1) or mech_bad),
                    executor=lambda _s, _p: (counts_b.__setitem__("exec", counts_b["exec"] + 1) or _clean_plan()),
                )
            self.assertEqual(counts_b, {"plan": 1, "exec": 0})
            b1 = out_b["scenarios"][0]["beats"][0]
            self.assertNotIn("테이프", b1["narration"])
            self.assertIn("접착띠", b1["narration"])
            self.assertFalse(EMOJI_RE.search(b1["narration"]))
            for cue in b1["caption_cues"]:
                for ln in cue.split("\n"):
                    self.assertLessEqual(len(ln), CAPTION_MAX_CHARS)
            verdict_b = out_b["scenarios"][0]["ad_spec"]["critic_verdict"]
            self.assertTrue(verdict_b["passed"])
            self.assertTrue(verdict_b["skipped"])
            self.assertTrue(verdict_b["det_repairs"])

            # Case C: Semantic / strict-spoiler defects must escalate to Critic + Revise (plan=1, critic=1, exec=1)
            semantic_cases = [
                ("cliche", _clean_plan(twist_callback_line="물 새는 파이프에 딱 좋아요!")),
                (
                    "spoiler",
                    _clean_plan(
                        front_narration="거대한 댐 균열을 닥터픽스 접착띠 백 겹으로 덧대 두면 버틸 수 있을까요? 수압이 차오르는 순간 딱 삼 초 만에 통째로 터져 버립니다."
                    ),
                ),
                ("dead_air", _clean_plan(front_narration="댐에 붙였습니다.")),
            ]
            for label, bad_draft in semantic_cases:
                counts_c = {"plan": 0, "critic": 0, "exec": 0}
                exec_sys_seen: List[str] = []

                def _p(_s: str, _u: str, d: Dict[str, Any] = bad_draft, c: Dict[str, int] = counts_c) -> Dict[str, Any]:
                    c["plan"] += 1
                    return d

                def _c(_s: str, _u: str, c: Dict[str, int] = counts_c) -> Dict[str, Any]:
                    c["critic"] += 1
                    return _fail_verdict("규칙 위반", "결함을 수정하세요.")

                def _e(s: str, _u: str, c: Dict[str, int] = counts_c, log: List[str] = exec_sys_seen) -> Dict[str, Any]:
                    c["exec"] += 1
                    log.append(s)
                    return _clean_plan()

                out_c = make_template_scenario(
                    inp,
                    settings,
                    None,
                    Path(td) / f"wc_{label}",
                    planner=_p,
                    critic=_c,
                    executor=_e,
                )
                self.assertEqual(counts_c, {"plan": 1, "critic": 1, "exec": 1}, f"Failed for {label}")
                self.assertEqual(out_c["scenarios"][0]["ad_spec"]["critic_verdict"]["revisions"], 1)
                self.assertTrue(out_c["scenarios"][0]["ad_spec"]["critic_verdict"]["skipped"])
                self.assertIn("a_dam_tape_3d", exec_sys_seen[0])


if __name__ == "__main__":
    unittest.main()
