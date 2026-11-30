"""사용자가 실제로 기다린 영상 생성 시간(만들기 시작 → 완성)의 집계.

AI 호출 지연의 합(``api_usage_events.latency_ms``)과는 다른 값이다. 이쪽은 대기열, 올린 영상 처리,
FFmpeg 편집, 저장소 올리기까지 포함한 벽시계 시간이다.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, List, Optional

TRACK_LABELS = [
    ("ALL", "전체"),
    ("A", "A안"),
    ("B", "B안"),
    ("C", "C안"),
    ("OTHER", "그 밖"),
]

# 표본이 이보다 적으면 화면 안내 문구에 쓰기에는 근거가 약하다고 표시한다.
MIN_SAMPLES_FOR_GUIDANCE = 5


def _parse(iso: Any) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return None


def _percentile(sorted_vals: List[float], pct: float) -> float:
    """가장 가까운 순위 방식. 표본이 적을 때 없는 값을 지어내지 않는다."""
    if not sorted_vals:
        return 0.0
    rank = max(1, math.ceil(pct / 100.0 * len(sorted_vals)))
    return sorted_vals[min(rank, len(sorted_vals)) - 1]


def _stats(waits: List[float], approx_count: int) -> Dict[str, Any]:
    vals = sorted(waits)
    n = len(vals)
    return {
        "count": n,
        "approx_count": approx_count,
        "avg_sec": round(sum(vals) / n, 1),
        "median_sec": round(_percentile(vals, 50), 1),
        "p90_sec": round(_percentile(vals, 90), 1),
        "min_sec": round(vals[0], 1),
        "max_sec": round(vals[-1], 1),
        "enough_samples": n >= MIN_SAMPLES_FOR_GUIDANCE,
    }


def summarize_render_waits(
    rows: Iterable[Dict[str, Any]],
    *,
    track_of: Callable[[Dict[str, Any]], str],
    outcomes: Optional[Dict[str, int]] = None,
    recent_limit: int = 20,
) -> Dict[str, Any]:
    """완성된 생성 작업 목록을 유형별 대기 시간 통계로 바꾼다."""
    buckets: Dict[str, List[float]] = {}
    approx: Dict[str, int] = {}
    recent: List[Dict[str, Any]] = []
    for row in rows:
        started = _parse(row.get("created_at"))
        finished = _parse(row.get("completed_at"))
        if started is None or finished is None:
            continue
        wait = (finished - started).total_seconds()
        if wait <= 0:
            continue
        track = track_of(row)
        if track not in {"A", "B", "C"}:
            track = "OTHER"
        is_approx = bool(row.get("approx"))
        for key in ("ALL", track):
            buckets.setdefault(key, []).append(wait)
            approx[key] = approx.get(key, 0) + (1 if is_approx else 0)
        if len(recent) < recent_limit:
            recent.append(
                {
                    "job_id": row.get("id"),
                    "project_id": row.get("project_id"),
                    "track": track,
                    "started_at": row.get("created_at"),
                    "completed_at": row.get("completed_at"),
                    "wait_sec": round(wait, 1),
                    "approx": is_approx,
                }
            )

    by_track = [
        {"track": key, "label": label, **_stats(buckets[key], approx.get(key, 0))}
        for key, label in TRACK_LABELS
        if buckets.get(key)
    ]
    outcomes = outcomes or {}
    return {
        "by_track": by_track,
        "recent": recent,
        "outcomes": {
            "completed": int(outcomes.get("QC_READY", 0)),
            "failed": int(outcomes.get("FAILED", 0)),
            "canceled": int(outcomes.get("CANCELED", 0)),
            "in_progress": int(outcomes.get("QUEUED", 0)) + int(outcomes.get("RUNNING", 0)),
        },
        "min_samples_for_guidance": MIN_SAMPLES_FOR_GUIDANCE,
    }


DEFAULT_ESTIMATE_LABEL = "보통 5~10분"


def _minutes_label(median_sec: float, p90_sec: float) -> str:
    """중앙값~90번째 백분위를 분 단위 문구로 바꾼다. 낮은 쪽은 내리고 높은 쪽은 올려 좁게 약속하지 않는다."""
    low = max(1, int(median_sec // 60))
    high = max(low, int(math.ceil(p90_sec / 60.0)))
    if high == low:
        return f"보통 {low}분쯤"
    return f"보통 {low}~{high}분"


def render_estimate(summary: Optional[Dict[str, Any]], hook_type: Optional[str] = None) -> Dict[str, Any]:
    """사용자 화면에 보여 줄 예상 생성 시간.

    고른 유형의 실측 표본이 충분하면 그 값을, 아니면 전체 실측을, 그것도 부족하면 고정 문구를 쓴다.
    근거가 무엇인지(``source``)를 함께 돌려준다.
    """
    tracks = {row["track"]: row for row in ((summary or {}).get("by_track") or [])}
    wanted = str(hook_type or "").strip().upper()
    for key, source in ((wanted, "measured_type"), ("ALL", "measured_all")):
        row = tracks.get(key) if key else None
        if row and row.get("enough_samples"):
            return {
                "label": _minutes_label(float(row["median_sec"]), float(row["p90_sec"])),
                "source": source,
                "median_sec": float(row["median_sec"]),
                "p90_sec": float(row["p90_sec"]),
                "sample_count": int(row["count"]),
            }
    return {
        "label": DEFAULT_ESTIMATE_LABEL,
        "source": "default",
        "median_sec": None,
        "p90_sec": None,
        "sample_count": int((tracks.get("ALL") or {}).get("count") or 0),
    }


def collect_render_waits(
    job_store: Any,
    project_store: Any,
    *,
    days: int = 30,
    exact_only: bool = False,
) -> Dict[str, Any]:
    """저장소에서 완성 작업을 읽어 유형별 대기 시간 통계를 만든다. 어드민 표와 사용자 화면 예상 시간이 함께 쓴다.

    ``exact_only`` 면 완성 시각이 따로 적힌 작업만 쓴다(사용자에게 보여 줄 값에는 추정을 섞지 않는다).
    """
    since_iso = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
    type_cache: Dict[str, str] = {}

    def track_of(row: Dict[str, Any]) -> str:
        payload = row.get("payload") or {}
        # 본편 편집 경로는 트랙 이름("A_bgrade_reversal" 등)을 작업에 직접 적어 둔다
        archetype = str(payload.get("track_archetype") or "").strip().upper()
        if archetype[:2] in {"A_", "B_", "C_"}:
            return archetype[0]
        scn_id = str(payload.get("scenario_id") or "")
        project_id = str(row.get("project_id") or "")
        if not scn_id or not project_id:
            return "OTHER"
        key = f"{project_id}/{scn_id}"
        if key not in type_cache:
            try:
                scn = project_store.get_scenario(project_id, scn_id)
            except Exception:
                scn = None
            type_cache[key] = str((scn or {}).get("type") or "OTHER").upper()
        return type_cache[key]

    rows = job_store.list_render_waits(since_iso=since_iso)
    if exact_only:
        rows = [r for r in rows if not r.get("approx")]
    return summarize_render_waits(
        rows,
        track_of=track_of,
        outcomes=job_store.count_render_outcomes(since_iso=since_iso),
    )
