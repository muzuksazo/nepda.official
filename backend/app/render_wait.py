"""사용자가 실제로 기다린 영상 생성 시간(만들기 시작 → 완성)의 집계.

AI 호출 지연의 합(``api_usage_events.latency_ms``)과는 다른 값이다. 이쪽은 대기열, 올린 영상 처리,
FFmpeg 편집, 저장소 올리기까지 포함한 벽시계 시간이다.
"""
from __future__ import annotations

import math
from datetime import datetime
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
