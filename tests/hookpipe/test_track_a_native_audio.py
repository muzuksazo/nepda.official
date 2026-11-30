"""Unit & FFmpeg integration tests for Track A Option A (`audio_mode`: `template_native` vs `tts_narration`)."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402
from app.project_store import ProjectStore  # noqa: E402
from app.storage import LocalStorageBackend  # noqa: E402
from app.store import JobStore  # noqa: E402
from app.track_a_templates import (  # noqa: E402
    _build_catalog_entry,
    _enrich_entry,
    _entries_from_catalog_payload,
    _sync_to_storage,
    _write_manifest_atomic,
)
from hookpipe.a_templates import (  # noqa: E402
    DIRECT_MAX_SEC,
    _assemble,
    _format_template_catalog_lines,
    _is_native_audio_template,
    _violations,
    make_template_scenario,
    repair_plan_deterministically,
)
from hookpipe.audio_mix import AudioPack, mix_bgm_and_sfx  # noqa: E402
from hookpipe.media import probe, run_ffmpeg  # noqa: E402
from hookpipe.render import render_hook  # noqa: E402
from hookpipe.service import HookPipeline  # noqa: E402
from tests.support.hookpipe import FakeMediaProvider, fake_body_writer, make_video, tools_or_none  # noqa: E402
from tests.support.tempdirs import temporary_directory  # noqa: E402

TOOLS = tools_or_none()

PRODUCT: Dict[str, Any] = {
    "name": "초강력 진공 보온 텀블러",
    "brand": "써모픽스",
    "category": "텀블러",
    "verified_facts": [
        "영하 10도 야외에서도 12시간 이상 음료 온도를 유지한다",
        "원터치 밀폐 뚜껑으로 가방에 넣어도 새지 않는다",
    ],
}


def _native_template(
    tid: str = "a_ps2_eoljukah_cafe",
    *,
    duration_sec: float = 15.0,
    burned_captions: bool = True,
) -> Dict[str, Any]:
    return {
        "template_id": tid,
        "abstract_law": "극한의 추위 앞에서도 사람은 결국 자기 고집대로 차가운 것을 찾는다",
        "genre": "absurd_skit",
        "hook_title": "영하 15도 폭설 속 전원 얼죽아 카페 (PS2 밈)",
        "tags": ["카페", "겨울", "얼음", "음료"],
        "audio_mode": "template_native",
        "burned_captions": burned_captions,
        "duration_sec": duration_sec,
        "beats": [
            {
                "order": 1,
                "role": "어긋난 시작",
                "duration_sec": duration_sec,
                "visual": "Retro PS2 winter cafe skit with Korean multi-cast VO, HUD, and burned captions",
                "narration": "",
                "caption": "영하 15도 폭설을 뚫고\n카페에 들어갔는데",
                "caption_cues": [
                    "영하 15도 폭설을 뚫고\n카페에 들어갔는데",
                    "롱패딩 손님 전원이\n아이스만 마시고 있습니다",
                    "결국 나도 한 모금 마시고\n정신이 번쩍 듭니다",
                ],
                "shows_product": False,
                "clip": f"{tid}/beat_01.mp4",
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
    }


def _native_plan(
    tid: str = "a_ps2_eoljukah_cafe",
    *,
    front_narration: str = "",
    cues: Optional[List[str]] = None,
    callback: str = "눈보라 속에서도 아이스 고집 부리다 손 얼기 싫으면, 이 보온병부터 챙기세요.",
) -> Dict[str, Any]:
    return {
        "abstract_law": "추위 앞에서도 고집을 꺾지 않으면 결국 온도 유지 장비가 답이다",
        "template_id": tid,
        "bridge_reason": "영하 15도 카페 밈의 온도 집착 상황이 진공 보온 유지 실물과 자연스럽게 이어진다",
        "hook_title": "영하 15도 폭설 속 전원 얼죽아 카페",
        "replacement_test_note": "극한 온도 대비 밈이라 어떤 보온·보냉 제품에도 적용 가능하다",
        "product_taboo_keywords": ["초강력 진공 보온 텀블러", "써모픽스", "텀블러"],
        "front_narration": front_narration,
        "front_caption_cues": cues
        or [
            "카페 손님들이 전부\n아이스만 시킵니다",
            "밖은 영하 15도인데\n얼음이 가득합니다",
        ],
        "twist_callback_line": callback,
    }


def _make_tone_mp3(out_path: Path, freq: int, dur: float, gain_db: float = 0.0) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:sample_rate=48000:duration={dur}",
            "-af",
            f"volume={gain_db:.1f}dB",
            "-ac",
            "2",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "128k",
            str(out_path),
        ],
        check=True,
    )


def _mean_volume_db(ffmpeg: str, media_path: Path, start_sec: float, dur_sec: float) -> float:
    proc = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostdin",
            "-ss",
            f"{start_sec:.3f}",
            "-t",
            f"{dur_sec:.3f}",
            "-i",
            str(media_path),
            "-vn",
            "-af",
            "volumedetect",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    match = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", proc.stderr)
    if not match:
        raise AssertionError(f"volumedetect missing mean_volume:\n{proc.stderr}")
    return float(match.group(1))


class TestTrackANativeAudioMetadataAndPlanner(unittest.TestCase):
    def test_track_a_templates_propagates_audio_mode_burned_captions_and_sync_refresh(self) -> None:
        native_entry = {
            "id": "a_ps2_eoljukah_cafe",
            "filename": "a_ps2_eoljukah_cafe.mp4",
            "title": "영하 15도 얼죽아 카페",
            "duration_sec": 15.0,
            "a_genre_archetype": "absurd_skit",
            "tags": ["카페", "겨울"],
            "visual_summary": "PS2 cafe 15s native audio skit",
            "default_hook_captions": ["첫 자막", "둘째 자막"],
            "audio_mode": "template_native",
            "burned_captions": True,
        }
        cat_native = _build_catalog_entry(native_entry)
        self.assertEqual(cat_native["audio_mode"], "template_native")
        self.assertTrue(cat_native["burned_captions"])
        self.assertEqual(cat_native["duration_sec"], 15.0)
        self.assertEqual(cat_native["beats"][0]["narration"], "")
        self.assertEqual(cat_native["beats"][0]["caption_cues"], ["첫 자막", "둘째 자막"])

        default_entry = {
            "id": "a_domino_docu_3d",
            "title": "도미노 실험",
            "duration_sec": 9.88,
            "visual_summary": "3D domino",
            "default_hook_captions": ["1cm 도미노"],
        }
        cat_default = _build_catalog_entry(default_entry)
        self.assertEqual(cat_default["audio_mode"], "tts_narration")
        self.assertFalse(cat_default["burned_captions"])
        self.assertTrue(cat_default["beats"][0]["narration"])

        roundtrip = _entries_from_catalog_payload({"version": 1, "templates": [cat_native, cat_default]})
        self.assertEqual(roundtrip[0]["audio_mode"], "template_native")
        self.assertTrue(roundtrip[0]["burned_captions"])
        self.assertEqual(roundtrip[1]["audio_mode"], "tts_narration")
        self.assertFalse(roundtrip[1]["burned_captions"])

        with temporary_directory() as td:
            root = Path(td)
            managed = root / "managed"
            managed.mkdir(parents=True, exist_ok=True)
            (managed / "a_ps2_eoljukah_cafe.mp4").write_bytes(b"mp4")
            enriched = _enrich_entry(native_entry, managed)
            assert enriched is not None
            self.assertEqual(enriched["audio_mode"], "template_native")
            self.assertTrue(enriched["burned_captions"])

            # Verify _sync_to_storage refreshes existing catalog.json entries cleanly
            stale_catalog = {
                "version": 1,
                "templates": [
                    {
                        "template_id": "a_ps2_eoljukah_cafe",
                        "abstract_law": "old law",
                        "genre": "absurd_skit",
                        "hook_title": "old title",
                        "tags": ["old"],
                        "beats": [
                            {
                                "order": 1,
                                "role": "어긋난 시작",
                                "duration_sec": 10.0,
                                "visual": "old visual",
                                "narration": "old tts narration",
                                "caption": "old cap",
                                "caption_cues": ["old cap"],
                                "shows_product": False,
                                "clip": "a_ps2_eoljukah_cafe/beat_01.mp4",
                            },
                            {"order": 2, "role": "패턴 인터럽트", "duration_sec": 0.3, "hold": True, "clip": None},
                        ],
                    }
                ],
            }

            class FakeStorage:
                def __init__(self) -> None:
                    self.objects: Dict[str, bytes] = {
                        "templates/a/catalog.json": json.dumps(stale_catalog, ensure_ascii=False).encode("utf-8")
                    }

                def download_file(self, key: str, dest: Path) -> str:
                    if key not in self.objects:
                        raise FileNotFoundError(key)
                    Path(dest).write_bytes(self.objects[key])
                    return str(dest)

                def upload_file(self, local_path: Path, key: str) -> str:
                    self.objects[key] = Path(local_path).read_bytes()
                    return f"https://r2.example/{key}"

                def delete_object(self, key: str) -> bool:
                    return self.objects.pop(key, None) is not None

            storage = FakeStorage()
            _write_manifest_atomic(managed, [native_entry])
            settings = SimpleNamespace(hook_a_templates="storage:templates/a")
            _sync_to_storage(managed, [native_entry], settings, storage)

            refreshed_cat = json.loads(storage.objects["templates/a/catalog.json"].decode("utf-8"))
            refreshed = refreshed_cat["templates"][0]
            self.assertEqual(refreshed["audio_mode"], "template_native")
            self.assertTrue(refreshed["burned_captions"])
            self.assertEqual(refreshed["duration_sec"], 15.0)
            self.assertEqual(refreshed["hook_title"], "영하 15도 얼죽아 카페")
            self.assertEqual(refreshed["tags"], ["카페", "겨울"])
            self.assertEqual(refreshed["abstract_law"], "PS2 cafe 15s native audio skit")
            self.assertEqual(refreshed["beats"][0]["duration_sec"], 15.0)
            self.assertEqual(refreshed["beats"][0]["visual"], "PS2 cafe 15s native audio skit")
            self.assertEqual(refreshed["beats"][0]["caption_cues"], ["첫 자막", "둘째 자막"])
            self.assertEqual(refreshed["beats"][0]["caption"], "첫 자막")
            self.assertEqual(refreshed["beats"][0]["narration"], "")

    def test_a_templates_native_audio_catalog_lines_repair_assemble_and_violations(self) -> None:
        self.assertGreaterEqual(DIRECT_MAX_SEC, 16.0)
        tpl = _native_template(duration_sec=15.0, burned_captions=True)
        self.assertTrue(_is_native_audio_template(tpl))
        self.assertFalse(_is_native_audio_template({"audio_mode": "tts_narration"}))

        catalog_lines = _format_template_catalog_lines([tpl])
        self.assertEqual(len(catalog_lines), 1)
        self.assertIn("template_native", catalog_lines[0])
        self.assertIn("TTS를 덮어쓰지 않음", catalog_lines[0])

        # repair_plan_deterministically must strip/keep front_narration == "" (never inject filler TTS)
        noisy_plan = _native_plan(front_narration="LLM이 실수로 채운 나레이션입니다")
        repaired, log = repair_plan_deterministically(noisy_plan, tpl, PRODUCT)
        self.assertEqual(repaired["front_narration"], "")
        self.assertIn("clear_native_narration:front_narration", log)

        # _assemble forces Beat 1 narration == "", sets audio_mode & burned_captions, preserves caption_cues & ad_spec
        worker_input = {"project_id": "prj_native1", "round": 1, "product_info": PRODUCT, "previous_scenarios": []}
        scenario = _assemble(worker_input, "storage:templates/a", tpl, _native_plan(front_narration="should be cleared"), ai_landing=False)
        self.assertAlmostEqual(scenario["hook_duration_sec"], 15.3, places=2)
        b1, b2 = scenario["beats"]
        self.assertEqual(b1["narration"], "")
        self.assertEqual(b1["audio_mode"], "template_native")
        self.assertTrue(b1["burned_captions"])
        self.assertEqual(b1["caption_cues"], tpl["beats"][0]["caption_cues"])
        self.assertEqual(b1["caption"], tpl["beats"][0]["caption"])
        self.assertTrue(b2["hold"])
        self.assertEqual(scenario["ad_spec"]["hook_audio_mode"], "template_native")
        self.assertTrue(scenario["ad_spec"]["hook_burned_captions"])
        self.assertTrue(scenario["ad_spec"]["twist_callback_line"])

        # _violations passes cleanly with 0 violations (skips MIN_FRONT_SYLLABLES_PER_SEC)
        errs = _violations(
            scenario,
            repaired["product_taboo_keywords"] + [PRODUCT["name"]],
            ai_landing=False,
            template=tpl,
            product=PRODUCT,
        )
        self.assertEqual(errs, [])

        # Missing twist_callback_line or spoiler leak still fails
        no_cb = {**scenario, "ad_spec": {**scenario["ad_spec"], "twist_callback_line": ""}}
        self.assertTrue(any("twist_callback_line" in e for e in _violations(no_cb, ["써모픽스"], ai_landing=False, template=tpl, product=PRODUCT)))

        leaked = {
            **scenario,
            "beats": [{**b1, "caption": "써모픽스 텀블러 최고", "caption_cues": ["써모픽스 텀블러 최고", "둘째 줄"]}, b2],
        }
        self.assertTrue(any("스포일러" in e for e in _violations(leaked, ["써모픽스"], ai_landing=False, template=tpl, product=PRODUCT)))

    def test_make_template_scenario_end_to_end_with_15s_native_template(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            lib = root / "a_lib"
            tpl = _native_template(duration_sec=15.0, burned_captions=True)
            clip_path = lib / "a_ps2_eoljukah_cafe" / "beat_01.mp4"
            clip_path.parent.mkdir(parents=True, exist_ok=True)
            clip_path.write_bytes(b"mp4")
            (lib / "catalog.json").write_text(
                json.dumps({"version": 1, "templates": [tpl]}, ensure_ascii=False),
                encoding="utf-8",
            )
            settings = Settings(_env_file=None, hook_a_templates=str(lib), hook_a_ai_landing=False)
            inp = {"project_id": "prj_native2", "round": 1, "product_info": PRODUCT, "previous_scenarios": []}
            seen_sys: List[str] = []

            def fake_plan(sys_prompt: str, _user_prompt: str) -> Dict[str, Any]:
                seen_sys.append(sys_prompt)
                return _native_plan(front_narration="")

            out = make_template_scenario(
                inp,
                settings,
                None,
                root / "work",
                planner=fake_plan,
                critic=lambda _s, _p: {"passed": True, "scores": {}, "defects": [], "fix_instructions": ""},
                executor=lambda _s, _p: _native_plan(),
            )
            self.assertIn("template_native", seen_sys[0])
            scn = out["scenarios"][0]
            self.assertEqual(scn["beats"][0]["narration"], "")
            self.assertEqual(scn["beats"][0]["audio_mode"], "template_native")
            self.assertEqual(scn["ad_spec"]["hook_audio_mode"], "template_native")
            self.assertAlmostEqual(scn["hook_duration_sec"], 15.3, places=2)

    def test_native_template_overlapping_noun_passes_in_single_call_without_critic_revise_loop(self) -> None:
        with temporary_directory() as td:
            root = Path(td)
            lib = root / "a_lib"
            tpl = _native_template(duration_sec=15.0, burned_captions=True)
            tpl["beats"][0]["caption"] = "영하 15도 폭설인데\n다들 얼음 커피야?!"
            tpl["beats"][0]["caption_cues"] = [
                "영하 15도 폭설인데\n다들 얼음 커피야?!",
                "어서오세요~ 시원한\n아아 한 잔 드릴까요?",
                "뇌가 얼었는데 어?\n근데 왜 맛있지?!",
            ]
            clip_path = lib / "a_ps2_eoljukah_cafe" / "beat_01.mp4"
            clip_path.parent.mkdir(parents=True, exist_ok=True)
            clip_path.write_bytes(b"mp4")
            (lib / "catalog.json").write_text(
                json.dumps({"version": 1, "templates": [tpl]}, ensure_ascii=False),
                encoding="utf-8",
            )
            ice_product = {
                "name": "24시간 얼음 보냉 텀블러",
                "brand": "써모픽스",
                "category": "텀블러",
                "verified_facts": ["이중 진공 단열로 24시간 얼음이 녹지 않는다"],
            }
            settings = Settings(_env_file=None, hook_a_templates=str(lib), hook_a_ai_landing=False)
            inp = {"project_id": "prj_ice_ov", "round": 1, "product_info": ice_product, "previous_scenarios": []}
            calls: List[str] = []

            def fake_plan(_s: str, _p: str) -> Dict[str, Any]:
                calls.append("plan")
                return {
                    **_native_plan(front_narration=""),
                    "product_taboo_keywords": ["24시간 얼음 보냉 텀블러", "써모픽스", "텀블러", "얼음"],
                }

            def fake_critic(_s: str, _p: str) -> Dict[str, Any]:
                calls.append("critic")
                return {"passed": True, "scores": {}, "defects": [], "fix_instructions": ""}

            def fake_exec(_s: str, _p: str) -> Dict[str, Any]:
                calls.append("exec")
                return _native_plan()

            out = make_template_scenario(
                inp,
                settings,
                None,
                root / "work",
                planner=fake_plan,
                critic=fake_critic,
                executor=fake_exec,
            )
            scn = out["scenarios"][0]
            self.assertEqual(calls, ["plan"])
            self.assertEqual(scn["ad_spec"]["critic_verdict"]["revisions"], 0)
            self.assertTrue(scn["ad_spec"]["critic_verdict"]["skipped"])


@unittest.skipUnless(TOOLS is not None, "ffmpeg required")
class TestTrackANativeAudioRenderAndMix(unittest.TestCase):
    def test_render_hook_native_audio_skips_tts_and_srt_and_preserves_audio_and_lufs(self) -> None:
        assert TOOLS is not None
        with temporary_directory() as td:
            root = Path(td)
            lib = root / "a_lib"
            tpl = _native_template(duration_sec=15.0, burned_captions=True)
            clip_path = lib / "a_ps2_eoljukah_cafe" / "beat_01.mp4"
            make_video(TOOLS, clip_path, seconds=15.0, audio=True)

            worker_input = {"project_id": "prj_render_native", "round": 1, "product_info": PRODUCT}
            scenario = _assemble(worker_input, str(lib), tpl, _native_plan(), ai_landing=False)

            settings = SimpleNamespace(
                hook_a_templates=str(lib),
                hook_assets_dir=str(root / "assets"),
                output_dir=str(root / "out"),
                hook_max_sec=20.0,
                hook_clip_resolution="720p",
                hook_burn_captions=True,
                hook_max_clip_sec_per_hook=45,
                video_model="fake",
                tts_model="fake",
                ffmpeg_bin=None,
                ffprobe_bin=None,
            )
            pipeline = HookPipeline(settings, None, None, SimpleNamespace(download_file=lambda k, d: None))
            provider = FakeMediaProvider(TOOLS)
            out_dir = root / "hook_out"
            result = render_hook(
                scenario,
                PRODUCT,
                out_dir,
                provider=provider,
                settings=settings,
                tools=TOOLS,
                resolve_asset=lambda ref: pipeline.resolve_asset(ref, root / "work"),
            )

            self.assertEqual(len(provider.tts_calls), 0)
            self.assertEqual(len(provider.video_calls), 0)
            self.assertFalse(result.captions_burned)
            self.assertEqual((out_dir / "hook.srt").read_text(encoding="utf-8"), "")
            self.assertIsNone(result.files["tts_audio"])
            self.assertIsNotNone(result.lufs)
            self.assertAlmostEqual(result.duration_sec, 15.3, delta=0.25)

            probed = probe(TOOLS, out_dir / "hook.mp4")
            self.assertTrue(probed.has_audio)
            meta = json.loads((out_dir / "render_meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["hook_audio_mode"], "template_native")
            self.assertTrue(meta["clip_audio_preserved"])
            self.assertFalse(meta["captions_burned"])
            self.assertIsNotNone(meta["lufs"])

    def test_mix_bgm_and_sfx_skip_hook_bgm_keeps_act1_untouched_and_mixes_act2(self) -> None:
        assert TOOLS is not None
        with temporary_directory() as td:
            root = Path(td)
            hook_bgm = root / "bgm_hook_a.mp3"
            body_bgm = root / "bgm_body.mp3"
            sfx = root / "sfx_transition.mp3"
            _make_tone_mp3(hook_bgm, 220, 8.0)
            _make_tone_mp3(body_bgm, 330, 8.0)
            _make_tone_mp3(sfx, 150, 0.30, gain_db=0.0)

            # Input video has silent Act 1 [0..5.0s] and silent Act 2 [5.0..12.0s] so any BGM bleed is immediately measurable
            vid = root / "native_silent.mp4"
            run_ffmpeg(
                TOOLS,
                [
                    "-f", "lavfi", "-i", "color=c=0x112233:s=360x640:d=12:r=30",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-t", "12", str(vid),
                ],
            )
            mix_bgm_and_sfx(
                vid,
                hook_sec=5.0,
                twist_sec=5.0,
                tools=TOOLS,
                pack=AudioPack(hook_bgm=hook_bgm, body_bgm=body_bgm, transition_sfx=sfx),
                tmp_dir=root / "_mix_skip",
                skip_hook_bgm=True,
            )
            act1_db = _mean_volume_db(TOOLS.ffmpeg, vid, 0.5, 3.8)
            sfx_db = _mean_volume_db(TOOLS.ffmpeg, vid, 4.70, 0.30)
            act2_db = _mean_volume_db(TOOLS.ffmpeg, vid, 6.0, 3.0)
            self.assertLess(act1_db, -55.0, f"Act 1 must have zero hook_bgm bleed, got {act1_db} dB")
            self.assertGreater(sfx_db, -35.0, f"Transition SFX should still fire at twist-0.30s, got {sfx_db} dB")
            self.assertGreater(act2_db, -35.0, f"Act 2 body_bgm should be mixed, got {act2_db} dB")

            # Critical fallback guard: skip_hook_bgm=True with missing body_bgm or pivot_sec < 2.0 must NEVER fall through
            vid_no_body = root / "native_no_body.mp4"
            run_ffmpeg(
                TOOLS,
                [
                    "-f", "lavfi", "-i", "color=c=0x112233:s=360x640:d=8:r=30",
                    "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-t", "8", str(vid_no_body),
                ],
            )
            mix_bgm_and_sfx(
                vid_no_body,
                hook_sec=5.0,
                twist_sec=5.0,
                tools=TOOLS,
                pack=AudioPack(hook_bgm=hook_bgm, body_bgm=None, transition_sfx=None),
                tmp_dir=root / "_mix_no_body",
                skip_hook_bgm=True,
            )
            no_body_act1_db = _mean_volume_db(TOOLS.ffmpeg, vid_no_body, 0.5, 4.0)
            no_body_act2_db = _mean_volume_db(TOOLS.ffmpeg, vid_no_body, 5.2, 2.0)
            self.assertLess(no_body_act1_db, -55.0)
            self.assertLess(no_body_act2_db, -55.0)

    def test_service_process_render_passes_skip_hook_bgm_for_template_native(self) -> None:
        assert TOOLS is not None
        with temporary_directory() as td:
            root = Path(td)
            body_clip = make_video(TOOLS, root / "upload_01.mp4", seconds=6.0, width=360, height=640)
            tpl_clip = root / "assets" / "a_ps2_eoljukah_cafe" / "beat_01.mp4"
            make_video(TOOLS, tpl_clip, seconds=10.0, audio=True)

            audio_dir = root / "audio_stems"
            audio_dir.mkdir(parents=True, exist_ok=True)
            _make_tone_mp3(audio_dir / "bgm_hook_a.mp3", 220, 4.0)
            _make_tone_mp3(audio_dir / "bgm_body.mp3", 330, 6.0)
            _make_tone_mp3(audio_dir / "sfx_transition.mp3", 150, 0.30)

            settings = Settings(
                _env_file=None,
                gemini_api_key="dummy-key",
                tts_provider="gemini",
                work_root=str(root / "work"),
                output_dir=str(root / "outputs"),
                db_path=str(root / "napda.db"),
                hook_assets_dir=str(root / "assets"),
                body_target_sec=6.0,
                hook_bgm_enabled=True,
                hook_endcard_enabled=False,
                hook_audio_location=str(audio_dir),
            )
            proj_store = ProjectStore(settings.db_path)
            job_store = JobStore(settings.db_path)
            storage = LocalStorageBackend(root / "objects")
            proj = proj_store.create_project(
                "prj_native_svc",
                "usr_1",
                product=PRODUCT,
                selected_types=["A"],
                flow_mode="guide_first",
            )
            proj_store.update_project(
                proj["project_id"],
                uploads={"clips": [{"shot_no": 1, "local_path": str(body_clip)}]},
            )
            job_store.create_job("job_native_svc", proj["project_id"], {}, status="QUEUED", stage="QUEUED")

            tpl = _native_template(duration_sec=10.0, burned_captions=True)
            native_scn = _assemble(
                {"project_id": proj["project_id"], "round": 1, "product_info": PRODUCT},
                str(root / "assets"),
                tpl,
                _native_plan(),
                ai_landing=False,
            )

            mix_calls: List[Dict[str, Any]] = []
            orig_mix = mix_bgm_and_sfx

            def _spy_mix(video_mp4: Path, **kw: Any) -> Optional[float]:
                mix_calls.append(dict(kw))
                return orig_mix(video_mp4, **kw)

            provider = FakeMediaProvider(TOOLS, seconds_per_char=0.06)
            hp = HookPipeline(
                settings,
                proj_store,
                job_store,
                storage,
                provider_factory=lambda _cfg: provider,
                tools=TOOLS,
                body_writer=fake_body_writer,
            )
            with patch("hookpipe.service.mix_bgm_and_sfx", side_effect=_spy_mix):
                hp.process_render(proj["project_id"], "job_native_svc", "usr_1", native_scn, voice="Kore")

            job = job_store.get_job("job_native_svc")
            self.assertIsNotNone(job)
            self.assertEqual(job["status"], "QC_READY", job.get("error"))
            self.assertEqual(len(mix_calls), 1)
            self.assertTrue(mix_calls[0]["skip_hook_bgm"])
            # Beat 1 had native audio so only the 2 body lines ran TTS (0 hook TTS calls)
            self.assertEqual(len(provider.tts_calls), 2)
            hook_dirs = list((root / "outputs" / proj["project_id"]).glob("hook_*"))
            self.assertEqual(len(hook_dirs), 1)
            meta = json.loads((hook_dirs[0] / "render_meta.json").read_text(encoding="utf-8"))
            self.assertEqual(meta["hook_audio_mode"], "template_native")
            self.assertIsNone(meta["tts_model"])

            # Verify tts_narration scenario passes skip_hook_bgm=False
            tts_tpl = {
                **tpl,
                "template_id": "a_dam_tape_3d",
                "audio_mode": "tts_narration",
                "burned_captions": False,
                "beats": [
                    {**tpl["beats"][0], "clip": "a_ps2_eoljukah_cafe/beat_01.mp4", "narration": "테스트 나레이션입니다."},
                    tpl["beats"][1],
                ],
            }
            tts_scn = _assemble(
                {"project_id": proj["project_id"], "round": 2, "product_info": PRODUCT},
                str(root / "assets"),
                tts_tpl,
                {
                    **_native_plan(tid="a_dam_tape_3d"),
                    "front_narration": "영하 십오도 추위에도 아이스만 마시는 이유가 무엇일까요.",
                },
                ai_landing=False,
            )
            self.assertEqual(tts_scn["ad_spec"]["hook_audio_mode"], "tts_narration")
            job_store.create_job("job_tts_svc", proj["project_id"], {}, status="QUEUED", stage="QUEUED")
            with patch("hookpipe.service.mix_bgm_and_sfx", side_effect=_spy_mix):
                hp.process_render(proj["project_id"], "job_tts_svc", "usr_1", tts_scn, voice="Kore")
            self.assertEqual(len(mix_calls), 2)
            self.assertFalse(mix_calls[1]["skip_hook_bgm"])


if __name__ == "__main__":
    unittest.main()
