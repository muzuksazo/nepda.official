"""Live Staging Track A Multi-Product Template Diversity & Edge-Case Matrix + 4 Full E2E Renders."""

from __future__ import annotations

import argparse
from datetime import datetime
from email.utils import parsedate_to_datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.error
import urllib.request

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.auth import AuthenticatedUser, issue_session_token  # noqa: E402

DEFAULT_BASE_URL = os.environ.get(
    "NAPDA_BASE_URL",
    "https://napda-backend-staging-pwdvuwrqfa-du.a.run.app",
)
DEFAULT_GCP_PROJECT = os.environ.get("NAPDA_GCP_PROJECT", "gentle-voltage-464223-h6")
DEFAULT_SESSION_SECRET_NAME = os.environ.get("NAPDA_SESSION_SECRET_NAME", "napda-staging-session-secret")
DEFAULT_ADMIN_BEARER_NAME = os.environ.get("NAPDA_ADMIN_BEARER_NAME", "napda-api-bearer-token")

SCENARIO_TIMEOUT_SEC = 240
RENDER_TIMEOUT_SEC = 600
COST_CAP_USD = 0.25

CASES: list[dict[str, Any]] = [
    {
        "case_id": "case1_domino",
        "expected_template": "a_domino_docu_3d",
        "product": {
            "name": "접이식 대용량 수납박스",
            "category": "living",
            "price_or_offer": "3개 세트 29,900원 · 무료배송",
            "verified_facts": [
                "60L 대용량 적층 구조로 5단까지 흔들림 없이 쌓임",
                "미사용 시 5cm 두께로 슬림하게 접어 보관",
                "앞문·윗문 양방향 개폐로 쌓아둔 상태에서도 꺼내기 편리",
            ],
        },
        "giveaway_words": ["수납박스", "수납함", "리빙박스", "접이식"],
    },
    {
        "case_id": "case2_wind_umbrella",
        "expected_template": "a_jet_umbrella_3d",
        "product": {
            "name": "카본 10살 방풍 장우산",
            "category": "living",
            "price_or_offer": "1+1 특가 24,900원",
            "verified_facts": [
                "초속 25m 강풍에도 뒤집히지 않는 이중 통풍 카본 뼈대",
                "원터치 자동 개폐 손잡이",
                "초발수 테프론 코팅으로 한 번만 털어도 물기 제거",
            ],
        },
        "giveaway_words": ["장우산", "우산", "방풍우산", "카본"],
    },
    {
        "case_id": "case3_dam_silicone",
        "expected_template": "a_dam_tape_3d",
        "product": {
            "name": "싱크대 배수구 방수 실리콘 매트",
            "category": "living",
            "price_or_offer": "오늘만 12,900원 · 무료배송",
            "verified_facts": [
                "물 넘침과 틈새 누수를 원천 차단하는 밀착 립 구조",
                "주방·욕실 타일 위에 접착제 없이 초밀착",
                "열탕 소독 가능한 식품등급 실리콘",
            ],
        },
        "giveaway_words": ["실리콘매트", "실리콘 매트", "배수구", "싱크대", "방수매트"],
    },
    {
        "case_id": "case4_subway_backpack",
        "expected_template": "a_ps2_subway_rush",
        "requested_category": "fashion",
        "product": {
            "name": "초경량 출퇴근 슬림 백팩",
            "category": "living",
            "price_or_offer": "얼리버드 49,000원",
            "verified_facts": [
                "무게 480g, 두께 9cm 초슬림 설계로 만원 지하철에서도 걸리지 않음",
                "16인치 노트북 독립 충격보호 수납",
                "생활 방수 코듀라 원단",
            ],
        },
        "giveaway_words": ["백팩", "노트북가방", "슬림백팩", "코듀라"],
    },
    {
        "case_id": "case5_cafe_tumbler",
        "expected_template": "a_ps2_eoljukah_cafe",
        "product": {
            "name": "24시간 보냉 스텐 텀블러",
            "category": "living",
            "price_or_offer": "론칭 특가 19,900원",
            "verified_facts": [
                "진공 이중벽 구조로 한겨울·한여름 얼음 24시간 유지",
                "표면 결로 현상 없어 가방 속 젖음 방지",
                "원터치 완전 밀폐 누수 방지 뚜껑",
            ],
        },
        "giveaway_words": ["텀블러", "보온병", "보냉병", "스텐"],
    },
    {
        "case_id": "case6_office_labeler",
        "expected_template": "a_office_revenge_drama",
        "requested_category": "tech",
        "product": {
            "name": "무선 데스크 미니 라벨프린터",
            "category": "stationery",
            "price_or_offer": "스타터팩 34,900원 · 라벨지 3롤 증정",
            "verified_facts": [
                "스마트폰 블루투스 연결 3초 만에 방수 라벨 인쇄",
                "잉크 교체 필요 없는 감열식 출력",
                "서류·케이블·비품 정리 원클릭 템플릿 제공",
            ],
        },
        "giveaway_words": ["라벨프린터", "라벨기", "라벨지", "프린터"],
    },
    {
        "case_id": "case7_edge_minimal",
        "expected_template": None,
        "requested_category": "pet",
        "product": {
            "name": "고양이 저자극 죽은털 제거 빗",
            "category": "living",
            # price_or_offer intentionally omitted
            "verified_facts": [
                "원터치 버튼으로 뭉친 털 한 번에 분리",
            ],
        },
        "giveaway_words": ["고양이", "죽은털", "고양이빗", "반려묘"],
    },
]

_SECRET_KEY_RE = re.compile(r"(token|secret|jwt|cookie|authorization|password|credential|access_key)", re.I)


def _resolve_secret(env_var: str, gcp_secret_name: str, gcp_project: str) -> str:
    """Resolve credential from environment first, falling back to gcloud Secret Manager if available."""
    direct = os.environ.get(env_var, "").strip()
    if direct:
        return direct
    gcloud_bin = os.environ.get("NAPDA_GCLOUD_BIN") or shutil.which("gcloud")
    if not gcloud_bin:
        raise RuntimeError(
            f"Missing {env_var} env var and `gcloud` CLI not found for Secret Manager fallback ({gcp_secret_name})."
        )
    if not gcp_project:
        raise RuntimeError(
            f"Missing {env_var} env var and NAPDA_GCP_PROJECT is empty for Secret Manager fallback."
        )
    return subprocess.check_output(
        [
            gcloud_bin,
            "secrets",
            "versions",
            "access",
            "latest",
            "--secret",
            gcp_secret_name,
            "--project",
            gcp_project,
        ],
        text=True,
    ).strip()


def _sanitize_obj(val: Any) -> Any:
    """Redact secret-like keys and strip presigned query parameters before writing JSON artifacts."""
    if isinstance(val, dict):
        out = {}
        for k, v in val.items():
            if _SECRET_KEY_RE.search(str(k)) and isinstance(v, str) and len(v) > 12:
                out[k] = "<redacted>"
            else:
                out[k] = _sanitize_obj(v)
        return out
    if isinstance(val, list):
        return [_sanitize_obj(v) for v in val]
    if isinstance(val, str):
        val = re.sub(r"(https?://[^\s\"'<>?]+)\?[^\s\"'<>]+", r"\1?<sanitized>", val)
        val = re.sub(r"(/v1/[^\s\"'<>?]+)\?[^\s\"'<>]+", r"\1?<sanitized>", val)
        return val
    return val


def _save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_sanitize_obj(data), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _http_json(
    method: str,
    url: str,
    payload: dict | None = None,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = 240,
) -> tuple[int, dict]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req_headers = {"Accept": "application/json", **(headers or {})}
    if data is not None:
        req_headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HTTP {exc.code} {method} {url}: {body[:1000]}") from exc


def _extract_hook_content(scn: dict, usage_events: list[dict]) -> tuple[str, list[str]]:
    """Extract 0-10s hook narration and 0-10s captions from scenario + planner response_preview."""
    beats = scn.get("beats") or []
    pre_beats = []
    for b in beats:
        role = str(b.get("role") or "")
        dur = float(b.get("duration_sec") or 0.0)
        if b.get("hold") or role in {"패턴 인터럽트", "silence_gap"} or dur < 1.0:
            break
        pre_beats.append(b)

    hook_narration = " ".join(str(b.get("narration") or "").strip() for b in pre_beats if b.get("narration")).strip()

    cues_from_usage: list[str] = []
    for ev in usage_events:
        if ev.get("stage") in {"a_template", "execute_revise"} or ev.get("step_name") in {"plan_template", "execute_revise"}:
            meta = ev.get("metadata") if isinstance(ev.get("metadata"), dict) else {}
            prev = meta.get("response_preview")
            if isinstance(prev, str) and "front_caption_cues" in prev:
                try:
                    parsed = json.loads(prev)
                    raw_cues = parsed.get("front_caption_cues") or []
                    if isinstance(raw_cues, list) and raw_cues:
                        cues_from_usage = [str(c).strip() for c in raw_cues if str(c).strip()]
                except Exception:
                    pass

    if cues_from_usage:
        det_repairs = ((scn.get("ad_spec") or {}).get("critic_verdict") or {}).get("det_repairs") or []
        repaired_cues = list(cues_from_usage)
        for rep in det_repairs:
            m = re.match(r"^overlap_paraphrase:front_caption_cues:(.+?)->(.+)$", str(rep))
            if m:
                w, repl = m.group(1), m.group(2)
                pat = re.compile(re.escape(w), flags=re.IGNORECASE)
                repaired_cues = [pat.sub(repl, c) for c in repaired_cues]
        hook_captions = repaired_cues
    else:
        hook_captions = []
        for b in pre_beats:
            bc = b.get("caption_cues")
            if isinstance(bc, list) and bc:
                hook_captions.extend(str(x).strip() for x in bc if str(x).strip())
            elif b.get("caption"):
                hook_captions.append(str(b["caption"]).strip())
    return hook_narration, hook_captions


def _check_spoilers(
    product_name: str,
    giveaway_words: list[str],
    ad_spec: dict,
    hook_narration: str,
    hook_captions: list[str],
) -> list[dict[str, str]]:
    """Automated check for product name tokens / category giveaway words in 0-10s hook."""
    name_tokens = [
        tok.strip()
        for tok in re.split(r"[\s,./()\-·+]+", product_name)
        if len(tok.strip()) >= 2
    ]
    taboo_words = [str(w).strip() for w in (ad_spec.get("product_taboo_keywords") or []) if len(str(w).strip()) >= 2]
    candidates = list(dict.fromkeys([*name_tokens, *giveaway_words, *taboo_words]))

    surface_narr = hook_narration.lower()
    surface_caps = " ".join(hook_captions).replace("\n", " ").lower()
    hits: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for word in candidates:
        w = word.lower()
        if w in surface_narr and ("narration", word) not in seen:
            seen.add(("narration", word))
            hits.append({"field": "hook_narration_0_10s", "token": word})
        if w in surface_caps and ("captions", word) not in seen:
            seen.add(("captions", word))
            hits.append({"field": "hook_captions_0_10s", "token": word})
    return hits


def _summarize_events(events: list[dict]) -> dict[str, Any]:
    calls = len(events)
    cost = round(sum(float(ev.get("estimated_cost_usd") or 0.0) for ev in events), 6)
    cached_tokens = sum(
        int(ev.get("cached_tokens") or (ev.get("metadata") or {}).get("cached_tokens") or 0)
        for ev in events
    )
    total_latency_ms = sum(int(ev.get("latency_ms") or 0) for ev in events)
    return {
        "calls": calls,
        "cost_usd": cost,
        "cached_tokens": cached_tokens,
        "api_latency_s": round(total_latency_ms / 1000.0, 3),
    }


def _probe_video(path: Path) -> dict[str, Any]:
    return json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration,bit_rate,size",
                "-show_entries",
                "stream=index,codec_type,codec_name,width,height,r_frame_rate,sample_rate,channels",
                "-of",
                "json",
                str(path),
            ],
            text=True,
        )
    )


def _measure_ebur128_lufs(path: Path) -> float | None:
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostdin", "-i", str(path), "-vn", "-af", "ebur128", "-f", "null", "-"],
        capture_output=True,
        text=True,
        check=True,
    )
    stderr = proc.stderr or ""
    m = re.search(r"Integrated loudness:\s*\n\s*I:\s*(-?[0-9.]+)\s*LUFS", stderr)
    if not m:
        matches = re.findall(r"\bI:\s*(-?[0-9.]+)\s*LUFS", stderr)
        if matches:
            return float(matches[-1])
        return None
    return float(m.group(1))


def _measure_tail_2s_db(path: Path, dur: float) -> float | None:
    tail_ss = max(0.0, dur - 2.0)
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-ss",
            f"{tail_ss:.3f}",
            "-t",
            "2.0",
            "-i",
            str(path),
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
    m = re.search(r"mean_volume:\s*(-?[0-9.]+)\s*dB", proc.stderr or "")
    return float(m.group(1)) if m else None


def _render_case(
    *,
    base_url: str,
    out_dir: Path,
    case_rec: dict[str, Any],
    clip_bytes: bytes,
    clip_dur: float,
    clip_w: int,
    clip_h: int,
    uid: str,
    user_headers: dict[str, str],
    admin_headers: dict[str, str],
    baseline_event_ids: set[str],
) -> dict[str, Any]:
    cid = case_rec["case_id"]
    pid = case_rec["project_id"]
    sid = case_rec["scenario_id"]
    case_dir = out_dir / cid
    case_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n[phase2] Rendering {cid} (pid={pid}, sid={sid}, tpl={case_rec['actual_template']})...")
    t_render_start = time.monotonic()

    reused_existing = False
    render_wall_s: float | None = None
    try:
        _, existing_deliv = _http_json("GET", f"{base_url}/v1/projects/{pid}/deliverables", headers=user_headers, timeout=60)
    except Exception:
        existing_deliv = {}

    if existing_deliv.get("status") == "QC_READY" and existing_deliv.get("job_id"):
        deliv = existing_deliv
        jid = str(deliv["job_id"])
        reused_existing = True
        print(f"[{cid}] reusing already QC_READY job_id={jid}")
    else:
        _http_json(
            "POST",
            f"{base_url}/v1/projects/{pid}/scenarios/{sid}/select",
            {},
            headers=user_headers,
        )

        obj_key = f"uploads/{uid}/{pid}/shot1.mp4"
        _, presign = _http_json(
            "POST",
            f"{base_url}/v1/uploads/presign",
            {"object_key": obj_key, "content_type": "video/mp4"},
            headers=user_headers,
        )
        put_req = urllib.request.Request(
            presign["upload_url"],
            data=clip_bytes,
            headers={"Content-Type": "video/mp4"},
            method="PUT",
        )
        with urllib.request.urlopen(put_req, timeout=120) as put_resp:
            if put_resp.status not in (200, 201, 204):
                raise RuntimeError(f"Unexpected upload PUT status: {put_resp.status}")

        _, up_done = _http_json(
            "POST",
            f"{base_url}/v1/projects/{pid}/uploads/complete",
            {
                "clips": [
                    {
                        "shot_no": 1,
                        "object_key": presign["object_key"],
                        "file_size_bytes": len(clip_bytes),
                        "duration_sec": round(clip_dur, 2),
                        "width": clip_w,
                        "height": clip_h,
                    }
                ]
            },
            headers=user_headers,
        )
        print(f"[{cid}] upload_status={up_done.get('upload_status')} dur={up_done.get('total_duration_sec')}")

        _, render_res = _http_json(
            "POST",
            f"{base_url}/v1/projects/{pid}/renders",
            {"scenario_id": sid, "voice_id": "Kore", "resolution": "720p"},
            headers=user_headers,
        )
        jid = render_res["job_id"]
        print(f"[{cid}] render job_id={jid}")

        deadline = time.time() + RENDER_TIMEOUT_SEC
        deliv = {}
        last_st = None
        while time.time() < deadline:
            try:
                _, deliv = _http_json(
                    "GET",
                    f"{base_url}/v1/projects/{pid}/deliverables",
                    headers=user_headers,
                    timeout=60,
                )
            except Exception as poll_exc:
                print(f"[{cid}] poll transient error: {poll_exc}; retrying...")
                time.sleep(5)
                continue
            st = deliv.get("status")
            if st != last_st:
                print(f"[{cid}] deliverables status={st}")
                last_st = st
            if st in {"QC_READY", "FAILED"}:
                break
            time.sleep(5)
        else:
            raise TimeoutError(f"{cid} timed out after {RENDER_TIMEOUT_SEC}s (last={deliv.get('status')})")

        render_wall_s = round(time.monotonic() - t_render_start, 3)

    _save_json(case_dir / "deliverables.json", deliv)

    _, post_usage = _http_json("GET", f"{base_url}/v1/admin/usage/projects/{pid}", headers=admin_headers)
    _save_json(case_dir / "usage_post_render.json", post_usage)

    all_events = post_usage.get("events") or []
    if baseline_event_ids:
        cycle_events = [
            ev for ev in all_events
            if (ev.get("event_id") in baseline_event_ids)
            or (ev.get("job_id") == jid)
            or (ev.get("stage") not in {"a_template", "critic_gate", "execute_revise"})
        ]
    else:
        cycle_events = all_events

    cycle_stats = _summarize_events(cycle_events)
    proj_totals = post_usage.get("totals") or {}
    proj_cum_cost = round(float(proj_totals.get("estimated_cost_usd") or 0.0), 6)

    if cycle_stats["cost_usd"] > COST_CAP_USD:
        raise RuntimeError(
            f"COST CAP EXCEEDED on {cid} render: cycle_cost=${cycle_stats['cost_usd']:.6f} > ${COST_CAP_USD:.2f}"
        )

    render_status = str(deliv.get("status") or "UNKNOWN")
    if render_status == "FAILED":
        raise RuntimeError(f"{cid} render FAILED: {json.dumps(_sanitize_obj(deliv), ensure_ascii=False)}")

    video_info = deliv.get("video") or {}
    dl_url = video_info.get("download_url") or video_info.get("stream_url")
    if not dl_url:
        raise RuntimeError(f"{cid} missing video download_url")
    dl_req = (
        urllib.request.Request(f"{base_url}{dl_url}", headers=user_headers)
        if dl_url.startswith("/")
        else urllib.request.Request(dl_url)
    )
    final_mp4 = case_dir / "final.mp4"
    last_modified_hdr = None
    with urllib.request.urlopen(dl_req, timeout=120) as r:
        last_modified_hdr = r.headers.get("Last-Modified")
        final_mp4.write_bytes(r.read())
    print(f"[{cid}] downloaded {final_mp4.name} ({final_mp4.stat().st_size} bytes)")

    if render_wall_s is None and last_modified_hdr:
        try:
            lm_dt = parsedate_to_datetime(last_modified_hdr)
            render_evs = [ev for ev in all_events if ev.get("job_id") == jid and ev.get("created_at")]
            if render_evs:
                first_ev_dt = datetime.fromisoformat(str(render_evs[0]["created_at"]))
                render_wall_s = round((lm_dt - first_ev_dt).total_seconds() + 9.0, 3)
        except Exception:
            render_wall_s = None

    srt_url = video_info.get("srt_url")
    if srt_url:
        try:
            srt_req = (
                urllib.request.Request(f"{base_url}{srt_url}", headers=user_headers)
                if srt_url.startswith("/")
                else urllib.request.Request(srt_url)
            )
            with urllib.request.urlopen(srt_req, timeout=60) as sr:
                (case_dir / "final.srt").write_bytes(sr.read())
        except Exception as exc:
            print(f"[{cid}] warning: failed to download final.srt: {exc}")

    probe = _probe_video(final_mp4)
    dur = float(probe["format"]["duration"])
    v_stream = next((s for s in (probe.get("streams") or []) if s.get("codec_type") == "video"), {})
    w = int(v_stream.get("width") or 0)
    h = int(v_stream.get("height") or 0)
    res_str = f"{w}x{h}" if w and h else None

    lufs = _measure_ebur128_lufs(final_mp4)
    tail_2s_db = _measure_tail_2s_db(final_mp4, dur)

    contact_sheet = case_dir / "contact_sheet.png"
    fps_expr = f"11.5/{dur:.3f}" if dur > 0.5 else "1"
    subprocess.check_call(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(final_mp4),
            "-vf",
            f"fps={fps_expr},scale=270:480,tile=4x3",
            "-frames:v",
            "1",
            str(contact_sheet),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    end_frames: dict[str, str] = {}
    for offset in (2.5, 1.0, 0.3):
        ts = max(0.0, dur - offset)
        fname = f"ending_minus_{offset:.1f}s.png"
        fpath = case_dir / fname
        subprocess.check_call(
            ["ffmpeg", "-y", "-ss", f"{ts:.3f}", "-i", str(final_mp4), "-frames:v", "1", str(fpath)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        end_frames[fname] = str(fpath)

    return {
        "rendered": True,
        "render_job_id": jid,
        "render_status": render_status,
        "render_wall_s": render_wall_s,
        "reused_existing_render": reused_existing,
        "total_calls": cycle_stats["calls"],
        "total_cost_usd": cycle_stats["cost_usd"],
        "total_latency_s": round(case_rec["scenario_latency_s"] + render_wall_s, 3) if render_wall_s is not None else None,
        "total_api_latency_s": cycle_stats["api_latency_s"],
        "project_cumulative_calls": int(proj_totals.get("total_calls") or cycle_stats["calls"]),
        "project_cumulative_cost_usd": proj_cum_cost,
        "duration_sec": round(dur, 3),
        "resolution": res_str,
        "lufs": lufs,
        "deliverables_lufs": video_info.get("lufs"),
        "tail_2s_db": tail_2s_db,
        "final_mp4": str(final_mp4),
        "contact_sheet": str(contact_sheet),
        "endcard_frames": end_frames,
    }


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    default_out = os.environ.get("NAPDA_E2E_OUT_DIR") or str(
        Path(tempfile.gettempdir()) / "napda_track_a_diversity"
    )
    parser = argparse.ArgumentParser(
        description="Run live Staging Track A multi-product template diversity matrix & 4 full E2E renders."
    )
    parser.add_argument(
        "--base-url",
        default=DEFAULT_BASE_URL,
        help="Target backend base URL (env: NAPDA_BASE_URL).",
    )
    parser.add_argument(
        "--out-dir",
        default=default_out,
        help="Directory to store JSON/MP4/PNG artifacts (env: NAPDA_E2E_OUT_DIR).",
    )
    parser.add_argument(
        "--clip",
        default=os.environ.get("NAPDA_E2E_CLIP", ""),
        help="Path to a real >=12s 9:16 MP4 product clip to upload (env: NAPDA_E2E_CLIP).",
    )
    parser.add_argument(
        "--gcp-project",
        default=DEFAULT_GCP_PROJECT,
        help="GCP project for optional Secret Manager fallback (env: NAPDA_GCP_PROJECT).",
    )
    parser.add_argument(
        "--uid",
        default="user-e2e-diversity-v1",
        help="Synthetic internal user_id minted into napda_session Cookie JWT.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    base_url = args.base_url.rstrip("/")
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    if not args.clip:
        raise RuntimeError("Missing --clip path (or NAPDA_E2E_CLIP env var) pointing to a real >=12s MP4 clip.")
    clip_path = Path(args.clip).expanduser().resolve()
    if not clip_path.is_file():
        raise FileNotFoundError(f"Missing >=12s upload clip: {clip_path}")

    probe_clip = _probe_video(clip_path)
    clip_dur = float(probe_clip["format"]["duration"])
    v_clip = next(s for s in probe_clip["streams"] if s["codec_type"] == "video")
    clip_w = int(v_clip["width"])
    clip_h = int(v_clip["height"])
    assert clip_dur >= 12.0, f"Clip duration {clip_dur} < 12.0s"
    print(f"[clip] {clip_path.name} dur={clip_dur:.2f}s {clip_w}x{clip_h}")

    # Strict separation: session JWT for user Cookie auth vs admin Bearer token for /v1/admin/*
    session_secret = _resolve_secret("NAPDA_SESSION_SECRET", DEFAULT_SESSION_SECRET_NAME, args.gcp_project)
    admin_bearer = _resolve_secret("NAPDA_ADMIN_BEARER", DEFAULT_ADMIN_BEARER_NAME, args.gcp_project)
    admin_headers = {"Authorization": f"Bearer {admin_bearer}"}

    _, tpl_resp = _http_json("GET", f"{base_url}/v1/admin/templates/track-a", headers=admin_headers)
    _save_json(out_dir / "admin_templates_track_a.json", tpl_resp)
    all_tpls = tpl_resp.get("templates") or []
    active_tpls = [t for t in all_tpls if t.get("enabled", True)]
    active_ids = [str(t.get("id")) for t in active_tpls]
    print(f"[templates] total={len(all_tpls)} active={len(active_tpls)} ids={active_ids}")

    _, accounts_resp = _http_json("GET", f"{base_url}/v1/admin/accounts", headers=admin_headers)
    internal_emails = [
        a["email"]
        for a in (accounts_resp.get("accounts") or [])
        if a.get("is_internal") and a.get("email")
    ]
    if not internal_emails:
        raise RuntimeError("No internal account found in /v1/admin/accounts")

    uid = args.uid
    user = AuthenticatedUser(
        user_id=uid,
        email=internal_emails[0],
        name="Diversity Tester V1",
        picture=None,
    )
    session_tok, _ = issue_session_token(user, session_secret, ttl_days=1)
    user_headers = {"Cookie": f"napda_session={session_tok}"}

    _, me = _http_json("GET", f"{base_url}/v1/auth/me", headers=user_headers)
    _save_json(out_dir / "auth_me.json", me)
    quota = me.get("quota") or {}
    print(f"[auth] uid={me['user']['user_id']} is_internal={me['user'].get('is_internal')} remaining_today={quota.get('remaining_today')}")

    # Phase 1: 8 Scenario Cases
    case_records: dict[str, dict[str, Any]] = {}
    case_event_ids: dict[str, set[str]] = {}

    for idx, spec in enumerate(CASES, 1):
        cid = spec["case_id"]
        cdir = out_dir / cid
        cdir.mkdir(parents=True, exist_ok=True)
        scn_file = cdir / "scenario.json"
        usage_file = cdir / "usage_scenario.json"
        meta_file = cdir / "meta.json"

        if scn_file.is_file() and usage_file.is_file():
            print(f"\n[phase1 {idx}/8] {cid} (resuming from saved scenario.json)")
            scn_resp = json.loads(scn_file.read_text(encoding="utf-8"))
            usage = json.loads(usage_file.read_text(encoding="utf-8"))
            pid = scn_resp["project_id"]
            events = usage.get("events") or []
            u_stats = _summarize_events(events)
            if meta_file.is_file():
                scn_latency_s = float(json.loads(meta_file.read_text(encoding="utf-8"))["scenario_latency_s"])
            else:
                scn_latency_s = u_stats["api_latency_s"]
        else:
            print(f"\n[phase1 {idx}/8] {cid}: {spec['product']['name']}")
            _, proj = _http_json(
                "POST",
                f"{base_url}/v1/projects",
                {"product": spec["product"], "selected_types": ["A"]},
                headers=user_headers,
            )
            pid = proj["project_id"]

            t0 = time.monotonic()
            _, scn_resp = _http_json(
                "POST",
                f"{base_url}/v1/projects/{pid}/scenarios",
                {"provider": "google"},
                headers=user_headers,
                timeout=SCENARIO_TIMEOUT_SEC,
            )
            scn_latency_s = round(time.monotonic() - t0, 3)
            _save_json(scn_file, scn_resp)

            _, usage = _http_json("GET", f"{base_url}/v1/admin/usage/projects/{pid}", headers=admin_headers)
            _save_json(usage_file, usage)
            _save_json(meta_file, {"scenario_latency_s": scn_latency_s})
            events = usage.get("events") or []
            u_stats = _summarize_events(events)

        if scn_latency_s > SCENARIO_TIMEOUT_SEC:
            raise RuntimeError(f"LATENCY CAP EXCEEDED on {cid}: {scn_latency_s}s > {SCENARIO_TIMEOUT_SEC}s")
        if u_stats["cost_usd"] > COST_CAP_USD:
            raise RuntimeError(f"COST CAP EXCEEDED on {cid}: ${u_stats['cost_usd']:.6f} > ${COST_CAP_USD:.2f}")

        scn = scn_resp["scenarios"][0]
        ad_spec = scn.get("ad_spec") or {}
        actual_tpl = str(ad_spec.get("template_id") or ad_spec.get("track_a_template_id") or "").strip() or None
        expected_tpl = spec["expected_template"]
        match_expected = (actual_tpl == expected_tpl) if expected_tpl is not None else None

        hook_narr, hook_caps = _extract_hook_content(scn, events)
        spoiler_hits = _check_spoilers(
            spec["product"]["name"],
            spec["giveaway_words"],
            ad_spec,
            hook_narr,
            hook_caps,
        )

        rec = {
            "case_id": cid,
            "project_id": pid,
            "scenario_id": scn["scenario_id"],
            "api_category": spec["product"]["category"],
            **(
                {
                    "requested_category": spec["requested_category"],
                    "category_mapped_reason": "Staging ProductCategory Literal['living','kitchen','stationery'] rejected requested category with HTTP 422",
                }
                if spec.get("requested_category")
                else {}
            ),
            "expected_template": expected_tpl,
            "actual_template": actual_tpl,
            "match_expected": match_expected,
            "a_genre_archetype": ad_spec.get("a_genre_archetype"),
            "hook_title": scn.get("hook_title"),
            "hook_narration_0_10s": hook_narr,
            "hook_captions_0_10s": hook_caps,
            "bridge_text": ad_spec.get("twist_callback_line"),
            "bridge_reason": ad_spec.get("bridge_reason"),
            "spoiler_hits": spoiler_hits,
            "critic_verdict": ad_spec.get("critic_verdict"),
            "scenario_calls": u_stats["calls"],
            "scenario_cost_usd": u_stats["cost_usd"],
            "scenario_latency_s": scn_latency_s,
            "scenario_api_latency_s": u_stats["api_latency_s"],
            "cached_tokens": u_stats["cached_tokens"],
            "rendered": False,
        }
        case_records[cid] = rec
        case_event_ids[cid] = {str(ev.get("event_id")) for ev in events if ev.get("event_id")}
        print(
            f"  pid={pid} sid={scn['scenario_id']} tpl={actual_tpl} (expected={expected_tpl}, match={match_expected}) "
            f"genre={rec['a_genre_archetype']} calls={u_stats['calls']} cost=${u_stats['cost_usd']:.5f} "
            f"wall={scn_latency_s}s cached={u_stats['cached_tokens']} spoilers={len(spoiler_hits)}"
        )

    # Case 8: Round 2 Dedup ("더 뽑기") on case2_wind_umbrella's project_id
    c2 = case_records["case2_wind_umbrella"]
    c2_pid = c2["project_id"]
    c2_sid = c2["scenario_id"]
    c2_event_ids = case_event_ids["case2_wind_umbrella"]
    c8_dir = out_dir / "case8_edge_round2_dedup"
    c8_dir.mkdir(parents=True, exist_ok=True)
    c8_scn_file = c8_dir / "scenario.json"
    c8_usage_file = c8_dir / "usage_scenario.json"
    c8_meta_file = c8_dir / "meta.json"
    if c8_scn_file.is_file() and c8_usage_file.is_file():
        print(f"\n[phase1 8/8] case8_edge_round2_dedup on project_id={c2_pid} (resuming from saved scenario.json)")
        scn8_resp = json.loads(c8_scn_file.read_text(encoding="utf-8"))
        usage8 = json.loads(c8_usage_file.read_text(encoding="utf-8"))
        all_r2_events = usage8.get("events") or []
        r2_delta_events = [ev for ev in all_r2_events if str(ev.get("event_id")) not in c2_event_ids]
        r2_stats = _summarize_events(r2_delta_events)
        if c8_meta_file.is_file():
            scn8_latency_s = float(json.loads(c8_meta_file.read_text(encoding="utf-8"))["scenario_latency_s"])
        else:
            scn8_latency_s = r2_stats["api_latency_s"]
    else:
        print(f"\n[phase1 8/8] case8_edge_round2_dedup on project_id={c2_pid} (Round 1 tpl={c2['actual_template']})")
        t0 = time.monotonic()
        _, scn8_resp = _http_json(
            "POST",
            f"{base_url}/v1/projects/{c2_pid}/scenarios",
            {"provider": "google"},
            headers=user_headers,
            timeout=SCENARIO_TIMEOUT_SEC,
        )
        scn8_latency_s = round(time.monotonic() - t0, 3)
        _save_json(c8_scn_file, scn8_resp)

        _, usage8 = _http_json("GET", f"{base_url}/v1/admin/usage/projects/{c2_pid}", headers=admin_headers)
        _save_json(c8_usage_file, usage8)
        _save_json(c8_meta_file, {"scenario_latency_s": scn8_latency_s})

        all_r2_events = usage8.get("events") or []
        r2_delta_events = [ev for ev in all_r2_events if str(ev.get("event_id")) not in c2_event_ids]
        r2_stats = _summarize_events(r2_delta_events)

    if scn8_latency_s > SCENARIO_TIMEOUT_SEC:
        raise RuntimeError(f"LATENCY CAP EXCEEDED on case8: {scn8_latency_s}s > {SCENARIO_TIMEOUT_SEC}s")
    if r2_stats["cost_usd"] > COST_CAP_USD:
        raise RuntimeError(f"COST CAP EXCEEDED on case8: ${r2_stats['cost_usd']:.6f} > ${COST_CAP_USD:.2f}")

    new_scns = [s for s in (scn8_resp.get("scenarios") or []) if s.get("scenario_id") != c2_sid]
    if not new_scns:
        raise RuntimeError("case8 Round 2 returned no new scenario distinct from Round 1")
    scn8 = new_scns[-1]
    ad8 = scn8.get("ad_spec") or {}
    actual_tpl8 = str(ad8.get("template_id") or ad8.get("track_a_template_id") or "").strip() or None
    round2_dedup_ok = (actual_tpl8 is not None) and (actual_tpl8 != c2["actual_template"])

    c2_spec = next(c for c in CASES if c["case_id"] == "case2_wind_umbrella")
    hook_narr8, hook_caps8 = _extract_hook_content(scn8, r2_delta_events)
    spoiler_hits8 = _check_spoilers(
        c2_spec["product"]["name"],
        c2_spec["giveaway_words"],
        ad8,
        hook_narr8,
        hook_caps8,
    )

    case_records["case8_edge_round2_dedup"] = {
        "case_id": "case8_edge_round2_dedup",
        "project_id": c2_pid,
        "scenario_id": scn8["scenario_id"],
        "expected_template": f"!={c2['actual_template']}",
        "actual_template": actual_tpl8,
        "match_expected": None,
        "round2_dedup_ok": round2_dedup_ok,
        "round1_template": c2["actual_template"],
        "a_genre_archetype": ad8.get("a_genre_archetype"),
        "hook_title": scn8.get("hook_title"),
        "hook_narration_0_10s": hook_narr8,
        "hook_captions_0_10s": hook_caps8,
        "bridge_text": ad8.get("twist_callback_line"),
        "bridge_reason": ad8.get("bridge_reason"),
        "spoiler_hits": spoiler_hits8,
        "critic_verdict": ad8.get("critic_verdict"),
        "scenario_calls": r2_stats["calls"],
        "scenario_cost_usd": r2_stats["cost_usd"],
        "scenario_latency_s": scn8_latency_s,
        "scenario_api_latency_s": r2_stats["api_latency_s"],
        "cached_tokens": r2_stats["cached_tokens"],
        "rendered": False,
    }
    print(
        f"  pid={c2_pid} r2_sid={scn8['scenario_id']} r2_tpl={actual_tpl8} (r1_tpl={c2['actual_template']}, "
        f"dedup_ok={round2_dedup_ok}) calls={r2_stats['calls']} cost=${r2_stats['cost_usd']:.5f} "
        f"wall={scn8_latency_s}s cached={r2_stats['cached_tokens']} spoilers={len(spoiler_hits8)}"
    )

    # Phase 2: Select 4 cases covering all 3 genres + no-offer edge case
    def _is_3d(rec: dict[str, Any]) -> bool:
        tid = str(rec.get("actual_template") or "")
        return tid.endswith("_3d") or str(rec.get("a_genre_archetype") or "") == "mock_documentary"

    def _is_ps2(rec: dict[str, Any]) -> bool:
        tid = str(rec.get("actual_template") or "")
        return "_ps2_" in tid or str(rec.get("a_genre_archetype") or "") == "ps2_absurd"

    slot_3d = "case2_wind_umbrella"
    if not _is_3d(case_records[slot_3d]):
        for alt in ("case1_domino", "case3_dam_silicone"):
            if _is_3d(case_records[alt]):
                slot_3d = alt
                break

    slot_ps2 = "case5_cafe_tumbler"
    if not _is_ps2(case_records[slot_ps2]):
        if _is_ps2(case_records["case4_subway_backpack"]):
            slot_ps2 = "case4_subway_backpack"

    render_targets = list(dict.fromkeys([slot_3d, slot_ps2, "case6_office_labeler", "case7_edge_minimal"]))
    print(f"\n[phase2] Render targets: {render_targets}")

    clip_bytes = clip_path.read_bytes()
    for cid in render_targets:
        rec = case_records[cid]
        baseline_ids = case_event_ids[cid] if cid == "case2_wind_umbrella" else set()
        r_info = _render_case(
            base_url=base_url,
            out_dir=out_dir,
            case_rec=rec,
            clip_bytes=clip_bytes,
            clip_dur=clip_dur,
            clip_w=clip_w,
            clip_h=clip_h,
            uid=uid,
            user_headers=user_headers,
            admin_headers=admin_headers,
            baseline_event_ids=baseline_ids,
        )
        rec.update(r_info)
        print(
            f"  [rendered {cid}] status={r_info['render_status']} dur={r_info['duration_sec']}s "
            f"res={r_info['resolution']} lufs={r_info['lufs']} tail_2s={r_info['tail_2s_db']}dB "
            f"cycle_cost=${r_info['total_cost_usd']:.5f} cycle_wall={r_info['total_latency_s']}s"
        )

    all_8 = list(case_records.values())
    scn_6_with_expected = [r for r in all_8 if r["expected_template"] is not None and r["case_id"] != "case8_edge_round2_dedup"]
    matches = sum(1 for r in scn_6_with_expected if r["match_expected"])
    unique_hits = sorted({r["actual_template"] for r in all_8 if r.get("actual_template")})
    unique_hits_7 = sorted(
        {r["actual_template"] for r in all_8 if r["case_id"] != "case8_edge_round2_dedup" and r.get("actual_template")}
    )

    spoiler_case_count = sum(1 for r in all_8 if len(r.get("spoiler_hits") or []) > 0)
    total_spoiler_tokens = sum(len(r.get("spoiler_hits") or []) for r in all_8)

    v_det_one_pass = sum(
        1
        for r in all_8
        if isinstance(r.get("critic_verdict"), dict)
        and r["critic_verdict"].get("passed") is True
        and int(r["critic_verdict"].get("revisions") or 0) == 0
    )

    rendered_recs = [r for r in all_8 if r.get("rendered")]
    avg_scn_cost = round(sum(r["scenario_cost_usd"] for r in all_8) / len(all_8), 6)
    avg_scn_lat = round(sum(r["scenario_latency_s"] for r in all_8) / len(all_8), 3)
    avg_full_cost = (
        round(sum(r["total_cost_usd"] for r in rendered_recs) / len(rendered_recs), 6)
        if rendered_recs
        else 0.0
    )
    lat_vals = [r["total_latency_s"] for r in rendered_recs if r.get("total_latency_s") is not None]
    avg_full_lat = round(sum(lat_vals) / len(lat_vals), 3) if lat_vals else 0.0

    total_suite_cost = 0.0
    for r in all_8:
        if r["case_id"] == "case8_edge_round2_dedup":
            if "case2_wind_umbrella" not in render_targets:
                total_suite_cost += r["scenario_cost_usd"]
        elif r.get("rendered"):
            total_suite_cost += float(r.get("project_cumulative_cost_usd") or r["total_cost_usd"])
        else:
            total_suite_cost += r["scenario_cost_usd"]
    total_suite_cost = round(total_suite_cost, 6)

    summary = {
        "staging_url": base_url,
        "generated_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "active_templates": active_ids,
        "render_targets": render_targets,
        "aggregates": {
            "active_templates_count": len(active_ids),
            "unique_templates_hit": f"{len(unique_hits)}/{len(active_ids)}",
            "unique_templates_hit_list": unique_hits,
            "unique_templates_hit_first7": f"{len(unique_hits_7)}/{len(active_ids)}",
            "expected_match_rate": f"{matches}/{len(scn_6_with_expected)} ({round(matches / len(scn_6_with_expected) * 100, 1)}%)",
            "expected_matches": matches,
            "expected_total": len(scn_6_with_expected),
            "round2_dedup_ok": case_records["case8_edge_round2_dedup"]["round2_dedup_ok"],
            "spoiler_count": spoiler_case_count,
            "total_spoiler_tokens": total_spoiler_tokens,
            "v_det_one_pass_rate": f"{v_det_one_pass}/{len(all_8)} ({round(v_det_one_pass / len(all_8) * 100, 1)}%)",
            "avg_scenario_cost_usd": avg_scn_cost,
            "avg_scenario_latency_s": avg_scn_lat,
            "avg_full_cycle_cost_usd": avg_full_cost,
            "avg_full_cycle_latency_s": avg_full_lat,
            "total_suite_cost_usd": total_suite_cost,
        },
        "cases": case_records,
    }
    _save_json(out_dir / "summary.json", summary)
    print("\n=== SUITE COMPLETE ===")
    print(json.dumps(_sanitize_obj(summary["aggregates"]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
