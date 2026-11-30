"""구경하기·로그인 카드용 작은 표지(WebP).

표지 원본(cover.png)은 1080px PNG라 장당 1~2.5MB다. 목록 화면은 폭 720px WebP면 충분하므로
원본 옆에 `cover_card.webp`를 만들어 두고 목록에는 그 주소를 준다.
"""

from __future__ import annotations

import logging
import tempfile
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from PIL import Image

logger = logging.getLogger(__name__)

CARD_WIDTH = 720
CARD_QUALITY = 78
CARD_SUFFIX = "cover_card.webp"

_pending: set[str] = set()
_pending_lock = threading.Lock()


def card_key_for(cover_key: str) -> str:
    """`.../cover.png` → `.../cover_card.webp` (같은 폴더)."""
    parent = cover_key.rsplit("/", 1)[0] if "/" in cover_key else ""
    return f"{parent}/{CARD_SUFFIX}" if parent else CARD_SUFFIX


def make_card_thumbnail(storage: Any, cover_key: str) -> Optional[str]:
    """원본 표지를 내려받아 작은 WebP를 올리고 그 키를 돌려준다. 실패하면 None."""
    if storage is None:
        return None
    card_key = card_key_for(cover_key)
    try:
        with tempfile.TemporaryDirectory(prefix="card_thumb_") as tmp:
            src = Path(tmp) / "cover"
            dst = Path(tmp) / CARD_SUFFIX
            storage.download_file(cover_key, src)
            with Image.open(src) as im:
                im = im.convert("RGB")
                if im.width > CARD_WIDTH:
                    h = round(im.height * CARD_WIDTH / im.width)
                    im = im.resize((CARD_WIDTH, h), Image.LANCZOS)
                im.save(dst, "WEBP", quality=CARD_QUALITY, method=4)
            storage.upload_file(dst, card_key)
        return card_key
    except Exception as exc:
        logger.warning("card thumbnail failed for %s: %s", cover_key, exc)
        return None


def schedule_card_job(cover_key: str, job: Callable[[], None]) -> None:
    """요청을 막지 않고 뒤에서 한 번만 실행한다(같은 표지로 겹쳐 돌지 않게)."""
    if not cover_key:
        return
    with _pending_lock:
        if cover_key in _pending:
            return
        _pending.add(cover_key)

    def _run() -> None:
        try:
            job()
        finally:
            with _pending_lock:
                _pending.discard(cover_key)

    threading.Thread(target=_run, name="card-thumb", daemon=True).start()
