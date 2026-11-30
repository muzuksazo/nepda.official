"""NAPDA PRD v0.2 router: Google One Tap auth, projects, scenarios, uploads, quota, deliverables."""

from __future__ import annotations

import hashlib
import logging
import json
import os
import random
import re
import shutil
import subprocess
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

import httpx
from fastapi import APIRouter, BackgroundTasks, Body, Depends, Header, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from .auth import (
    SESSION_COOKIE_NAME,
    AuthenticatedUser,
    AuthenticationError,
    issue_session_token,
    verify_google_id_token,
    verify_session_token,
)
from .config import Settings
from .filming_guide_service import build_filming_guide
from .genai_provider import GenAIMediaProvider
from .media_delivery import MediaTokenError, resolve_media_url, verify_media_token
from .paddle_billing import (
    HttpxPaddleApiClient,
    PaddleApiClient,
    PaddleApiError,
    get_credit_packages,
    verify_paddle_webhook_signature,
)
from .pipeline import CampaignRequest, ProductionPipeline
from .product_enrichment import enrich_product_with_source_url
from .project_schemas import (
    AIDisclosureInfo,
    AuthMeResponse,
    AuthUserResponse,
    BillingConfigResponse,
    BillingOrderStatusResponse,
    CommunityCommentItem,
    CommunityCommentsResponse,
    CommunityLikeRequest,
    CommunityLikeResponse,
    CommunityVideoItem,
    CommunityVideosResponse,
    CreateCommunityCommentRequest,
    CompleteUploadsRequest,
    CompleteUploadsResponse,
    CreateCheckoutRequest,
    CreateCheckoutResponse,
    CreateFilmingGuideRequest,
    CreateHookRequest,
    CreateHookResponse,
    CreateProjectRequest,
    CreateRenderRequest,
    CreateRenderResponse,
    CreditPackageResponse,
    DeliverablesResponse,
    DeliverableThumbnail,
    DeliverableVideo,
    EstimateRequest,
    EstimateResponse,
    FilmingGuideResponse,
    FilmingGuideShot,
    GenerateScenariosRequest,
    GenerateScenariosResponse,
    GenerateStoryboardRequest,
    GoogleAuthRequest,
    GoogleAuthResponse,
    HookFiles,
    HookStatusResponse,
    HookType,
    HookTypeMeta,
    HookTypesResponse,
    RenderTimeEstimateResponse,
    OutputItem,
    OutputsResponse,
    PaddleWebhookAckResponse,
    ProductInfoRequest,
    ProductInfoResponse,
    ProductInput,
    ProjectDetailResponse,
    ProjectListResponse,
    ProjectSummary,
    PublishProjectRequest,
    PublishProjectResponse,
    QuotaStatus,
    ScenarioBeat,
    ScenarioItem,
    SelectScenarioResponse,
    StageCreditItem,
    StoryboardFrame,
    StoryboardResponse,
    UploadClipMetadata,
    UploadWarning,
    WalletResponse,
)
from .project_store import ProjectStore
from .render_wait import collect_render_waits, render_estimate
from .retention import is_project_expired, purge_project_data, sync_project_status_with_job
from .card_thumbnails import card_key_for, make_card_thumbnail, schedule_card_job
from .storage import StorageBackend
from .store import JobStore
from .thumbnail_service import (
    DEFAULT_THUMBNAIL_STYLE,
    THUMBNAIL_STYLES,
    generate_project_thumbnail,
    normalize_thumbnail_style,
)
from .track_a_templates import list_track_a_templates
from .tts_service import build_tts_provider
from .upload_service import validate_and_complete_uploads

from hookpipe import HookPipeline, is_worker_scenario  # backend/hookpipe: 훅 영상 + 본편 붙이기

GoogleTokenVerifier = Callable[[str, str], AuthenticatedUser]
ScenarioGenerator = Callable[[Dict[str, Any], List[str], str], List[Dict[str, Any]]]
StoryboardGenerator = Callable[[Dict[str, Any], Dict[str, Any], str], List[Dict[str, Any]]]

_TRACK_BY_TYPE = {
    "A": "A_bgrade_reversal",
    "B": "B_info_hook_offset",
    "C": "C_direct_proof",
}

HOOK_TYPE_CATALOG: List[HookTypeMeta] = [
    HookTypeMeta(
        type="A",
        name="제품과 무관한 훅 (A안)",
        track_archetype="A_bgrade_reversal",
        product_relation="제품과 직접 관련 없는 상황·장르로 시작",
        replacement_test="훅만 봐서는 제품을 유추할 수 없으며, 다른 제품 광고의 본편에도 그대로 연결할 수 있음",
        example_hook="어젯밤 밀실 금고에 보관된 흔적이 1초 만에 감쪽같이 사라졌습니다",
    ),
    HookTypeMeta(
        type="B",
        name="약하게 짐작할 수 있는 정보성 훅 (B안)",
        track_archetype="B_info_hook_offset",
        product_relation="자연·물리·생활 원리로 시작해 전환 장면에서 제품과 연결",
        replacement_test="보는 동안은 순수 정보처럼 보이다가, 광고를 다 본 뒤 '아 이런 원리 유사도였구나' 하고 이해되며 전환 장면만 바꾸면 다른 제품에도 이식 가능",
        example_hook="뇌도 심장도 없는데 6억 년 넘게 살아남은 바다의 원시 생명체는 구멍으로 모든 걸 빨아들입니다",
    ),
    HookTypeMeta(
        type="C",
        name="직관적 해결/불편 직격 훅 (C안)",
        track_archetype="C_direct_proof",
        product_relation="타깃이 겪는 불편과 제품 핵심 장점을 첫 컷부터 직결",
        replacement_test="첫 3초 훅만 봐도 어떤 제품/카테고리 광고인지 바로 유추되며 다른 제품 광고로 옮겨 붙이기 어려움",
        example_hook="행주로 닦아도 물자국만 번지고 금방 찝찝해지죠",
    ),
]


def _api_error(
    status_code: int,
    code: str,
    message: str,
    details: Optional[Dict[str, Any]] = None,
) -> HTTPException:
    return HTTPException(
        status_code=status_code,
        detail={"error": {"code": code, "message": message, "details": details or {}}},
    )


def _product_to_facts_md(product: Dict[str, Any]) -> str:
    lines = [
        f"# Product Facts — {product.get('name', 'Product')}",
        f"- Category: {product.get('category', 'living')}",
    ]
    if product.get("price_or_offer"):
        lines.append(f"- Offer: {product['price_or_offer']}")
    if product.get("target_audience"):
        lines.append(f"- Target Audience: {product['target_audience']}")
    lines.append("")
    facts = [str(f).strip() for f in (product.get("verified_facts") or []) if str(f).strip()]
    if not facts:
        facts = [f"{product.get('name', '제품')} 실물 시연 기반"]
    for idx, fact in enumerate(facts, start=1):
        lines.append(f"- [F{idx:02d}] [VERIFIED] {fact}")
    return "\n".join(lines) + "\n"


def _probe_local_video(local_path: str) -> Tuple[float, int, int]:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height",
            "-of",
            "json",
            local_path,
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {proc.stderr}")
    raw = json.loads(proc.stdout or "{}")
    dur = float((raw.get("format") or {}).get("duration") or 0.0)
    vs = next((s for s in (raw.get("streams") or []) if s.get("codec_type") == "video"), {})
    return dur, int(vs.get("width") or 0), int(vs.get("height") or 0)


def _recommended_framing(w: int, h: int) -> str:
    if w <= 0 or h <= 0:
        return "full-bleed"
    ratio = w / h
    if ratio < 0.72:
        return "full-bleed"
    if ratio <= 0.92:
        return "smart-crop"
    return "blur-bleed"


def _build_default_ad_spec(
    project: Dict[str, Any],
    hook_type: str,
    *,
    source_video: str,
    source_duration: float,
    voice_id: str,
) -> Dict[str, Any]:
    product = project["product"]
    facts = product.get("verified_facts") or ["실물 시연 제품"]
    track = _TRACK_BY_TYPE.get(hook_type, "C_direct_proof")
    pid = project["project_id"]
    first_fact = facts[0][:18]
    safe_dur = max(5.0, float(source_duration or 5.0))
    hook_dur = 9.0
    h1_dur = min(4.5, safe_dur)
    h2_dur = hook_dur - h1_dur
    h2_start = max(0.0, round(safe_dur - h2_dur, 3))
    p1_dur = min(3.5, safe_dur)
    p2_dur = 7.0 - p1_dur
    p2_start = max(0.0, round(safe_dur - p2_dur, 3))
    timeline = [
        {
            "id": f"{hook_type}_hook_01",
            "type": "source",
            "src_start": 0.0,
            "src_end": round(h1_dur, 3),
            "framing": "full-bleed",
            "audio_owner": "mute",
        },
        {
            "id": f"{hook_type}_hook_02",
            "type": "source",
            "src_start": h2_start,
            "src_end": round(h2_start + h2_dur, 3),
            "framing": "full-bleed",
            "audio_owner": "mute",
        },
        {"id": "twist_pause", "type": "silence_gap", "duration": 0.25, "audio_owner": "silence"},
        {
            "id": f"{hook_type}_payoff_01",
            "type": "source",
            "src_start": 0.0,
            "src_end": round(p1_dur, 3),
            "framing": "full-bleed",
            "audio_owner": "mute",
            "fact_ids": ["F01"],
        },
        {
            "id": f"{hook_type}_payoff_02",
            "type": "source",
            "src_start": p2_start,
            "src_end": round(p2_start + p2_dur, 3),
            "framing": "full-bleed",
            "audio_owner": "mute",
            "fact_ids": ["F01"],
        },
    ]
    if hook_type == "A":
        cap1 = "흔적 없이 사라진 미스터리"
        genre_extra: Dict[str, Any] = {
            "a_genre_archetype": "absurd_skit",
            "product_taboo_keywords": [product["name"].split()[0]],
        }
    elif hook_type == "B":
        cap1 = "6억 년 살아남은 구조의 원리"
        genre_extra = {"hook_similarity_score": 0.45}
    else:
        cap1 = f"{product['name']} 실물 확인"
        genre_extra = {}

    return {
        "project_id": f"{pid}-{hook_type}",
        "output_stem": f"napda_{pid}_{hook_type}",
        "title": f"{product['name']} ({hook_type}안)",
        "mode": "narrative_master",
        "track_archetype": track,
        **genre_extra,
        "hook_window_sec": hook_dur,
        "framing_mode": "full-bleed",
        "disclosure": "ai_assisted",
        "source_video": source_video,
        "source_duration": max(source_duration, safe_dur),
        "allow_static_intro": True,
        "vo_audio": f"audio/vo_{voice_id}.wav",
        "usps": [{"title": first_fact, "fact_ids": ["F01"]}],
        "timeline": timeline,
        "captions": [
            {"start": 0.0, "end": 4.4, "text": cap1},
            {"start": 4.5, "end": 8.9, "text": "아무도 몰랐던 구조"},
            {"start": 9.3, "end": 16.0, "text": first_fact, "is_cta": True},
        ],
        "cta": {"type": "comment_engagement", "copy": "어떠신가요?", "fact_ids": ["F01"]},
    }


def _load_track_a_manifest_entries(
    settings: Settings,
    *,
    enabled_only: bool = True,
    template_storage: Optional[StorageBackend] = None,
) -> List[Dict[str, Any]]:
    """Load validated Track A visual template metadata entries from the persistent template store."""
    return list_track_a_templates(
        settings,
        enabled_only=enabled_only,
        include_path=True,
        template_storage=template_storage,
    )


def _select_track_a_template(
    manifest_entries: List[Dict[str, Any]],
    project: Optional[Dict[str, Any]] = None,
    *,
    requested_template_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Select a Track A template by explicit ID, product-keyword affinity, and stable project_id hash."""
    if not manifest_entries:
        return None

    req_id = str(requested_template_id or "").strip()
    if req_id:
        for entry in manifest_entries:
            if str(entry.get("id") or "").strip() == req_id:
                return entry

    proj = project or {}
    product = proj.get("product") if isinstance(proj.get("product"), dict) else {}
    name_text = str(product.get("name") or "").lower()
    facts_text = " ".join(str(f) for f in (product.get("verified_facts") or []))
    corpus = " ".join(
        str(part or "")
        for part in (
            product.get("name"),
            product.get("category"),
            product.get("one_liner"),
            product.get("target_audience"),
            facts_text,
        )
    ).lower()

    scores: List[int] = []
    for entry in manifest_entries:
        score = 0
        raw_tags = entry.get("tags") or []
        seen_tags: set[str] = set()
        for raw_tag in raw_tags:
            tag = str(raw_tag or "").strip().lower()
            if len(tag) < 2 or tag in seen_tags:
                continue
            seen_tags.add(tag)
            is_ascii = tag.isascii() and tag.replace("_", "").replace("-", "").isalnum()
            if is_ascii:
                pattern = rf"(?<![a-z0-9]){re.escape(tag)}(?![a-z0-9])"
                in_name = bool(re.search(pattern, name_text))
                in_corpus = in_name or bool(re.search(pattern, corpus))
            else:
                in_name = tag in name_text
                in_corpus = in_name or (tag in corpus)
            if in_name:
                score += 2
            elif in_corpus:
                score += 1
        scores.append(score)

    max_score = max(scores) if scores else 0
    if max_score > 0:
        pool = [entry for entry, sc in zip(manifest_entries, scores) if sc == max_score]
    else:
        pool = list(manifest_entries)

    pending = proj.get("pending_scenarios") or []
    used_ids = {
        str((s.get("ad_spec") or {}).get("track_a_template_id") or "").strip()
        for s in pending
        if isinstance(s, dict)
    }
    used_ids.discard("")
    if used_ids:
        fresh_pool = [e for e in pool if str(e.get("id") or "").strip() not in used_ids]
        if fresh_pool:
            pool = fresh_pool
        elif max_score == 0:
            fresh_all = [e for e in manifest_entries if str(e.get("id") or "").strip() not in used_ids]
            if fresh_all:
                pool = fresh_all

    seed_base = str(proj.get("project_id") or product.get("name") or "napda")
    seed_str = f"{seed_base}:{len(pending)}" if pending else seed_base
    digest = hashlib.sha256(seed_str.encode("utf-8")).hexdigest()
    idx = int(digest[:8], 16) % len(pool)
    return pool[idx]


def _unescape_newlines(text: Any) -> str:
    """Normalize double-escaped JSON newlines (`\\n`) into real newlines."""
    return str(text or "").replace("\\n", "\n")


def _clean_caption_display(text: Any) -> str:
    """Flatten caption newlines and strip emphasis markers for UI cards."""
    cleaned = _unescape_newlines(text).replace("\r", "")
    cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\n+", " ", cleaned)
    return re.sub(r"[ \t]{2,}", " ", cleaned).strip()


_INTERNAL_ID_TOKEN_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
_INTERNAL_ID_PREFIX_RE = re.compile(
    r"^(?:seg|beat|cut|shot|hook|payoff|clip|gap|tpl|scene|frame|twist|intro|outro)\d*$",
    re.IGNORECASE,
)


def _is_internal_id(text: Any) -> bool:
    s = str(text or "").strip()
    if not s:
        return True
    if _INTERNAL_ID_TOKEN_RE.fullmatch(s) and ("_" in s or bool(_INTERNAL_ID_PREFIX_RE.fullmatch(s))):
        return True
    return False


def _segment_duration_sec(seg: Dict[str, Any]) -> float:
    if seg.get("duration") is not None:
        try:
            d = float(seg["duration"])
            if d > 0:
                return round(d, 2)
        except (TypeError, ValueError):
            pass
    if seg.get("src_start") is not None and seg.get("src_end") is not None:
        try:
            spd = float(seg.get("speed") or 1.0)
            d = (float(seg["src_end"]) - float(seg["src_start"])) / max(spd, 0.01)
            if d > 0:
                return round(d, 2)
        except (TypeError, ValueError):
            pass
    return 0.25 if seg.get("type") == "silence_gap" else 5.0


def _safe_beat_caption(beat: Dict[str, Any]) -> str:
    for field in ("caption", "narration", "visual"):
        cleaned = _clean_caption_display(beat.get(field) or "")
        if cleaned and not _is_internal_id(cleaned):
            return cleaned
    return ""


def _build_beats_from_spec(
    spec: Dict[str, Any],
    *,
    product_name: str = "제품",
) -> List[Dict[str, Any]]:
    """Build user-facing scenario beats without leaking raw segment IDs or misaligning silence_gap captions."""
    raw_caps = [c for c in (spec.get("captions") or []) if isinstance(c, dict)]
    for c in raw_caps:
        if "text" in c:
            c["text"] = _unescape_newlines(c.get("text"))
    tl = [seg for seg in (spec.get("timeline") or []) if isinstance(seg, dict)]
    if not tl:
        return []

    durations = [_segment_duration_sec(seg) for seg in tl]
    windows: List[Tuple[float, float]] = []
    cursor = 0.0
    for d in durations:
        windows.append((cursor, cursor + d))
        cursor += d

    non_silence_indices = [i for i, seg in enumerate(tl) if seg.get("type") != "silence_gap"]
    gap_idx = next((i for i, seg in enumerate(tl) if seg.get("type") == "silence_gap"), None)

    cap_texts_by_idx: Dict[int, List[str]] = {i: [] for i in non_silence_indices}
    if raw_caps and non_silence_indices:
        if len(raw_caps) == len(non_silence_indices):
            for seg_i, cap in zip(non_silence_indices, raw_caps):
                txt = str(cap.get("text") or "").strip()
                if txt:
                    cap_texts_by_idx[seg_i].append(txt)
        elif all(cap.get("start") is not None and cap.get("end") is not None for cap in raw_caps):
            for cap in raw_caps:
                txt = str(cap.get("text") or "").strip()
                if not txt:
                    continue
                try:
                    c_start = float(cap["start"])
                    c_end = float(cap["end"])
                except (TypeError, ValueError):
                    continue
                mid = (c_start + c_end) / 2.0
                target_i = next(
                    (i for i in non_silence_indices if windows[i][0] <= mid <= windows[i][1]),
                    None,
                )
                if target_i is None:
                    target_i = min(
                        non_silence_indices,
                        key=lambda i: min(abs(mid - windows[i][0]), abs(mid - windows[i][1])),
                    )
                cap_texts_by_idx[target_i].append(txt)
        else:
            for k, seg_i in enumerate(non_silence_indices):
                if k < len(raw_caps):
                    txt = str(raw_caps[k].get("text") or "").strip()
                    if txt:
                        cap_texts_by_idx[seg_i].append(txt)

    clean_product = str(product_name or "제품").strip() or "제품"
    beats: List[Dict[str, Any]] = []
    for i, seg in enumerate(tl):
        role = str(seg.get("type") or "beat")
        dur = durations[i]
        cap_text = "\n".join(cap_texts_by_idx.get(i, [])) if role != "silence_gap" else ""
        is_post_gap = gap_idx is not None and i > gap_idx

        if role == "silence_gap":
            visual = "반전 전환 구간"
        else:
            visual = ""
            for cand_field in ("flow_ref_prompt", "visual", "description", "scene"):
                cand_val = _clean_caption_display(seg.get(cand_field) or "")
                if cand_val and not _is_internal_id(cand_val):
                    visual = cand_val
                    break
            if not visual and cap_text:
                visual = _clean_caption_display(cap_text)
            if not visual:
                visual = (
                    f"{clean_product} 실물 시연 장면"
                    if (role == "source" or is_post_gap)
                    else "오프닝 훅 장면"
                )

        beats.append(
            {
                "order": i + 1,
                "role": role,
                "duration_sec": dur,
                "visual": visual,
                "narration": cap_text,
                "caption": cap_text,
            }
        )
    return beats


def _resolve_ab_request(
    settings: Settings,
    body: GenerateScenariosRequest,
    *,
    user_id: str,
    project_id: str,
) -> Tuple[str, Dict[str, Any]]:
    """Resolve per-request LLM provider & model override (explicit request > AB_CLAUDE_RATIO > settings default)."""
    explicit_provider: Optional[str] = body.provider if "provider" in body.model_fields_set else None
    explicit_model: Optional[str] = (body.model or "").strip() or None
    use_templates: Optional[bool] = body.use_templates
    if explicit_model and not explicit_provider:
        explicit_provider = "google" if explicit_model.lower().startswith("gemini") else "anthropic"
    if explicit_provider or explicit_model:
        chosen = explicit_provider or body.provider
        return chosen, {
            "provider": explicit_provider,
            "model": explicit_model,
            "use_templates": use_templates,
            "explicit": True,
            "source": "request",
        }
    if settings.ab_claude_ratio is not None:
        digest = hashlib.sha256(f"{settings.ab_salt}:{user_id}:{project_id}".encode("utf-8")).hexdigest()
        bucket = int(digest[:8], 16) / 0xFFFFFFFF
        ratio = max(0.0, min(1.0, float(settings.ab_claude_ratio)))
        chosen = "anthropic" if bucket < ratio else "google"
        return chosen, {
            "provider": chosen,
            "model": None,
            "use_templates": use_templates,
            "explicit": True,
            "source": "ab_ratio",
        }
    return body.provider, {
        "provider": None,
        "model": None,
        "use_templates": use_templates,
        "explicit": False,
        "source": "default",
    }


def _default_scenario_generator(
    settings: Settings,
    *,
    template_storage: Optional[StorageBackend] = None,
) -> ScenarioGenerator:
    def _generate(project: Dict[str, Any], hook_types: List[str], provider: str) -> List[Dict[str, Any]]:
        product = project["product"]
        facts_md = _product_to_facts_md(product)
        manifest_entries = _load_track_a_manifest_entries(settings, template_storage=template_storage)
        tpl_entry = _select_track_a_template(manifest_entries, project)
        model_override = str((project.get("_ab_override") or {}).get("model") or "").strip() or None
        scenarios: List[Dict[str, Any]] = []
        with httpx.Client(timeout=60.0) as client:
            for ht in hook_types:
                track = _TRACK_BY_TYPE[ht]
                try:
                    name_tokens = [
                        tok.strip()
                        for tok in re.split(r"[\s,./()\-]+", str(product.get("name") or ""))
                        if len(tok.strip()) >= 2
                    ]
                    forbidden_clause = (
                        f" Strictly forbid these words before silence_gap: {', '.join(name_tokens)}."
                        if name_tokens
                        else ""
                    )
                    if ht == "A" and tpl_entry:
                        tpl_dur = float(tpl_entry.get("duration_sec") or 9.88)
                        tpl_summary = str(tpl_entry.get("visual_summary") or "").strip()
                        extra_notes = (
                            f"Narrative Track A (16-18s total): {tpl_dur:.2f}s hook_window_sec pre-prepared "
                            f"3D physics template opener ({tpl_summary}) "
                            "-> 0.25s silence_gap twist -> 6.5-7.0s product payoff from source cuts "
                            "(payoff <= 45% of total runtime). "
                            "Never mention product or category words before silence_gap."
                            f"{forbidden_clause}"
                        )
                    elif ht == "A":
                        extra_notes = (
                            "Narrative Track A (16-18s total): 9.0s hook_window_sec pre-prepared visual template opener "
                            "-> 0.25s silence_gap twist -> 6.5-7.0s product payoff from source cuts (payoff <= 45% of total runtime). "
                            "Never mention product or category words before silence_gap."
                            f"{forbidden_clause}"
                        )
                    else:
                        extra_notes = ""
                    resp = client.post(
                        f"{settings.planner_base_url.rstrip('/')}/v1/plan",
                        json={
                            "provider": provider,
                            **({"modelId": model_override} if model_override else {}),
                            "request": {
                                "projectId": f"{project['project_id']}-{ht}",
                                "productFacts": facts_md,
                                "sourceVideo": "source/pending_upload.mp4",
                                "sourceDuration": 15.0,
                                "trackArchetype": track,
                                "visualStyle": "blender_3d_cutaway" if ht == "B" else "blender_clay_diorama",
                                **({"extraNotes": extra_notes} if extra_notes else {}),
                            },
                        },
                    )
                    resp.raise_for_status()
                except Exception as exc:
                    raise _api_error(
                        status.HTTP_502_BAD_GATEWAY,
                        "PLANNER_UNAVAILABLE",
                        f"기획 서버({settings.planner_base_url}) 응답에 실패했습니다: {exc}",
                    ) from exc

                data = resp.json()
                spec = data.get("spec") or {}
                if ht == "A" and tpl_entry:
                    spec["track_a_template_id"] = str(tpl_entry.get("id") or "")
                    spec["a_genre_archetype"] = str(tpl_entry.get("a_genre_archetype") or "mock_documentary")
                beats = _build_beats_from_spec(spec, product_name=str(product.get("name") or "제품"))
                meta = next(m for m in HOOK_TYPE_CATALOG if m.type == ht)
                scenarios.append(
                    {
                        "scenario_id": f"scn_{ht}_{uuid.uuid4().hex[:6]}",
                        "type": ht,
                        "hook_title": spec.get("title") or f"{product['name']} {ht}안",
                        "hook_duration_sec": float(spec.get("hook_window_sec") or 9.0),
                        "body_duration_sec": 15.0,
                        "replacement_test_note": meta.replacement_test,
                        "beats": beats,
                        "storyboard_frames": [],
                        "ad_spec": spec,
                    }
                )
        return scenarios

    return _generate


def _is_pause_or_empty_beat(beat: Dict[str, Any]) -> bool:
    """Return True for silence/pattern-interrupt/sub-1s/empty-visual beats that must never hit image gen."""
    role = str(beat.get("role") or "").strip()
    if role.lower() == "silence_gap" or role in {"silence_gap", "패턴 인터럽트"}:
        return True
    if beat.get("duration_sec") is not None:
        try:
            if float(beat.get("duration_sec") or 0.0) < 1.0:
                return True
        except (TypeError, ValueError):
            pass
    visual = str(beat.get("visual") or "").strip()
    if visual in {"", "정지"}:
        return True
    return False


# C(제품 직접 훅) 콘티: 콘티 스틸컷이 그대로 훅 클립의 첫 화면이 되므로(hookpipe), 실사 한 장으로 그린다
_C_STORYBOARD_STYLE = (
    "Photorealistic vertical 9:16 photo taken with a smartphone: real materials, natural daylight, soft shadows. "
    "One single continuous full-frame image that fills the whole frame: no panels, no split screen, no collage, "
    "no borders. Zero readable text, no subtitles, no watermarks, no logos."
)


def _c_storyboard_layout(settings: Settings, beat: Dict[str, Any]) -> Optional[Path]:
    """C 작업자가 장면에 붙인 구도 참고 이미지(Blender 블록아웃, `first_frame_ref`)의 위치. 없거나 못 찾으면 None."""
    ref = str(beat.get("first_frame_ref") or "").strip()
    if not ref:
        return None
    try:
        from hookpipe.render import resolve_layout_reference

        return resolve_layout_reference(ref, settings, None)
    except Exception:
        return None


def _default_storyboard_generator(
    settings: Settings,
    storage: StorageBackend,
    *,
    project_store: Optional[ProjectStore] = None,
    template_storage: Optional[StorageBackend] = None,
) -> StoryboardGenerator:
    def _extract_track_a_storyboard(
        project: Dict[str, Any], scenario: Dict[str, Any]
    ) -> Optional[List[Dict[str, Any]]]:
        ad_spec = scenario.get("ad_spec") or {}
        tpl_id = str(ad_spec.get("template_id") or ad_spec.get("track_a_template_id") or "").strip()
        has_prebuilt_clip = any(
            isinstance(b, dict) and bool(str(b.get("prebuilt_clip") or "").strip())
            for b in (scenario.get("beats") or [])
        )
        if not tpl_id and not has_prebuilt_clip and str(ad_spec.get("source") or "").strip().lower() != "template":
            return None
        enabled_entries = list_track_a_templates(
            settings,
            enabled_only=True,
            include_path=True,
            template_storage=template_storage,
        )
        tpl_entry = (
            _select_track_a_template(enabled_entries, project, requested_template_id=tpl_id)
            if tpl_id and any(str(e.get("id") or "").strip() == tpl_id for e in enabled_entries)
            else None
        )
        if tpl_entry is None:
            all_entries = (
                list_track_a_templates(
                    settings,
                    enabled_only=False,
                    include_path=True,
                    template_storage=template_storage,
                )
                if tpl_id or not enabled_entries
                else enabled_entries
            )
            tpl_entry = (
                _select_track_a_template(all_entries, project, requested_template_id=tpl_id)
                if tpl_id
                else _select_track_a_template(enabled_entries or all_entries, project)
            )
        if not tpl_entry:
            return None
        tpl_path = Path(str(tpl_entry.get("path") or ""))
        if not tpl_path.is_file():
            return None

        tpl_dur = float(tpl_entry.get("duration_sec") or 9.8)
        try:
            probe = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=nw=1:nk=1",
                    str(tpl_path),
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            probed_dur = float((probe.stdout or "").strip() or "0")
            if probed_dur > 0.5:
                tpl_dur = probed_dur
        except Exception:
            pass

        out_dir = (
            Path(settings.work_root).resolve()
            / project["project_id"]
            / "storyboards"
            / scenario["scenario_id"]
        )
        out_dir.mkdir(parents=True, exist_ok=True)

        all_beats = [b for b in (scenario.get("beats") or []) if isinstance(b, dict)]
        gap_idx = next(
            (
                i
                for i, b in enumerate(all_beats)
                if _is_pause_or_empty_beat(b)
            ),
            None,
        )
        if gap_idx is not None:
            pre_gap_beats = all_beats[:gap_idx]
        else:
            pre_gap_beats = [
                b
                for b in all_beats
                if str(b.get("role") or "").lower() not in {"silence_gap", "source", "payoff", "cta"}
                and not _is_pause_or_empty_beat(b)
            ]
        raw_pre_caps: List[str] = []
        for b in pre_gap_beats:
            cues_list = b.get("caption_cues")
            if isinstance(cues_list, list) and any(str(c or "").strip() for c in cues_list):
                for c in cues_list:
                    cleaned = _clean_caption_display(c)
                    if cleaned and not _is_internal_id(cleaned):
                        raw_pre_caps.append(cleaned)
            else:
                cap = _safe_beat_caption(b)
                if cap:
                    raw_pre_caps.append(cap)
        default_hook_caps = [
            _clean_caption_display(x) for x in (tpl_entry.get("default_hook_captions") or []) if str(x).strip()
        ]
        cut_captions: List[str] = []
        for idx in range(4):
            if idx < len(raw_pre_caps) and raw_pre_caps[idx]:
                cut_captions.append(raw_pre_caps[idx])
            elif idx < len(default_hook_caps) and default_hook_caps[idx]:
                cut_captions.append(default_hook_caps[idx])
            elif idx == 3:
                cut_captions.append("반전 직전 임팩트 · 실제 제품 효과 공개")
            else:
                cut_captions.append(f"3D 물리 훅 장면 {idx + 1}")

        frames: List[Dict[str, Any]] = []
        ratios = (0.12, 0.38, 0.66, 0.90)
        for idx, ratio in enumerate(ratios, start=1):
            ts = round(max(0.1, min(tpl_dur - 0.15, tpl_dur * ratio)), 2)
            img_path = out_dir / f"frame_{idx:02d}.png"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    f"{ts:.2f}",
                    "-i",
                    str(tpl_path),
                    "-frames:v",
                    "1",
                    "-vf",
                    "scale=540:675:force_original_aspect_ratio=increase,crop=540:675",
                    str(img_path),
                ],
                capture_output=True,
                check=True,
            )
            obj_key = (
                f"projects/{project['project_id']}/storyboards/"
                f"{scenario['scenario_id']}/frame_{idx:02d}.png"
            )
            storage.upload_file(img_path, obj_key)
            url = resolve_media_url(obj_key, storage=storage, settings=settings) or obj_key
            frames.append(
                {
                    "beat_order": idx,
                    "image_url": url,
                    "caption": cut_captions[idx - 1],
                    "object_key": obj_key,
                }
            )
        return frames

    def _generate(
        project: Dict[str, Any], scenario: Dict[str, Any], visual_style: str
    ) -> List[Dict[str, Any]]:
        if str(scenario.get("type") or "").upper() == "A":
            track_a_frames = _extract_track_a_storyboard(project, scenario)
            if track_a_frames:
                return track_a_frames

        provider = GenAIMediaProvider(settings)
        out_dir = (
            Path(settings.work_root).resolve()
            / project["project_id"]
            / "storyboards"
            / scenario["scenario_id"]
        )
        frames: List[Dict[str, Any]] = []
        hook_beats = [
            b
            for b in (scenario.get("beats") or [])
            if isinstance(b, dict) and not _is_pause_or_empty_beat(b)
        ][:3]
        for beat in hook_beats:
            order = int(beat.get("order") or len(frames) + 1)
            img_path = out_dir / f"frame_{order:02d}.png"
            obj_key = (
                f"projects/{project['project_id']}/storyboards/"
                f"{scenario['scenario_id']}/frame_{order:02d}.png"
            )
            layout: Optional[Path] = None
            if str(scenario.get("type") or "").upper() == "C":
                # C: 요청 화풍(클레이 등)과 무관하게 실사 한 장. 블록아웃을 고른 장면은 그 구도로 그린다
                prompt = f"{beat.get('visual', 'A product on a desk')}. {_C_STORYBOARD_STYLE}"
                layout = _c_storyboard_layout(settings, beat)
                if layout is not None:
                    refine = str(beat.get("first_frame_prompt") or "").strip()
                    prompt = (
                        "Use the attached rough gray-box 3D blockout only as the layout: keep exactly its camera angle, "
                        f"framing and positions of objects. {refine} Scene: {prompt}"
                    )
            else:
                prompt = (
                    f"{beat.get('visual', 'Clean storyboard scene')}. "
                    f"Style: {visual_style}. Zero readable text, no subtitles, no watermarks."
                )
            if layout is not None:
                res = provider.generate_reference_image(
                    prompt, img_path, skip_existing=True, aspect_ratio="9:16", anchor_paths=[layout]
                )
            else:
                res = provider.generate_reference_image(prompt, img_path, skip_existing=True)
            if project_store is not None:
                from .usage_telemetry import record_usage_safe

                record_usage_safe(
                    project_store,
                    settings,
                    project_id=project.get("project_id"),
                    user_id=project.get("user_id"),
                    hook_type=scenario.get("type"),
                    stage="storyboard",
                    step_name=f"frame_{order:02d}",
                    provider="google",
                    model=settings.image_model,
                    media_unit="image",
                    media_qty=1.0,
                    cache_hit=bool(getattr(res, "skipped", False)),
                    latency_ms=int(float(getattr(res, "elapsed_sec", 0.0) or 0.0) * 1000),
                    metadata={"prompt": prompt[:500], "object_key": obj_key},
                )
            storage.upload_file(img_path, obj_key)
            url = resolve_media_url(obj_key, storage=storage, settings=settings) or obj_key
            frames.append(
                {
                    "beat_order": order,
                    "image_url": url,
                    "caption": _safe_beat_caption(beat),
                    "object_key": obj_key,
                }
            )
        return frames

    return _generate


def _selfhosted_storyboard_generator(settings: Settings, storage: StorageBackend, fallback: Any, media: Any = None):
    """HOOK_MEDIA_ENGINE=selfhosted: 장면마다 FLUX 스틸컷(장면 1을 참고 컷으로) + 영상용 움직임 묘사.

    A 유형은 미리 만든 템플릿 콘티(fallback)를 그대로 쓴다. 저장소 키·움직임 묘사를 프레임에 함께 저장해
    영상 단계(/renders)가 그대로 첫 프레임으로 쓴다. 돌려준 직후 MiniMax 를 미리 켠다 (콘티 확인 화면 동안 모델 적재).
    """

    def _generate(project: Dict[str, Any], scenario: Dict[str, Any], visual_style: str) -> List[Dict[str, Any]]:
        if str(scenario.get("type") or "").upper() == "A":
            return fallback(project, scenario, visual_style)
        from hookpipe.selfhosted import SelfHostedMedia

        engine = media or SelfHostedMedia(settings)
        made = engine.storyboard(scenario, project.get("product") or {})
        beats = {int(b.get("order") or 0): b for b in scenario.get("beats") or []}
        frames: List[Dict[str, Any]] = []
        for item in made:
            order = int(item["beat_order"])
            obj_key = f"projects/{project['project_id']}/storyboards/{scenario['scenario_id']}/frame_{order:02d}.png"
            local = (Path(settings.work_root).resolve() / project["project_id"] / "storyboards"
                     / scenario["scenario_id"] / f"frame_{order:02d}.png")
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(item["png"])
            storage.upload_file(local, obj_key)
            frames.append({
                "beat_order": order,
                "image_url": resolve_media_url(obj_key, storage=storage, settings=settings) or obj_key,
                "caption": _safe_beat_caption(beats.get(order) or {}),
                "object_key": obj_key,
                "motion_prompt": item.get("motion_prompt") or "",
            })
        engine.warm_clips(1)  # 비용: 1대만 미리 켠다 (나머지는 렌더 때 켠다)
        return frames

    return _generate


class CancelRenderRequest(BaseModel):
    job_id: Optional[str] = None


def build_projects_router(
    settings: Settings,
    project_store: ProjectStore,
    job_store: JobStore,
    storage: StorageBackend,
    pipeline: ProductionPipeline,
    executor: ThreadPoolExecutor,
    *,
    template_storage: Optional[StorageBackend] = None,
    google_token_verifier: Optional[GoogleTokenVerifier] = None,
    scenario_generator: Optional[ScenarioGenerator] = None,
    storyboard_generator: Optional[StoryboardGenerator] = None,
    hook_pipeline: Optional[HookPipeline] = None,
    paddle_client: Optional[PaddleApiClient] = None,
) -> APIRouter:
    """Build `/v1/auth/*`, `/v1/billing/*`, `/v1/hook-types`, and `/v1/projects/*` routes."""
    router = APIRouter()
    hooks = hook_pipeline or HookPipeline(
        settings, project_store, job_store, storage, template_storage=template_storage
    )
    verify_google = google_token_verifier or verify_google_id_token
    gen_scenarios = scenario_generator or _default_scenario_generator(
        settings, template_storage=template_storage
    )
    if storyboard_generator is not None:
        gen_storyboard = storyboard_generator
    elif getattr(settings, "hook_media_engine", "gemini") == "selfhosted":
        gen_storyboard = _selfhosted_storyboard_generator(
            settings,
            storage,
            _default_storyboard_generator(
                settings,
                storage,
                project_store=project_store,
                template_storage=template_storage,
            ),
        )
    else:
        gen_storyboard = _default_storyboard_generator(
            settings,
            storage,
            project_store=project_store,
            template_storage=template_storage,
        )
    paddle = paddle_client or HttpxPaddleApiClient(settings)
    env_internal_emails = {
        e.strip().lower() for e in (settings.internal_test_emails or "").split(",") if e.strip()
    }

    def _is_internal_email(email: Optional[str]) -> bool:
        norm = str(email or "").strip().lower()
        if not norm:
            return False
        if norm in env_internal_emails:
            return True
        return project_store.is_internal_email(norm)

    def _is_internal_user(user: AuthenticatedUser) -> bool:
        return _is_internal_email(user.email)

    def _quota(user_id: str, *, email: Optional[str] = None) -> QuotaStatus:
        now = datetime.now(timezone.utc)
        used = project_store.count_user_renders_today(user_id, now=now)
        resets = (now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(days=1)).isoformat()
        if _is_internal_email(email):
            return QuotaStatus(
                daily_limit=9999,
                used_today=used,
                remaining_today=9999,
                resets_at=resets,
            )
        limit = max(1, int(settings.daily_render_limit))
        return QuotaStatus(
            daily_limit=limit,
            used_today=used,
            remaining_today=max(0, limit - used),
            resets_at=resets,
        )

    ensured_users: Set[str] = set()

    def require_user(
        request: Request,
        authorization: Optional[str] = Header(default=None),
    ) -> AuthenticatedUser:
        token: Optional[str] = None
        if authorization and authorization.startswith("Bearer "):
            token = authorization[len("Bearer ") :].strip()
        if not token:
            token = request.cookies.get(SESSION_COOKIE_NAME)
        if not token:
            raise _api_error(
                status.HTTP_401_UNAUTHORIZED,
                "UNAUTHORIZED",
                "로그인이 필요합니다. Google 계정으로 로그인해 주세요.",
            )
        try:
            user = verify_session_token(token, settings.session_secret)
        except AuthenticationError as exc:
            raise _api_error(status.HTTP_401_UNAUTHORIZED, "UNAUTHORIZED", str(exc)) from exc
        # 세션만 있고 users 행이 없으면(로그인 유지 중 DB 가 새로 시작된 경우) 이름을 채운다. 프로세스당 사용자별 한 번
        if user.user_id not in ensured_users:
            try:
                project_store.ensure_user(user)
                ensured_users.add(user.user_id)
            except Exception as exc:  # 이름 채우기 실패로 요청을 막지 않는다
                logging.getLogger(__name__).warning("users 행을 채우지 못했습니다 (%s): %s", user.user_id, exc)
        return user

    def optional_user(
        request: Request,
        authorization: Optional[str] = Header(default=None),
    ) -> Optional[AuthenticatedUser]:
        """로그인했으면 사용자, 아니면 None (공개 목록에서 '내가 누른 좋아요' 표시용)."""
        token: Optional[str] = None
        if authorization and authorization.startswith("Bearer "):
            token = authorization[len("Bearer ") :].strip()
        if not token:
            token = request.cookies.get(SESSION_COOKIE_NAME)
        if not token:
            return None
        try:
            return verify_session_token(token, settings.session_secret)
        except AuthenticationError:
            return None

    def _get_public_project(project_id: str) -> Dict[str, Any]:
        proj = project_store.get_project(project_id)
        if not proj or not proj.get("is_public") or is_project_expired(proj):
            raise _api_error(status.HTTP_404_NOT_FOUND, "VIDEO_NOT_FOUND", "공개된 영상을 찾을 수 없습니다.")
        return proj

    def _get_owned_project(project_id: str, user: AuthenticatedUser) -> Dict[str, Any]:
        proj = project_store.get_project(project_id, user_id=user.user_id)
        if not proj:
            raise _api_error(
                status.HTTP_404_NOT_FOUND,
                "PROJECT_NOT_FOUND",
                "프로젝트를 찾을 수 없거나 접근 권한이 없습니다.",
            )
        if is_project_expired(proj):
            raise _api_error(
                status.HTTP_410_GONE,
                "PROJECT_EXPIRED",
                "보관 기간(7일)이 만료된 프로젝트입니다.",
            )
        return proj

    def _resolve_track_a_template(
        template_id: Optional[str] = None,
        *,
        project: Optional[Dict[str, Any]] = None,
    ) -> Optional[Path]:
        """Resolve a pre-prepared Track A opener MP4 from manifest, URLs, dir, or defaults."""
        all_entries = _load_track_a_manifest_entries(
            settings, enabled_only=False, template_storage=template_storage
        )
        if template_id:
            for entry in all_entries:
                if entry.get("id") == template_id:
                    return Path(entry["path"])

        raw_urls = [u.strip() for u in (settings.track_a_template_urls or "").split(",") if u.strip()]
        if raw_urls:
            cache_dir = Path("/tmp/napda_templates")
            cache_dir.mkdir(parents=True, exist_ok=True)
            chosen_url = random.choice(raw_urls)
            fname = Path(chosen_url.split("?", 1)[0]).name or "track_a_tpl.mp4"
            cached = cache_dir / fname
            if not cached.exists():
                with httpx.Client(timeout=30.0, follow_redirects=True) as client:
                    dl = client.get(chosen_url)
                    dl.raise_for_status()
                    cached.write_bytes(dl.content)
            return cached

        enabled_entries = [e for e in all_entries if e.get("enabled", True)]
        pool_entries = enabled_entries or all_entries
        if pool_entries:
            picked = _select_track_a_template(pool_entries, project, requested_template_id=template_id)
            if picked and picked.get("path"):
                return Path(picked["path"])

        candidates: List[Path] = []
        if settings.track_a_template_dir and settings.track_a_template_dir.strip():
            d = Path(settings.track_a_template_dir).expanduser().resolve()
            if d.is_dir():
                candidates.extend(sorted(d.glob("*.mp4")))
        default_dir = Path(__file__).resolve().parents[1] / "data" / "templates" / "track_a"
        if default_dir.is_dir():
            candidates.extend(sorted(default_dir.glob("*.mp4")))
        return random.choice(candidates) if candidates else None

    def _prepare_track_a_template_spec(
        raw_spec: Dict[str, Any],
        *,
        template_mp4: Path,
        source_mp4: Path,
        source_dur: float,
        jid: str,
    ) -> Tuple[Dict[str, Any], str]:
        """Swap Track A hook cuts to pre-prepared template clip + synthesize Inworld Korean VO."""
        tmp_dir = Path("/tmp/napda_track_a") / jid
        tmp_dir.mkdir(parents=True, exist_ok=True)
        staged_tpl = tmp_dir / "template_hook_a.mp4"
        staged_src = tmp_dir / "source_product.mp4"
        shutil.copy2(template_mp4, staged_tpl)
        shutil.copy2(source_mp4, staged_src)

        def _seg_dur(seg: Dict[str, Any]) -> float:
            if seg.get("type") == "source" and "src_start" in seg and "src_end" in seg:
                spd = float(seg.get("speed") or 1.0)
                return max(0.05, (float(seg["src_end"]) - float(seg["src_start"])) / max(spd, 0.01))
            return max(0.05, float(seg.get("duration") or 1.0))

        tpl_dur, _, _ = _probe_local_video(str(staged_tpl))
        if tpl_dur <= 0.0:
            tpl_dur = 9.0

        spec = json.loads(json.dumps(raw_spec))
        spec["mode"] = "narrative_master"
        spec["track_archetype"] = "A_bgrade_reversal"
        spec["source_video"] = str(staged_src)
        spec["source_duration"] = float(source_dur)
        spec["disclosure"] = "ai_assisted"
        spec["allow_static_intro"] = True
        spec.setdefault("a_genre_archetype", "mock_documentary")
        spec["caption_style"] = "reels_kinetic"
        spec["caption_y"] = 1245
        spec["highlight_color"] = "#FFE047"

        target_pre = round(min(max(tpl_dur, 8.0), 10.5), 2) if tpl_dur >= 8.0 else round(max(tpl_dur, 5.0), 2)
        pre_dur = round(min(target_pre, tpl_dur), 2)
        pre_segs: List[Dict[str, Any]] = [
            {
                "id": "tpl_hook_1",
                "type": "video",
                "path": str(staged_tpl),
                "src_start": 0.0,
                "duration": pre_dur,
                "framing": "full-bleed",
                "audio_owner": "vo",
            }
        ]

        target_post = round(min(max(4.0, source_dur), 7.2), 2)
        s_start = 0.0
        s_end = round(min(max(source_dur, 0.5), target_post), 2)
        post_segs: List[Dict[str, Any]] = [
            {
                "id": "payoff_1",
                "type": "source",
                "src_start": s_start,
                "src_end": s_end,
                "framing": "full-bleed",
                "audio_owner": "vo",
                "fact_ids": ["F01"],
            }
        ]
        gap_seg = {
            "id": "twist_gap",
            "type": "silence_gap",
            "duration": 0.25,
            "audio_owner": "silence",
            "framing": "full-bleed",
        }
        spec["timeline"] = pre_segs + [gap_seg] + post_segs
        spec["hook_window_sec"] = round(pre_dur, 2)
        total_dur = round(sum(_seg_dur(s) for s in spec["timeline"]), 2)

        bgm_act1 = "/Library/Audio/Apple Loops/Apple/01 Hip Hop/Distant Memories Piano.caf"
        bgm_act2 = "/Library/Audio/Apple Loops/Apple/09 Disco Funk/Sky Lounge Electric Piano 01.caf"
        sfx_impact = "/Library/Audio/Apple Loops/Apple/Final Cut Pro Sound Effects/Impacts & Crashes/Impact Hit Reverb 03.caf"
        if not spec.get("bgm_timeline") and os.path.exists(bgm_act1) and os.path.exists(bgm_act2):
            spec["bgm_timeline"] = [
                {
                    "start": 0.0,
                    "end": round(pre_dur, 2),
                    "stems": [bgm_act1],
                    "gain_db": -16.0,
                    "fade_in": 0.05,
                    "fade_out": 0.03,
                    "stem_offset_sec": 0.0,
                },
                {
                    "start": round(pre_dur + 0.25, 2),
                    "end": total_dur,
                    "stems": [bgm_act2],
                    "gain_db": -15.0,
                    "fade_in": 0.04,
                    "fade_out": 0.45,
                    "stem_offset_sec": 0.0,
                },
            ]
        if not spec.get("sfx_events") and os.path.exists(sfx_impact):
            spec["sfx_events"] = [
                {
                    "time": round(pre_dur, 2),
                    "file": sfx_impact,
                    "trim_start": 0.53,
                    "duration": 0.26,
                    "gain_db": -12.0,
                    "fade_in": 0.005,
                    "fade_out": 0.05,
                }
            ]

        orig_tl = list(raw_spec.get("timeline") or [])
        orig_gap_start = 0.0
        found_orig_gap = False
        for seg in orig_tl:
            if seg.get("type") == "silence_gap":
                found_orig_gap = True
                break
            orig_gap_start += _seg_dur(seg)

        caps = list(spec.get("captions") or [])
        if caps:
            orig_end = max(float(c.get("end") or 0.1) for c in caps)
            remapped = []
            if found_orig_gap and 0.1 < orig_gap_start < orig_end:
                pre_caps = [c for c in caps if float(c.get("start", 0.0)) < orig_gap_start]
                post_caps = [c for c in caps if float(c.get("start", 0.0)) >= orig_gap_start]
                pre_span = max(pre_caps[-1]["end"] if pre_caps else orig_gap_start, orig_gap_start, 0.1)
                post_base = float(post_caps[0]["start"]) if post_caps else orig_gap_start
                post_span = max(orig_end - post_base, 0.1)
                post_target_dur = max(total_dur - (pre_dur + 0.25), 0.5)
                for c in pre_caps:
                    st_t = round(min(pre_dur - 0.4, max(0.0, float(c.get("start", 0.0)) * (pre_dur / pre_span))), 2)
                    en_t = round(min(pre_dur, max(st_t + 0.4, float(c.get("end", pre_span)) * (pre_dur / pre_span))), 2)
                    item = dict(c)
                    item["start"], item["end"] = st_t, en_t
                    remapped.append(item)
                for c in post_caps:
                    rel_s = max(0.0, float(c.get("start", post_base)) - post_base)
                    rel_e = max(rel_s + 0.4, float(c.get("end", orig_end)) - post_base)
                    st_t = round(min(total_dur - 0.4, pre_dur + 0.25 + rel_s * (post_target_dur / post_span)), 2)
                    en_t = round(min(total_dur, max(st_t + 0.4, pre_dur + 0.25 + rel_e * (post_target_dur / post_span))), 2)
                    item = dict(c)
                    item["start"], item["end"] = st_t, en_t
                    remapped.append(item)
            else:
                factor = total_dur / max(orig_end, 0.1)
                for c in caps:
                    st_t = round(min(total_dur - 0.5, max(0.0, float(c.get("start", 0.0)) * factor)), 2)
                    en_t = round(min(total_dur, max(st_t + 0.5, float(c.get("end", 1.0)) * factor)), 2)
                    item = dict(c)
                    item["start"] = st_t
                    item["end"] = en_t
                    remapped.append(item)
            spec["captions"] = remapped

        manifest_entries = _load_track_a_manifest_entries(settings, template_storage=template_storage)
        tpl_id = spec.get("track_a_template_id")
        matched_entry = next(
            (e for e in manifest_entries if tpl_id and e.get("id") == tpl_id),
            None,
        )
        raw_default_caps = list((matched_entry or {}).get("default_hook_captions") or [])
        if raw_default_caps and (spec.get("reference_surface_taboo") or []):
            tpl_caption_corpus = " ".join(str(x) for x in raw_default_caps).lower()
            spec["reference_surface_taboo"] = [
                kw
                for kw in (spec.get("reference_surface_taboo") or [])
                if str(kw).strip().lower() not in tpl_caption_corpus
            ]

        taboo_words = [
            str(w).strip().lower()
            for w in (
                list(spec.get("product_taboo_keywords") or [])
                + list(spec.get("category_taboo_keywords") or [])
                + list(spec.get("reference_surface_taboo") or [])
            )
            if len(str(w).strip()) >= 2
        ]
        if taboo_words and (spec.get("captions") or []):
            cur_caps = list(spec.get("captions") or [])
            pre_caps = [c for c in cur_caps if float(c.get("start", 0.0)) < pre_dur]
            post_caps = [c for c in cur_caps if float(c.get("start", 0.0)) >= pre_dur]

            def _cue_surface_lower(cue: Dict[str, Any]) -> str:
                plain_txt = re.sub(r"\*\*(.+?)\*\*", r"\1", str(cue.get("text") or ""))
                return " ".join(
                    p
                    for p in (
                        plain_txt,
                        str(cue.get("pop_badge") or ""),
                        str(cue.get("header_tag") or ""),
                    )
                    if p
                ).lower()

            has_taboo = any(
                any(tw in _cue_surface_lower(c) for tw in taboo_words)
                for c in pre_caps
                if float(c.get("start", 0.0)) < pre_dur - 0.05
            )
            if has_taboo:
                raw_defaults = raw_default_caps or [
                    "1cm 도미노를 2배씩 키워\n**스무 개만** 세우면,",
                    "마지막 조각은 **아파트 50층**\n높이가 됩니다",
                    "지면에 닿는 순간, 반경 1km\n**지반이 흔들립니다**",
                ]
                sanitized_defaults: List[str] = []
                for ln in raw_defaults:
                    clean_ln = str(ln)
                    for tw in taboo_words:
                        clean_ln = re.sub(re.escape(tw), "", clean_ln, flags=re.IGNORECASE)
                    clean_ln = re.sub(r"[ \t]{2,}", " ", clean_ln).strip()
                    if clean_ln:
                        sanitized_defaults.append(clean_ln)
                if not sanitized_defaults:
                    sanitized_defaults = ["상상을 뛰어넘는\n**놀라운 장면**"]
                step_dur = pre_dur / max(1, len(sanitized_defaults))
                badge_txt = "3D 물리 실험"
                badge_safe = not any(tw in badge_txt.lower() for tw in taboo_words)
                clean_pre_caps: List[Dict[str, Any]] = []
                for idx_c, txt_c in enumerate(sanitized_defaults):
                    s_c = round(idx_c * step_dur, 2)
                    e_c = round(
                        min(
                            pre_dur,
                            (idx_c + 1) * step_dur - (0.04 if idx_c < len(sanitized_defaults) - 1 else 0.0),
                        ),
                        2,
                    )
                    if e_c <= s_c:
                        e_c = round(min(pre_dur, s_c + 0.4), 2)
                    cap_item: Dict[str, Any] = {"start": s_c, "end": e_c, "text": txt_c}
                    if idx_c == 0 and badge_safe:
                        cap_item["pop_badge"] = badge_txt
                    clean_pre_caps.append(cap_item)
                spec["captions"] = clean_pre_caps + post_caps

        for cap_c in spec.get("captions") or []:
            if isinstance(cap_c, dict) and "text" in cap_c:
                cap_c["text"] = _unescape_newlines(cap_c.get("text"))

        plain_lines = [
            re.sub(r"\*\*(.+?)\*\*", r"\1", str(c.get("text") or "")).replace("\n", " ").strip()
            for c in (spec.get("captions") or [])
        ]
        narration_text = " ".join(ln for ln in plain_lines if ln) or "지금 바로 확인해 보세요."
        vo_wav = tmp_dir / "vo_master.wav"
        tts = build_tts_provider(settings)
        tts.synthesize(narration_text, vo_wav)
        spec["vo_audio"] = str(vo_wav)
        return spec, str(staged_src)

    def _charge_render_credits(user: AuthenticatedUser) -> int:
        if _is_internal_user(user):
            return 0
        cost = int(settings.credits_per_video or 0)
        if cost <= 0:
            return 0
        wallet = project_store.get_or_create_wallet(
            user.user_id, default_free_videos=settings.initial_free_videos
        )
        if wallet["credits"] < cost or not project_store.deduct_wallet_credits(user.user_id, cost):
            latest_wallet = project_store.get_or_create_wallet(
                user.user_id, default_free_videos=settings.initial_free_videos
            )
            raise _api_error(
                status.HTTP_402_PAYMENT_REQUIRED,
                "INSUFFICIENT_CREDITS",
                f"영상을 만들려면 {cost} 크레딧이 필요해요. (현재 보유: {latest_wallet['credits']} 크레딧)",
                {
                    "required_credits": cost,
                    "available_credits": latest_wallet["credits"],
                    "shortfall": max(0, cost - latest_wallet["credits"]),
                },
            )
        return cost

    def _refund_job_credits_once(
        jid: str, *, user_id: Optional[str], deducted_credits: Optional[int] = None
    ) -> int:
        job = job_store.get_job(jid)
        if not job or job.get("status") not in {"FAILED", "CANCELED"} or not user_id:
            return 0
        already_refunded = int(job.get("refunded_credits") or 0)
        if already_refunded > 0:
            return 0
        amount = int(
            deducted_credits if deducted_credits is not None else (job.get("deducted_credits") or 0)
        )
        if amount <= 0:
            return 0
        project_store.refund_wallet_credits(user_id, amount)
        job_store.update_job(jid, refunded_credits=amount)
        return amount

    def _resign_media_ref(raw_ref: Optional[str]) -> Optional[str]:
        if not raw_ref or not isinstance(raw_ref, str):
            return None
        val = raw_ref.strip()
        if not val:
            return None
        if val.startswith("/v1/media/"):
            tok = val[len("/v1/media/") :].split("?", 1)[0]
            try:
                obj_key, _ = verify_media_token(tok, settings.session_secret)
                return resolve_media_url(obj_key, storage=storage, settings=settings) or val
            except MediaTokenError:
                return val
        return resolve_media_url(val, storage=storage, settings=settings)

    def _project_thumbnail_url(proj: Dict[str, Any]) -> Optional[str]:
        stored_thumb = proj.get("thumbnail")
        if isinstance(stored_thumb, dict):
            t_key = stored_thumb.get("object_key")
            if t_key:
                return resolve_media_url(t_key, storage=storage, settings=settings)
        jid = proj.get("latest_job_id")
        if jid:
            job = job_store.get_job(jid)
            thumbs = ((job or {}).get("artifacts") or {}).get("thumbnails") or []
            if thumbs and isinstance(thumbs[0], dict) and thumbs[0].get("url"):
                return _resign_media_ref(thumbs[0]["url"])
        # R2-04 fallback: use first storyboard frame for in-progress projects past Step 4
        pid = proj.get("project_id")
        if pid:
            sel_id = proj.get("selected_scenario_id")
            candidate_scns: List[Dict[str, Any]] = []
            if sel_id:
                sel_scn = project_store.get_scenario(pid, sel_id)
                if sel_scn:
                    candidate_scns.append(sel_scn)
            for s in project_store.list_scenarios(pid):
                if not sel_id or s.get("scenario_id") != sel_id:
                    candidate_scns.append(s)
            for scn in candidate_scns:
                frames = scn.get("storyboard_frames") or []
                for frame in frames:
                    if isinstance(frame, dict) and frame.get("image_url"):
                        resolved = _resign_media_ref(str(frame["image_url"]))
                        if resolved:
                            return resolved
        return None

    def _run_hookpipe_render_bg(
        project_id: str,
        jid: str,
        user_id: str,
        scn: Dict[str, Any],
        voice_id: str,
        *,
        deducted_credits: int = 0,
    ) -> None:
        try:
            hooks.process_render(project_id, jid, user_id, scn, voice_id)
        except Exception as exc:
            job = job_store.get_job(jid)
            if hooks.is_cancelled(jid) or (job and job.get("status") == "CANCELED"):
                if job and job.get("status") != "CANCELED":
                    job_store.update_job(
                        jid, status="CANCELED", stage="CANCELED", error="사용자가 생성을 중단했어요."
                    )
            elif job and job.get("status") not in {"FAILED", "CANCELED"}:
                job_store.update_job(jid, status="FAILED", error=str(exc))
        finally:
            _refund_job_credits_once(jid, user_id=user_id, deducted_credits=deducted_credits)

    def _run_job_bg(
        req: CampaignRequest,
        jid: str,
        *,
        user_id: Optional[str] = None,
        refunded_credits: int = 0,
    ) -> None:
        try:
            pipeline.run_campaign(req, job_id=jid)
        except Exception as exc:
            job = job_store.get_job(jid)
            if job and job.get("status") not in {"FAILED", "CANCELED"}:
                job_store.update_job(jid, status="FAILED", error=str(exc))
        finally:
            _refund_job_credits_once(jid, user_id=user_id, deducted_credits=refunded_credits)

    def _run_track_a_template_bg(
        req: CampaignRequest,
        jid: str,
        template_mp4: Path,
        src_key: Optional[str],
        src_dur: float,
        *,
        user_id: Optional[str] = None,
        refunded_credits: int = 0,
    ) -> None:
        try:
            src_path = Path(req.source_video) if (req.source_video and os.path.exists(req.source_video)) else None
            if src_path is None and src_key:
                resolve_local = getattr(storage, "resolve_local_path", None)
                src_path = resolve_local(src_key) if callable(resolve_local) else None
                if src_path is None:
                    dl_tmp = Path("/tmp/napda_track_a") / jid / "downloaded_source.mp4"
                    dl_tmp.parent.mkdir(parents=True, exist_ok=True)
                    storage.download_file(src_key, dl_tmp)
                    src_path = dl_tmp
            if src_path is not None and src_path.exists() and req.spec_data is not None:
                job_store.update_job(jid, status="RUNNING", stage="PLANNING")
                prepared_spec, staged_src = _prepare_track_a_template_spec(
                    req.spec_data,
                    template_mp4=template_mp4,
                    source_mp4=src_path,
                    source_dur=src_dur,
                    jid=jid,
                )
                req.spec_data = prepared_spec
                req.source_video = staged_src
                req.source_object_key = None
            pipeline.run_campaign(req, job_id=jid)
        except Exception as exc:
            job = job_store.get_job(jid)
            if job and job.get("status") not in {"FAILED", "CANCELED"}:
                job_store.update_job(jid, status="FAILED", error=str(exc))
        finally:
            _refund_job_credits_once(jid, user_id=user_id, deducted_credits=refunded_credits)

    @router.post("/v1/auth/google", response_model=GoogleAuthResponse, tags=["Auth"])
    def auth_google(body: GoogleAuthRequest, response: Response) -> GoogleAuthResponse:
        try:
            user = verify_google(body.credential, settings.google_client_id or "")
        except AuthenticationError as exc:
            raise _api_error(status.HTTP_401_UNAUTHORIZED, "INVALID_GOOGLE_TOKEN", str(exc)) from exc

        project_store.upsert_user(user)
        token, expires_at = issue_session_token(
            user, settings.session_secret, ttl_days=settings.session_ttl_days
        )
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=token,
            max_age=settings.session_ttl_days * 86400,
            path="/",
            httponly=True,
            samesite="lax",
            secure=settings.session_cookie_secure,
        )
        return GoogleAuthResponse(
            user=AuthUserResponse(**user.__dict__),
            access_token=token,
            expires_at=expires_at,
            quota=_quota(user.user_id, email=user.email),
        )

    @router.post("/v1/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["Auth"])
    def auth_logout(response: Response) -> Response:
        response.delete_cookie(
            SESSION_COOKIE_NAME,
            path="/",
            httponly=True,
            samesite="lax",
            secure=settings.session_cookie_secure,
        )
        response.status_code = status.HTTP_204_NO_CONTENT
        return response

    @router.get("/v1/auth/me", response_model=AuthMeResponse, tags=["Auth"])
    def auth_me(user: AuthenticatedUser = Depends(require_user)) -> AuthMeResponse:
        return AuthMeResponse(user=AuthUserResponse(**user.__dict__), quota=_quota(user.user_id, email=user.email))

    @router.get("/v1/render-time-estimate", response_model=RenderTimeEstimateResponse, tags=["Generation"])
    def render_time_estimate(
        hook_type: Optional[HookType] = Query(default=None),
        user: AuthenticatedUser = Depends(require_user),
    ) -> RenderTimeEstimateResponse:
        """만들기 전·만드는 중 화면에 보여 줄 예상 시간. 최근 30일 실측이 부족하면 고정 문구를 돌려준다."""
        window_days = 30
        try:
            summary = collect_render_waits(job_store, project_store, days=window_days, exact_only=True)
        except Exception:
            logger.exception("예상 생성 시간 집계에 실패했습니다")
            summary = None
        return RenderTimeEstimateResponse(**render_estimate(summary, hook_type), window_days=window_days)

    @router.get("/v1/hook-types", response_model=HookTypesResponse, tags=["Planning"])
    def list_hook_types() -> HookTypesResponse:
        return HookTypesResponse(types=HOOK_TYPE_CATALOG)

    @router.post(
        "/v1/product-info",
        response_model=ProductInfoResponse,
        tags=["Projects"],
    )
    def create_product_info(
        body: ProductInfoRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> ProductInfoResponse:
        enriched_product = enrich_product_with_source_url(
            body.product.model_dump(),
            body.source_url,
        )
        entry = project_store.upsert_product_info_cache(
            user.user_id,
            product=enriched_product,
            source_url=body.source_url,
            ttl_sec=settings.product_info_cache_ttl_sec,
        )
        return ProductInfoResponse(
            product_info_id=entry["product_info_id"],
            product=ProductInput(**entry["product"]),
            cached=bool(entry["cached"]),
            cached_at=entry["cached_at"],
            expires_at=entry["expires_at"],
        )

    @router.post(
        "/v1/projects",
        status_code=status.HTTP_201_CREATED,
        response_model=ProjectSummary,
        tags=["Projects"],
    )
    def create_project(
        body: CreateProjectRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> ProjectSummary:
        if body.product_info_id and body.product_info_id.strip():
            cached_info = project_store.get_product_info(user.user_id, body.product_info_id.strip())
            if not cached_info:
                raise _api_error(
                    status.HTTP_404_NOT_FOUND,
                    "PRODUCT_INFO_NOT_FOUND",
                    "제품 정보를 찾을 수 없거나 캐시가 만료되었습니다.",
                )
            product_payload = cached_info["product"]
        else:
            assert body.product is not None
            product_payload = body.product.model_dump()

        pid = f"prj_{uuid.uuid4().hex[:12]}"
        proj = project_store.create_project(
            pid,
            user.user_id,
            product=product_payload,
            selected_types=list(body.selected_types),
            flow_mode=body.flow_mode,
            retention_ttl_days=settings.retention_ttl_days,
        )
        return ProjectSummary(
            project_id=proj["project_id"],
            status=proj["status"],
            flow_mode=proj["flow_mode"],
            product_name=proj["product"]["name"],
            category=proj["product"]["category"],
            selected_types=proj["selected_types"],
            selected_scenario_id=proj["selected_scenario_id"],
            latest_job_id=proj["latest_job_id"],
            thumbnail_url=_project_thumbnail_url(proj),
            is_public=bool(proj.get("is_public", False)),
            expires_at=proj["expires_at"],
            created_at=proj["created_at"],
            updated_at=proj["updated_at"],
        )

    @router.get("/v1/projects", response_model=ProjectListResponse, tags=["Projects"])
    def list_projects(
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
        user: AuthenticatedUser = Depends(require_user),
    ) -> ProjectListResponse:
        total = project_store.count_projects_for_user(user.user_id)
        rows = project_store.list_projects_for_user(user.user_id, limit=limit, offset=offset)
        summaries = [
            ProjectSummary(
                project_id=r["project_id"],
                status=r["status"],
                flow_mode=r["flow_mode"],
                product_name=r["product"]["name"],
                category=r["product"]["category"],
                selected_types=r["selected_types"],
                selected_scenario_id=r["selected_scenario_id"],
                latest_job_id=r["latest_job_id"],
                thumbnail_url=_project_thumbnail_url(r),
                is_public=bool(r.get("is_public", False)),
                expires_at=r["expires_at"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]
        has_more = (offset + len(rows)) < total
        next_offset = (offset + len(rows)) if has_more else None
        return ProjectListResponse(
            projects=summaries,
            quota=_quota(user.user_id, email=user.email),
            total=total,
            offset=offset,
            limit=limit,
            has_more=has_more,
            next_offset=next_offset,
        )

    @router.get("/v1/projects/{project_id}", response_model=ProjectDetailResponse, tags=["Projects"])
    def get_project(
        project_id: str,
        user: AuthenticatedUser = Depends(require_user),
    ) -> ProjectDetailResponse:
        proj = sync_project_status_with_job(_get_owned_project(project_id, user), job_store, project_store)
        scns = [ScenarioItem(**s) for s in project_store.list_scenarios(project_id)]
        latest_job = job_store.get_job(proj["latest_job_id"]) if proj.get("latest_job_id") else None
        fg = FilmingGuideResponse(**proj["filming_guide"]) if proj.get("filming_guide") else None
        up = CompleteUploadsResponse(**proj["uploads"]) if proj.get("uploads") else None
        return ProjectDetailResponse(
            project_id=proj["project_id"],
            status=proj["status"],
            flow_mode=proj["flow_mode"],
            product=ProductInput(**proj["product"]),
            selected_types=proj["selected_types"],
            selected_scenario_id=proj.get("selected_scenario_id"),
            scenarios=scns,
            filming_guide=fg,
            uploads=up,
            latest_job_id=proj.get("latest_job_id"),
            latest_job=latest_job,
            is_public=bool(proj.get("is_public", False)),
            public_caption=proj.get("public_caption"),
            quota=_quota(user.user_id, email=user.email),
            expires_at=proj["expires_at"],
            created_at=proj["created_at"],
            updated_at=proj["updated_at"],
        )

    @router.patch(
        "/v1/projects/{project_id}/publish",
        response_model=PublishProjectResponse,
        tags=["Projects"],
    )
    def publish_project(
        project_id: str,
        body: PublishProjectRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> PublishProjectResponse:
        _ = _get_owned_project(project_id, user)
        updated = project_store.set_project_public(
            project_id,
            body.is_public,
            caption=body.caption,
        )
        if not updated:
            raise _api_error(status.HTTP_404_NOT_FOUND, "PROJECT_NOT_FOUND", "프로젝트를 찾을 수 없습니다.")
        return PublishProjectResponse(
            project_id=project_id,
            is_public=bool(updated.get("is_public", False)),
            caption=updated.get("public_caption"),
        )

    def _community_card_thumbnail_url(proj: Dict[str, Any]) -> Optional[str]:
        """목록용 작은 표지(WebP)가 있으면 그 주소, 없으면 뒤에서 만들게 하고 None."""
        stored = proj.get("thumbnail") if isinstance(proj.get("thumbnail"), dict) else None
        if not stored or not stored.get("object_key"):
            return None
        card_key = stored.get("card_key")
        if card_key and card_key == card_key_for(str(stored["object_key"])):
            return resolve_media_url(card_key, storage=storage, settings=settings)
        pid = proj.get("project_id")
        cover_key = str(stored["object_key"])

        def _make_and_record() -> None:
            key = make_card_thumbnail(storage, cover_key)
            if key and pid:
                project_store.set_thumbnail_card_key(pid, key)

        schedule_card_job(cover_key, _make_and_record)
        return None

    @router.get(
        "/v1/community/videos",
        response_model=CommunityVideosResponse,
        tags=["Community"],
    )
    def list_community_videos(
        hook_type: Optional[HookType] = Query(default=None),
        limit: int = Query(default=50, ge=1, le=100),
        viewer: Optional[AuthenticatedUser] = Depends(optional_user),
    ) -> CommunityVideosResponse:
        rows = project_store.list_public_projects(hook_type=hook_type, limit=limit)
        row_ids = [r["project_id"] for r in rows]
        counts = project_store.community_counts(row_ids)
        liked_ids = project_store.liked_project_ids(viewer.user_id, row_ids) if viewer else set()
        items: List[CommunityVideoItem] = []
        for r in rows:
            pid = r["project_id"]
            sel_id = r.get("selected_scenario_id")
            scn = project_store.get_scenario(pid, sel_id) if sel_id else None
            if scn is None:
                scns = project_store.list_scenarios(pid)
                scn = scns[0] if scns else None
            eff_type = str(
                (scn or {}).get("type")
                or ((r.get("selected_types") or ["A"])[0])
            ).upper()
            if eff_type not in {"A", "B", "C"}:
                eff_type = "A"
            if hook_type and eff_type != hook_type:
                continue

            video_url: Optional[str] = None
            stored_thumb = r.get("thumbnail") if isinstance(r.get("thumbnail"), dict) else None
            with_cover_ref = stored_thumb.get("video_with_cover_key") if stored_thumb else None
            master_ref: Optional[str] = None
            jid = r.get("latest_job_id")
            if jid:
                job = job_store.get_job(jid)
                rendered = ((job or {}).get("artifacts") or {}).get("rendered") or []
                if rendered and isinstance(rendered[0], dict):
                    first_r = rendered[0]
                    master_ref = (
                        first_r.get("master_key")
                        or first_r.get("master_mp4")
                        or first_r.get("clean_key")
                        or first_r.get("clean_mp4")
                    )

            v_ref = with_cover_ref or master_ref
            if v_ref:
                video_url = resolve_media_url(v_ref, storage=storage, settings=settings)

            thumb_url = _community_card_thumbnail_url(r) or _project_thumbnail_url(r)
            product_name = str((r.get("product") or {}).get("name") or "내 제품")
            title = str((scn or {}).get("hook_title") or product_name).strip() or product_name
            raw_caption = str(r.get("public_caption") or "").strip()
            if not raw_caption and isinstance(r.get("thumbnail"), dict):
                hl = [str(x).strip() for x in (r["thumbnail"].get("headline_lines") or []) if str(x).strip()]
                raw_caption = " ".join(hl)

            items.append(
                CommunityVideoItem(
                    id=pid,
                    project_id=pid,
                    hook_type=eff_type,  # type: ignore[arg-type]
                    title=title,
                    caption=raw_caption,
                    product_name=product_name,
                    creator_name=str(r.get("creator_name") or "크리에이터"),
                    thumbnail_url=thumb_url,
                    video_url=video_url,
                    like_count=counts.get(pid, {}).get("likes", 0),
                    comment_count=counts.get(pid, {}).get("comments", 0),
                    is_liked=pid in liked_ids,
                    created_at=r["created_at"],
                )
            )
        return CommunityVideosResponse(items=items)

    @router.put(
        "/v1/community/videos/{project_id}/like",
        response_model=CommunityLikeResponse,
        tags=["Community"],
    )
    def set_community_like(
        project_id: str,
        body: CommunityLikeRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> CommunityLikeResponse:
        _get_public_project(project_id)
        project_store.set_community_like(project_id, user.user_id, body.liked)
        count = project_store.community_counts([project_id])[project_id]["likes"]
        return CommunityLikeResponse(project_id=project_id, is_liked=body.liked, like_count=count)

    def _comment_item(row: Dict[str, Any], viewer_id: Optional[str]) -> CommunityCommentItem:
        return CommunityCommentItem(
            id=row["comment_id"],
            author_name=row["author_name"],
            text=row["text"],
            created_at=row["created_at"],
            is_mine=bool(viewer_id) and row["user_id"] == viewer_id,
        )

    @router.get(
        "/v1/community/videos/{project_id}/comments",
        response_model=CommunityCommentsResponse,
        tags=["Community"],
    )
    def list_community_comments(
        project_id: str,
        viewer: Optional[AuthenticatedUser] = Depends(optional_user),
    ) -> CommunityCommentsResponse:
        _get_public_project(project_id)
        vid = viewer.user_id if viewer else None
        return CommunityCommentsResponse(
            items=[_comment_item(r, vid) for r in project_store.list_community_comments(project_id)]
        )

    @router.post(
        "/v1/community/videos/{project_id}/comments",
        response_model=CommunityCommentItem,
        status_code=status.HTTP_201_CREATED,
        tags=["Community"],
    )
    def add_community_comment(
        project_id: str,
        body: CreateCommunityCommentRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> CommunityCommentItem:
        _get_public_project(project_id)
        text = body.text.strip()
        if not text:
            raise _api_error(status.HTTP_400_BAD_REQUEST, "EMPTY_COMMENT", "댓글 내용을 입력해 주세요.")
        # 화면에서 정한 닉네임(가입 때 만든 이름)을 쓰고, 없으면 구글 이름
        nick = re.sub(r"[^가-힣a-zA-Z0-9_ ]+", "", (body.author_name or "")).strip()[:12]
        author = nick or (user.name or "").strip()[:12] or (user.email or "").split("@")[0][:12] or "냅다사장"
        row = project_store.add_community_comment(
            f"cmt_{uuid.uuid4().hex[:12]}", project_id, user.user_id, author, text
        )
        return _comment_item(row, user.user_id)

    @router.delete(
        "/v1/community/videos/{project_id}/comments/{comment_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["Community"],
    )
    def delete_community_comment(
        project_id: str,
        comment_id: str,
        user: AuthenticatedUser = Depends(require_user),
    ) -> Response:
        if not project_store.delete_community_comment(project_id, comment_id, user.user_id):
            raise _api_error(status.HTTP_404_NOT_FOUND, "COMMENT_NOT_FOUND", "지울 수 있는 댓글이 없습니다.")
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.post(
        "/v1/projects/{project_id}/scenarios",
        response_model=GenerateScenariosResponse,
        tags=["Planning"],
    )
    def generate_scenarios(
        project_id: str,
        body: GenerateScenariosRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> GenerateScenariosResponse:
        proj = _get_owned_project(project_id, user)
        target_types = list(dict.fromkeys(body.types or proj["selected_types"]))
        seen_ids = {s["scenario_id"] for s in project_store.list_scenarios(project_id)}
        scenario_cap = int(getattr(settings, "max_scenarios_per_project", 0) or 0)
        requested = max(1, int(body.count)) * max(1, len(target_types))
        if scenario_cap > 0 and not _is_internal_user(user) and len(seen_ids) + requested > scenario_cap:
            # 시안은 무료라 크레딧으로는 막히지 않는다. 모델 호출 전에 프로젝트당 횟수로 막는다.
            raise _api_error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "SCENARIO_LIMIT_REACHED",
                f"이 제품으로는 시나리오를 {scenario_cap}개까지 만들 수 있어요. 마음에 드는 것을 골라 주세요.",
                {"limit": scenario_cap, "existing": len(seen_ids), "requested": requested},
            )
        effective_provider, ab_override = _resolve_ab_request(
            settings,
            body,
            user_id=user.user_id,
            project_id=project_id,
        )
        if getattr(settings, "hook_media_engine", "gemini") == "selfhosted" and set(target_types) - {"A"}:
            # 시나리오를 쓰는 1분 동안 FLUX GPU 를 미리 깨운다 (기다리지 않음). 콘티 단계의 기동·적재 약 1분을 숨긴다
            try:
                from hookpipe.selfhosted import SelfHostedMedia

                SelfHostedMedia(settings, caption_fn=str, motion_fn=str).warm_flux()
            except Exception as exc:
                logging.getLogger("hookpipe.selfhosted").warning("FLUX 미리 깨우기 실패: %s", exc)
        new_items: List[Dict[str, Any]] = []
        for _ in range(body.count):
            # 이번 요청에서 먼저 만든 것도 "이전 시나리오"로 넘겨, 여러 개를 뽑을 때 같은 소재가 반복되지 않게 한다
            batch = gen_scenarios(
                {**proj, "pending_scenarios": list(new_items), "_ab_override": ab_override},
                target_types,
                effective_provider,
            )
            for item in batch:
                cand = dict(item)
                sid = str(cand.get("scenario_id") or f"scn_{cand.get('type', 'A')}_{uuid.uuid4().hex[:6]}")
                if sid in seen_ids:
                    sid = f"{sid}_{uuid.uuid4().hex[:6]}"
                cand["scenario_id"] = sid
                seen_ids.add(sid)
                new_items.append(cand)
        saved, round_num = project_store.append_scenarios(project_id, new_items)
        updated = project_store.update_project(project_id, status="SCENARIOS_READY")
        return GenerateScenariosResponse(
            project_id=project_id,
            status=updated["status"],
            scenarios=[ScenarioItem(**s) for s in saved],
            round=round_num,
        )

    @router.post(
        "/v1/projects/{project_id}/scenarios/{scenario_id}/select",
        response_model=SelectScenarioResponse,
        tags=["Planning"],
    )
    def select_scenario(
        project_id: str,
        scenario_id: str,
        user: AuthenticatedUser = Depends(require_user),
    ) -> SelectScenarioResponse:
        _ = _get_owned_project(project_id, user)
        scn = project_store.get_scenario(project_id, scenario_id)
        if not scn:
            raise _api_error(status.HTTP_404_NOT_FOUND, "SCENARIO_NOT_FOUND", "시나리오를 찾을 수 없습니다.")
        project_store.update_project(project_id, selected_scenario_id=scenario_id)
        return SelectScenarioResponse(project_id=project_id, selected_scenario_id=scenario_id)

    @router.get(
        "/v1/projects/{project_id}/scenarios/{scenario_id}/voice-preview/{voice_id}",
        tags=["Planning"],
        response_class=FileResponse,
        responses={200: {"content": {"audio/mpeg": {}, "audio/wav": {}}}},
    )
    def voice_preview(
        project_id: str,
        scenario_id: str,
        voice_id: str,
        user: AuthenticatedUser = Depends(require_user),
    ) -> FileResponse:
        """영상 올리기의 목소리 미리 듣기: 이 시나리오의 훅 첫 대사를 고른 목소리로 읽어 준다.

        시나리오·목소리마다 처음 한 번만 TTS 를 부르고 그다음은 저장본을 준다. 렌더와 같은 캐시를 써서
        고른 목소리로 렌더하면 그 대사는 다시 사지 않는다.
        """
        proj = _get_owned_project(project_id, user)
        scn = project_store.get_scenario(project_id, scenario_id)
        if not scn:
            raise _api_error(status.HTTP_404_NOT_FOUND, "SCENARIO_NOT_FOUND", "시나리오를 찾을 수 없습니다.")
        if not hooks.allows_preview_voice(voice_id):
            raise _api_error(status.HTTP_400_BAD_REQUEST, "VOICE_NOT_ALLOWED", "미리 들을 수 없는 목소리입니다.")
        try:
            path = hooks.voice_preview(proj, scn, voice_id)
        except ValueError as exc:
            raise _api_error(status.HTTP_404_NOT_FOUND, "NO_HOOK_LINE", str(exc)) from exc
        except Exception as exc:
            logging.getLogger("hookpipe").warning("목소리 미리 듣기 실패 (%s): %s", voice_id, exc)
            raise _api_error(status.HTTP_502_BAD_GATEWAY, "VOICE_PREVIEW_FAILED", "목소리를 만들지 못했어요.") from exc
        media_type = "audio/mpeg" if path.suffix == ".mp3" else "audio/wav"
        return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=86400"})

    @router.post(
        "/v1/projects/{project_id}/scenarios/{scenario_id}/storyboard",
        response_model=StoryboardResponse,
        tags=["Planning"],
    )
    def generate_storyboard(
        project_id: str,
        scenario_id: str,
        body: GenerateStoryboardRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> StoryboardResponse:
        proj = _get_owned_project(project_id, user)
        scn = project_store.get_scenario(project_id, scenario_id)
        if not scn:
            raise _api_error(status.HTTP_404_NOT_FOUND, "SCENARIO_NOT_FOUND", "시나리오를 찾을 수 없습니다.")
        # 그림 콘티는 사용자에게 무료지만 호출마다 이미지 모델 비용이 든다. 한 시나리오의 콘티는 한 번만 그리고,
        # 같은 요청이 다시 오면(재시도·끊긴 요청 뒤 재요청) 저장된 그림을 돌려준다. 시나리오 상한과 합쳐
        # 프로젝트당 콘티 생성 횟수가 묶인다. 내부 테스트 계정은 다시 그릴 수 있다.
        stored_frames = [
            f for f in (scn.get("storyboard_frames") or []) if isinstance(f, dict) and f.get("image_url")
        ]
        if stored_frames and not _is_internal_user(user):
            return StoryboardResponse(
                project_id=project_id,
                scenario_id=scenario_id,
                status=proj["status"],
                frames=[StoryboardFrame(**f) for f in stored_frames],
            )
        frames = gen_storyboard(proj, scn, body.visual_style)
        project_store.update_scenario_storyboard(project_id, scenario_id, frames)
        updated = project_store.update_project(project_id, status="STORYBOARD_READY")
        return StoryboardResponse(
            project_id=project_id,
            scenario_id=scenario_id,
            status=updated["status"],
            frames=[StoryboardFrame(**f) for f in frames],
        )

    @router.post(
        "/v1/projects/{project_id}/filming-guide",
        response_model=FilmingGuideResponse,
        tags=["Filming Guide"],
    )
    def create_filming_guide(
        project_id: str,
        body: CreateFilmingGuideRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> FilmingGuideResponse:
        proj = _get_owned_project(project_id, user)
        scn = project_store.get_scenario(project_id, body.scenario_id)
        if not scn:
            raise _api_error(status.HTTP_404_NOT_FOUND, "SCENARIO_NOT_FOUND", "선택한 시나리오가 없습니다.")

        guide_payload = build_filming_guide(proj, scn)
        target_dur = guide_payload["target_body_duration_sec"]
        shots = guide_payload["shots"]
        project_store.update_project(
            project_id,
            status="GUIDE_READY",
            selected_scenario_id=body.scenario_id,
            filming_guide=guide_payload,
        )
        return FilmingGuideResponse(
            project_id=project_id,
            status="GUIDE_READY",
            selected_scenario_id=body.scenario_id,
            target_body_duration_sec=target_dur,
            shots=[FilmingGuideShot(**s) for s in shots],
        )

    @router.post(
        "/v1/projects/{project_id}/estimate",
        response_model=EstimateResponse,
        tags=["Credits"],
    )
    def estimate_credits(
        project_id: str,
        body: EstimateRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> EstimateResponse:
        _ = _get_owned_project(project_id, user)
        hook_cr = 10 if body.resolution == "360p" else 30
        stages = [
            StageCreditItem(stage="hook_video", description="앞 훅 영상 2컷 생성 (각 5초)", estimated_credits=hook_cr),
            StageCreditItem(stage="narration_tts", description="한국어 숏폼 TTS 내레이션", estimated_credits=2),
            StageCreditItem(stage="assembly_thumbnail", description="FFmpeg 본편 연결 및 썸네일", estimated_credits=0),
        ]
        return EstimateResponse(
            project_id=project_id,
            resolution=body.resolution,
            total_estimated_credits=sum(s.estimated_credits for s in stages),
            stages=stages,
            quota=_quota(user.user_id, email=user.email),
        )

    @router.post(
        "/v1/projects/{project_id}/uploads/complete",
        response_model=CompleteUploadsResponse,
        tags=["Uploads"],
    )
    def complete_uploads(
        project_id: str,
        body: CompleteUploadsRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> CompleteUploadsResponse:
        proj = _get_owned_project(project_id, user)
        payload = validate_and_complete_uploads(
            proj,
            body.clips,
            storage=storage,
            settings=settings,
        )
        project_store.update_project(project_id, status="UPLOADS_READY", uploads=payload)
        return CompleteUploadsResponse(**payload)

    @router.post(
        "/v1/projects/{project_id}/renders",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=CreateRenderResponse,
        tags=["Generation"],
    )
    def create_render(
        project_id: str,
        body: CreateRenderRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> CreateRenderResponse:
        proj = _get_owned_project(project_id, user)
        quota_before = _quota(user.user_id, email=user.email)
        if quota_before.remaining_today <= 0:
            raise _api_error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "DAILY_QUOTA_EXCEEDED",
                f"무료 베타 일일 생성 한도({quota_before.daily_limit}회)를 모두 사용했습니다.",
                quota_before.model_dump(),
            )

        uploads = proj.get("uploads")
        if not uploads or not (uploads.get("clips") or []):
            raise _api_error(
                status.HTTP_400_BAD_REQUEST,
                "INVALID_STATE",
                "영상을 생성하기 전에 원본 본편 영상을 업로드해 주세요.",
            )

        first_clip = uploads["clips"][0]
        src_local = first_clip.get("local_path")
        src_key = first_clip.get("object_key")
        if not src_local and src_key:
            resolve_local = getattr(storage, "resolve_local_path", None)
            resolved = resolve_local(src_key) if callable(resolve_local) else None
            if resolved and resolved.exists():
                src_local = str(resolved)
        src_dur = float(uploads.get("total_duration_sec") or 12.0)

        scn_id = body.scenario_id or proj.get("selected_scenario_id")
        if body.skip_drafts and body.selected_type:
            chosen_type = body.selected_type
            spec_data = _build_default_ad_spec(
                proj,
                chosen_type,
                source_video=src_local or src_key,
                source_duration=src_dur,
                voice_id=body.voice_id,
            )
        elif scn_id:
            scn = project_store.get_scenario(project_id, scn_id)
            if not scn:
                raise _api_error(status.HTTP_404_NOT_FOUND, "SCENARIO_NOT_FOUND", "시나리오를 찾을 수 없습니다.")
            chosen_type = scn["type"]
            if is_worker_scenario(scn):
                # A·B·C 작업자 시나리오: 영상 모델 훅을 만들고(이미 있으면 재사용) 올린 본편을 뒤에 붙인다
                is_dry = bool(body.dry_run or hooks.is_dry_run())
                deducted_credits = 0 if is_dry else _charge_render_credits(user)
                jid = f"job_{uuid.uuid4().hex[:12]}"
                job_store.create_job(
                    jid,
                    project_id,
                    {
                        "pipeline": "hookpipe",
                        "scenario_id": scn_id,
                        "voice_id": body.voice_id,
                        "dry_run": is_dry,
                        "deducted_credits": deducted_credits,
                    },
                    status="QUEUED",
                    stage="QUEUED",
                    deducted_credits=deducted_credits,
                    refunded_credits=0,
                )
                project_store.record_render_usage(user.user_id, project_id, jid)
                project_store.update_project(project_id, status="RENDERING", latest_job_id=jid)
                if is_dry:
                    job_store.update_job(
                        jid, status="DRY_RUN_READY", stage="DRY_RUN_READY", artifacts={"pipeline": "hookpipe"}
                    )
                else:
                    executor.submit(
                        _run_hookpipe_render_bg,
                        project_id,
                        jid,
                        user.user_id,
                        scn,
                        body.voice_id,
                        deducted_credits=deducted_credits,
                    )
                return CreateRenderResponse(
                    project_id=project_id,
                    job_id=jid,
                    status="QUEUED",
                    selected_type=chosen_type,
                    estimated_credits=12 if body.resolution == "360p" else 32,
                    deducted_credits=deducted_credits,
                    quota=_quota(user.user_id, email=user.email),
                    expires_at=proj["expires_at"],
                )
            spec_data = dict(scn.get("ad_spec") or {})
            if not spec_data:
                spec_data = _build_default_ad_spec(
                    proj,
                    chosen_type,
                    source_video=src_local or src_key,
                    source_duration=src_dur,
                    voice_id=body.voice_id,
                )
            else:
                spec_data["source_video"] = src_local or spec_data.get("source_video") or src_key
                spec_data["source_duration"] = src_dur
        else:
            raise _api_error(
                status.HTTP_400_BAD_REQUEST,
                "INVALID_STATE",
                "scenario_id 또는 skip_drafts + selected_type을 지정해 주세요.",
            )

        tpl_path = (
            _resolve_track_a_template(spec_data.get("track_a_template_id"), project=proj)
            if (chosen_type == "A" and not body.dry_run)
            else None
        )
        deducted_credits = 0 if body.dry_run else _charge_render_credits(user)

        jid = f"job_{uuid.uuid4().hex[:12]}"
        req = CampaignRequest(
            campaign_id=project_id,
            source_video=src_local,
            source_object_key=None if src_local else src_key,
            facts_markdown=_product_to_facts_md(proj["product"]),
            spec_data=spec_data,
            track_archetype=_TRACK_BY_TYPE[chosen_type],
            resolution=body.resolution,
            clean_copy=True,
            dry_run=body.dry_run,
            skip_cross_campaign_reskin=(tpl_path is not None),
        )
        job_payload = {**req.__dict__, "deducted_credits": deducted_credits}
        job_store.create_job(
            jid,
            project_id,
            job_payload,
            status="QUEUED",
            stage="QUEUED",
            deducted_credits=deducted_credits,
            refunded_credits=0,
        )
        project_store.record_render_usage(user.user_id, project_id, jid)
        project_store.update_project(project_id, status="RENDERING", latest_job_id=jid)
        if tpl_path is not None:
            executor.submit(
                _run_track_a_template_bg,
                req,
                jid,
                tpl_path,
                src_key,
                src_dur,
                user_id=user.user_id,
                refunded_credits=deducted_credits,
            )
        else:
            executor.submit(
                _run_job_bg,
                req,
                jid,
                user_id=user.user_id,
                refunded_credits=deducted_credits,
            )

        est_cr = 12 if body.resolution == "360p" else 32
        return CreateRenderResponse(
            project_id=project_id,
            job_id=jid,
            status="QUEUED",
            selected_type=chosen_type,
            estimated_credits=est_cr,
            deducted_credits=deducted_credits,
            quota=_quota(user.user_id, email=user.email),
            expires_at=proj["expires_at"],
        )

    @router.post(
        "/v1/projects/{project_id}/renders/cancel",
        tags=["Generation"],
    )
    def cancel_render(
        project_id: str,
        body: Optional[CancelRenderRequest] = Body(default=None),
        user: AuthenticatedUser = Depends(require_user),
    ) -> Dict[str, Any]:
        proj = _get_owned_project(project_id, user)
        jid = (body.job_id if body else None) or proj.get("latest_job_id")
        refunded = 0
        was_active = False
        final_status = "CANCELED"

        if jid:
            job = job_store.get_job(jid)
            hooks.cancel_job(jid)
            if job:
                cur_status = str(job.get("status") or "")
                if cur_status in {"QUEUED", "RUNNING"}:
                    was_active = True
                    job_store.update_job(
                        jid,
                        status="CANCELED",
                        stage="CANCELED",
                        error="사용자가 생성을 중단했어요.",
                    )
                    refunded = _refund_job_credits_once(jid, user_id=user.user_id)
                    final_status = "CANCELED"
                elif cur_status == "CANCELED":
                    refunded = _refund_job_credits_once(jid, user_id=user.user_id)
                    final_status = "CANCELED"
                else:
                    final_status = cur_status

        for hk in project_store.list_hooks_for_project(project_id):
            if hk.get("status") in {"queued", "running"} and (not jid or hk.get("job_id") == jid):
                project_store.update_hook(
                    hk["hook_id"], status="canceled", error="사용자가 생성을 중단했어요."
                )

        if proj.get("status") in {"RENDERING", "HOOK_RENDERING"}:
            next_status = "UPLOADS_READY" if (proj.get("uploads") or {}).get("clips") else "STORYBOARD_READY"
            project_store.update_project(project_id, status=next_status)

        wallet = project_store.get_or_create_wallet(
            user.user_id, default_free_videos=settings.initial_free_videos
        )
        return {
            "project_id": project_id,
            "job_id": jid,
            "status": final_status,
            "canceled": was_active,
            "refunded_credits": refunded,
            "credits": wallet["credits"],
        }

    @router.delete(
        "/v1/projects/{project_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["Projects"],
    )
    def delete_project(
        project_id: str,
        user: AuthenticatedUser = Depends(require_user),
    ) -> Response:
        """내 영상에서 지우기: 만드는 중이면 먼저 멈추고(크레딧 환불은 생성 중단과 같다) 파일·기록을 모두 지운다."""
        proj = _get_owned_project(project_id, user)
        job = job_store.get_job(proj["latest_job_id"]) if proj.get("latest_job_id") else None
        if (job and str(job.get("status") or "") in {"QUEUED", "RUNNING"}) or any(
            hk.get("status") in {"queued", "running"} for hk in project_store.list_hooks_for_project(project_id)
        ):
            cancel_render(project_id, None, user)
            proj = project_store.get_project(project_id) or proj
        purge_project_data(proj, project_store, job_store, storage, settings)
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @router.get(
        "/v1/projects/{project_id}/deliverables",
        response_model=DeliverablesResponse,
        tags=["Delivery"],
    )
    def get_deliverables(
        project_id: str,
        user: AuthenticatedUser = Depends(require_user),
    ) -> DeliverablesResponse:
        proj = sync_project_status_with_job(_get_owned_project(project_id, user), job_store, project_store)
        jid = proj.get("latest_job_id")
        if not jid:
            raise _api_error(
                status.HTTP_404_NOT_FOUND,
                "NO_RENDER_JOB",
                "아직 생성된 영상 작업이 없습니다.",
            )
        job = job_store.get_job(jid)
        if not job:
            raise _api_error(status.HTTP_404_NOT_FOUND, "JOB_NOT_FOUND", "작업 정보를 찾을 수 없습니다.")

        arts = job.get("artifacts") or {}
        rendered = arts.get("rendered") or []
        first_r = rendered[0] if rendered else None

        thumbs = arts.get("thumbnails") or []
        thumb = None
        stored_thumb = proj.get("thumbnail")
        if stored_thumb is None and not thumbs and job["status"] == "QC_READY":
            sel_id = proj.get("selected_scenario_id")
            scn = project_store.get_scenario(project_id, sel_id) if sel_id else None
            stored_thumb = generate_project_thumbnail(
                proj,
                storage=storage,
                settings=settings,
                scenario=scn,
                job=job,
                prepend_cover=False,  # 사용자가 고르기 전의 기본 썸네일: 영상에는 표지를 붙이지 않는다
            )
            project_store.update_project(project_id, thumbnail=stored_thumb)
        elif (
            isinstance(stored_thumb, dict)
            and (
                not stored_thumb.get("style_preview_keys")
                or not all(k in (stored_thumb.get("style_preview_keys") or {}) for k in THUMBNAIL_STYLES)
            )
            and job["status"] == "QC_READY"
        ):
            sel_id = proj.get("selected_scenario_id")
            scn = project_store.get_scenario(project_id, sel_id) if sel_id else None
            stored_thumb = generate_project_thumbnail(
                proj,
                storage=storage,
                settings=settings,
                scenario=scn,
                job=job,
                headline_lines=stored_thumb.get("headline_lines") or None,
                badge=stored_thumb.get("badge"),
                highlight_word=stored_thumb.get("highlight_word"),
                style=normalize_thumbnail_style(stored_thumb.get("style")),
                # 시안 미리보기만 채우는 재생성: 사용자가 이미 표지를 붙였을 때만 다시 붙인다
                prepend_cover=bool(stored_thumb.get("video_with_cover_key")),
            )
            project_store.update_project(project_id, thumbnail=stored_thumb)

        video = None
        if first_r:
            lufs_obj = first_r.get("lufs") or {}
            master_ref = first_r.get("master_key") or first_r.get("master_mp4")
            clean_ref = first_r.get("clean_key") or first_r.get("clean_mp4")
            srt_ref = first_r.get("srt_key") or first_r.get("srt")
            with_cover_ref = (
                stored_thumb.get("video_with_cover_key")
                if isinstance(stored_thumb, dict)
                else None
            )
            active_video_ref = with_cover_ref or master_ref
            raw_dur = first_r.get("duration")
            extra_intro = (
                float(stored_thumb.get("cover_intro_sec") or 0.0)
                if with_cover_ref and isinstance(stored_thumb, dict)
                else 0.0
            )
            effective_dur = (
                round(float(raw_dur) + extra_intro, 3) if raw_dur is not None else None
            )
            video = DeliverableVideo(
                stream_url=resolve_media_url(active_video_ref, storage=storage, settings=settings),
                download_url=resolve_media_url(
                    active_video_ref, storage=storage, settings=settings, download=True, filename="napda_master.mp4"
                ),
                clean_download_url=resolve_media_url(
                    clean_ref, storage=storage, settings=settings, download=True, filename="napda_clean.mp4"
                ),
                srt_url=resolve_media_url(
                    srt_ref, storage=storage, settings=settings, download=True, filename="napda_subtitles.srt"
                ),
                duration_sec=effective_dur,
                width=1080,
                height=1920,
                lufs=lufs_obj.get("final_lufs"),
            )

        if isinstance(stored_thumb, dict):
            t_key = stored_thumb.get("object_key")
            img_url = resolve_media_url(t_key, storage=storage, settings=settings)
            dl_url = resolve_media_url(
                t_key, storage=storage, settings=settings, download=True, filename="cover.png"
            )
            active_style = normalize_thumbnail_style(stored_thumb.get("style"))
            cand_keys = list(stored_thumb.get("candidate_keys") or [])
            cand_urls = [
                u
                for u in (
                    resolve_media_url(k, storage=storage, settings=settings)
                    for k in cand_keys
                )
                if u
            ]
            raw_preview_keys = stored_thumb.get("style_preview_keys") or {}
            style_previews: Dict[str, str] = {}
            if isinstance(raw_preview_keys, dict):
                for st_key, obj_key in raw_preview_keys.items():
                    resolved = resolve_media_url(obj_key, storage=storage, settings=settings)
                    if resolved:
                        style_previews[str(st_key)] = resolved
            if active_style not in style_previews and img_url:
                style_previews[active_style] = img_url
            thumb = DeliverableThumbnail(
                image_url=img_url,
                download_url=dl_url,
                safe_zone_1_1_ok=stored_thumb.get("safe_zone_1_1_ok"),
                headline_lines=list(stored_thumb.get("headline_lines") or []),
                style=active_style,
                highlight_word=stored_thumb.get("highlight_word"),
                candidate_image_urls=cand_urls,
                candidate_keys=cand_keys,
                style_previews=style_previews,
            )
        elif thumbs:
            t0 = thumbs[0]
            t_ref = t0.get("url")
            img_url = resolve_media_url(t_ref, storage=storage, settings=settings)
            active_style = normalize_thumbnail_style(t0.get("style") or DEFAULT_THUMBNAIL_STYLE)
            thumb = DeliverableThumbnail(
                image_url=img_url,
                download_url=resolve_media_url(
                    t_ref, storage=storage, settings=settings, download=True, filename="cover.png"
                ),
                safe_zone_1_1_ok=t0.get("safe_zone_ok"),
                headline_lines=list(t0.get("headline_lines") or []),
                style=active_style,
                candidate_image_urls=[],
                candidate_keys=[],
                style_previews={active_style: img_url} if img_url else {},
            )
        return DeliverablesResponse(
            project_id=project_id,
            job_id=jid,
            status=job["status"],
            video=video,
            thumbnail=thumb,
            ai_disclosure=AIDisclosureInfo(),
            expires_at=proj["expires_at"],
        )

    @router.post(
        "/v1/projects/{project_id}/hooks",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=CreateHookResponse,
        tags=["Hooks"],
    )
    def create_hook(
        project_id: str,
        body: CreateHookRequest,
        background_tasks: BackgroundTasks,
        user: AuthenticatedUser = Depends(require_user),
    ) -> CreateHookResponse:
        proj = _get_owned_project(project_id, user)
        scn = project_store.get_scenario(project_id, body.scenario_id)
        if not scn:
            raise _api_error(status.HTTP_404_NOT_FOUND, "SCENARIO_NOT_FOUND", "시나리오를 찾을 수 없습니다.")
        if proj.get("selected_scenario_id") != body.scenario_id:
            raise _api_error(
                status.HTTP_409_CONFLICT,
                "INVALID_STATE",
                "선택된 시나리오만 훅 생성을 요청할 수 있습니다. 먼저 시나리오를 선택해 주세요.",
            )

        tts_payload = body.tts.model_dump()
        paid = hooks.uses_video_model(scn)
        if paid:
            # 영상 모델을 부르는 훅: 같은 시나리오·같은 목소리로 이미 만들었거나 만드는 중이면 그것을 돌려준다
            existing = hooks.find_existing_hook(project_id, body.scenario_id, tts_payload, include_active=True)
            if existing:
                return CreateHookResponse(
                    hook_id=existing["hook_id"], job_id=existing["job_id"], status=existing["status"]
                )
            quota_before = _quota(user.user_id, email=user.email)
            if quota_before.remaining_today <= 0:
                raise _api_error(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "DAILY_QUOTA_EXCEEDED",
                    f"무료 베타 일일 생성 한도({quota_before.daily_limit}회)를 모두 사용했습니다.",
                    quota_before.model_dump(),
                )

        hook_id = f"hook_{uuid.uuid4().hex[:10]}"
        job_id = f"job_{uuid.uuid4().hex[:12]}"
        out_dir = Path(settings.output_dir).resolve() / project_id / hook_id
        project_store.create_hook(
            hook_id=hook_id,
            project_id=project_id,
            user_id=user.user_id,
            scenario_id=body.scenario_id,
            job_id=job_id,
            tts=tts_payload,
            output_dir=str(out_dir),
            status="queued",
        )
        if paid:
            project_store.record_render_usage(user.user_id, project_id, job_id)
        project_store.update_project(project_id, status="HOOK_RENDERING", latest_job_id=job_id)
        background_tasks.add_task(hooks.process_hook, project_id, hook_id, scn, out_dir, tts_payload)
        return CreateHookResponse(hook_id=hook_id, job_id=job_id, status="queued")

    @router.get(
        "/v1/projects/{project_id}/hooks/{hook_id}",
        response_model=HookStatusResponse,
        tags=["Hooks"],
    )
    def get_hook(
        project_id: str,
        hook_id: str,
        user: AuthenticatedUser = Depends(require_user),
    ) -> HookStatusResponse:
        _ = _get_owned_project(project_id, user)
        hook = project_store.get_hook(project_id, hook_id)
        if not hook:
            raise _api_error(status.HTTP_404_NOT_FOUND, "HOOK_NOT_FOUND", "훅 작업을 찾을 수 없습니다.")
        return HookStatusResponse(
            hook_id=hook["hook_id"],
            status=hook["status"],
            files=HookFiles(**hook["files"]),
            output_dir=hook.get("output_dir"),
            error=hook.get("error"),
        )

    @router.get(
        "/v1/projects/{project_id}/outputs",
        response_model=OutputsResponse,
        tags=["Hooks"],
    )
    def list_outputs(
        project_id: str,
        user: AuthenticatedUser = Depends(require_user),
    ) -> OutputsResponse:
        _ = _get_owned_project(project_id, user)
        hooks = project_store.list_hooks_for_project(project_id)
        items = [
            OutputItem(
                hook_id=h["hook_id"],
                scenario_id=h.get("scenario_id"),
                output_dir=h["output_dir"],
                files=HookFiles(**(h.get("files") or {})),
                created_at=h.get("created_at"),
            )
            for h in hooks
        ]
        return OutputsResponse(project_id=project_id, outputs=items)

    def _wallet_response(user: AuthenticatedUser) -> WalletResponse:
        wallet = project_store.get_or_create_wallet(
            user.user_id, default_free_videos=settings.initial_free_videos
        )
        return WalletResponse(
            credits=wallet["credits"],
            has_free_video=wallet["has_free_video"],
            free_videos_remaining=wallet["free_videos_remaining"],
            is_internal=_is_internal_user(user),
        )

    @router.get("/v1/billing/config", response_model=BillingConfigResponse, tags=["Billing"])
    def get_billing_config() -> BillingConfigResponse:
        packages = get_credit_packages(settings)
        client_token = (settings.paddle_client_token or "").strip() or None
        api_key_ready = bool((settings.paddle_api_key or "").strip())
        has_price = any(p.paddle_price_id for p in packages)
        enabled = bool(api_key_ready and client_token and has_price)
        return BillingConfigResponse(
            provider="paddle",
            environment=settings.paddle_environment,
            enabled=enabled,
            client_token=client_token,
            credits_per_video=settings.credits_per_video,
            packages=[
                CreditPackageResponse(
                    id=p.id,  # type: ignore[arg-type]
                    credits=p.credits,
                    price=p.price,
                    currency=p.currency,
                    is_popular=p.is_popular,
                    paddle_price_id=p.paddle_price_id,
                )
                for p in packages
            ],
        )

    @router.get("/v1/billing/wallet", response_model=WalletResponse, tags=["Billing"])
    def get_wallet(user: AuthenticatedUser = Depends(require_user)) -> WalletResponse:
        return _wallet_response(user)

    @router.post("/v1/billing/checkout", response_model=CreateCheckoutResponse, tags=["Billing"])
    def create_billing_checkout(
        body: CreateCheckoutRequest,
        user: AuthenticatedUser = Depends(require_user),
    ) -> CreateCheckoutResponse:
        packages = {p.id: p for p in get_credit_packages(settings)}
        pkg = packages.get(body.package_id)
        if not pkg:
            raise _api_error(status.HTTP_404_NOT_FOUND, "PACKAGE_NOT_FOUND", "크레딧 묶음을 찾을 수 없습니다.")

        client_token = (settings.paddle_client_token or "").strip()
        api_key = (settings.paddle_api_key or "").strip()
        if not client_token or not pkg.paddle_price_id or (not api_key and paddle_client is None):
            raise _api_error(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "BILLING_NOT_CONFIGURED",
                "Paddle Sandbox 결제 설정이 아직 완료되지 않았습니다.",
            )

        order_id = f"ord_{uuid.uuid4().hex[:12]}"
        try:
            txn = paddle.create_transaction(
                price_id=pkg.paddle_price_id,
                custom_data={
                    "order_id": order_id,
                    "user_id": user.user_id,
                    "package_id": pkg.id,
                    "credits": pkg.credits,
                },
                customer_email=user.email,
            )
        except PaddleApiError as exc:
            raise _api_error(exc.status_code, "PADDLE_API_ERROR", str(exc), exc.detail) from exc

        txn_id = str(txn["id"])
        checkout_obj = txn.get("checkout")
        checkout_url = checkout_obj.get("url") if isinstance(checkout_obj, dict) else None
        order = project_store.create_billing_order(
            order_id=order_id,
            user_id=user.user_id,
            package_id=pkg.id,
            credits=pkg.credits,
            amount_krw=pkg.price,
            currency=pkg.currency,
            paddle_price_id=pkg.paddle_price_id,
            paddle_transaction_id=txn_id,
        )
        return CreateCheckoutResponse(
            order_id=order["order_id"],
            package_id=order["package_id"],
            credits=order["credits"],
            amount_krw=order["amount_krw"],
            currency=order["currency"],
            paddle_environment=settings.paddle_environment,
            paddle_client_token=client_token,
            paddle_price_id=pkg.paddle_price_id,
            paddle_transaction_id=txn_id,
            checkout_url=checkout_url,
            customer_email=user.email,
            status=order["status"],
        )

    @router.get("/v1/billing/orders/{order_id}", response_model=BillingOrderStatusResponse, tags=["Billing"])
    def get_billing_order(
        order_id: str,
        sync: bool = Query(default=True),
        user: AuthenticatedUser = Depends(require_user),
    ) -> BillingOrderStatusResponse:
        order = project_store.get_billing_order(order_id, user_id=user.user_id)
        if not order:
            raise _api_error(status.HTTP_404_NOT_FOUND, "ORDER_NOT_FOUND", "결제 주문을 찾을 수 없습니다.")

        if (
            order["status"] == "pending"
            and sync
            and order.get("paddle_transaction_id")
            and ((settings.paddle_api_key or "").strip() or paddle_client is not None)
        ):
            try:
                txn = paddle.get_transaction(order["paddle_transaction_id"])
            except PaddleApiError:
                txn = None
            if isinstance(txn, dict):
                custom_data = txn.get("custom_data") if isinstance(txn.get("custom_data"), dict) else {}
                custom_oid = custom_data.get("order_id") if custom_data else None
                txn_status = str(txn.get("status") or "").lower()
                if custom_oid in (None, order["order_id"]):
                    if txn_status in {"completed", "paid"}:
                        updated, _, _ = project_store.complete_billing_order_atomic(
                            order_id=order["order_id"],
                            paddle_transaction_id=order["paddle_transaction_id"],
                            default_free_videos=settings.initial_free_videos,
                        )
                        if updated:
                            order = updated
                    elif txn_status == "canceled":
                        updated = project_store.mark_billing_order_status(
                            order_id=order["order_id"],
                            status="canceled",
                        )
                        if updated:
                            order = updated

        return BillingOrderStatusResponse(
            order_id=order["order_id"],
            package_id=order["package_id"],
            credits=order["credits"],
            amount_krw=order["amount_krw"],
            status=order["status"],
            paddle_transaction_id=order.get("paddle_transaction_id"),
            wallet=_wallet_response(user),
            completed_at=order.get("completed_at"),
        )

    @router.post("/v1/billing/webhooks/paddle", response_model=PaddleWebhookAckResponse, tags=["Billing"])
    async def handle_paddle_webhook(
        request: Request,
        paddle_signature: Optional[str] = Header(default=None, alias="Paddle-Signature"),
    ) -> PaddleWebhookAckResponse:
        secret = (settings.paddle_webhook_secret or "").strip()
        if not secret:
            raise _api_error(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "WEBHOOK_NOT_CONFIGURED",
                "Paddle 웹훅 시크릿이 설정되지 않았습니다.",
            )

        raw_body = await request.body()
        if not verify_paddle_webhook_signature(
            raw_body,
            paddle_signature,
            secret,
            tolerance_sec=settings.paddle_webhook_tolerance_sec,
        ):
            raise _api_error(
                status.HTTP_401_UNAUTHORIZED,
                "INVALID_WEBHOOK_SIGNATURE",
                "Paddle 웹훅 서명 검증에 실패했습니다.",
            )

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception as exc:
            raise _api_error(status.HTTP_400_BAD_REQUEST, "INVALID_JSON", "잘못된 JSON 본문입니다.") from exc

        event_id = payload.get("event_id")
        event_type = payload.get("event_type")
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        txn_id = data.get("id")
        custom_data = data.get("custom_data") if isinstance(data.get("custom_data"), dict) else {}
        order_id = custom_data.get("order_id")
        raw_text = raw_body.decode("utf-8", errors="replace")

        if event_type in {"transaction.completed", "transaction.paid"}:
            updated, credited, _ = project_store.complete_billing_order_atomic(
                order_id=order_id,
                paddle_transaction_id=txn_id,
                event_id=event_id,
                event_type=event_type,
                payload_json=raw_text,
                default_free_videos=settings.initial_free_videos,
            )
            return PaddleWebhookAckResponse(
                received=True,
                event_id=event_id,
                event_type=event_type,
                credited=credited,
                order_id=(updated or {}).get("order_id") or order_id,
            )

        if event_type in {"transaction.payment_failed", "transaction.canceled"}:
            target_status = "failed" if event_type == "transaction.payment_failed" else "canceled"
            updated = project_store.mark_billing_order_status(
                order_id=order_id,
                paddle_transaction_id=txn_id,
                status=target_status,
                event_id=event_id,
                event_type=event_type,
                payload_json=raw_text,
            )
            return PaddleWebhookAckResponse(
                received=True,
                event_id=event_id,
                event_type=event_type,
                credited=False,
                order_id=(updated or {}).get("order_id") or order_id,
            )

        return PaddleWebhookAckResponse(
            received=True,
            event_id=event_id,
            event_type=event_type,
            credited=False,
            order_id=order_id,
        )

    return router
