"""검색·공유에 쓰이는 프론트 정적 자산(메타 태그, 파비콘, 공유 이미지, robots, sitemap) 점검."""

from __future__ import annotations

import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
FRONTEND = ROOT / "frontend"
PUBLIC = FRONTEND / "public"
SITE = "https://napda.vercel.app"

# 확인되지 않은 효과·수치 주장은 검색·공유 문구에도 쓰지 않는다 (CLAUDE.md 절대 규칙 1)
BANNED = ["100%", "완벽", "기적", "국내 최초", "1위", "보장", "무료", "할인"]


def _meta(html: str, attr: str, key: str) -> str:
    match = re.search(rf'<meta\s+{attr}="{re.escape(key)}"\s+content="([^"]*)"', html, flags=re.S)
    return match.group(1) if match else ""


class TestFrontendSeoAssets(unittest.TestCase):
    def setUp(self) -> None:
        self.html = (FRONTEND / "index.html").read_text(encoding="utf-8")

    def test_index_has_search_and_share_meta(self) -> None:
        title = re.search(r"<title>(.*?)</title>", self.html, flags=re.S)
        self.assertIsNotNone(title)
        self.assertIn("냅다", title.group(1))
        description = _meta(self.html, "name", "description")
        self.assertGreaterEqual(len(description), 40)
        self.assertLessEqual(len(description), 160)
        self.assertIn(f'<link rel="canonical" href="{SITE}/"', self.html)
        for key in ("og:title", "og:description", "og:image", "og:url", "og:type", "og:locale"):
            self.assertTrue(_meta(self.html, "property", key), key)
        self.assertEqual(_meta(self.html, "property", "og:image"), f"{SITE}/og-image.png")
        self.assertEqual(_meta(self.html, "name", "twitter:card"), "summary_large_image")
        self.assertNotIn("favicon.svg", self.html)

    def test_copy_makes_no_unverified_claims(self) -> None:
        texts = [
            _meta(self.html, "name", "description"),
            _meta(self.html, "property", "og:title"),
            _meta(self.html, "property", "og:description"),
            _meta(self.html, "name", "twitter:description"),
            (PUBLIC / "manifest.webmanifest").read_text(encoding="utf-8"),
        ]
        for text in texts:
            for word in BANNED:
                self.assertNotIn(word, text)
        # 구조화 데이터도 같은 문구만 쓴다
        ld = re.search(r'<script type="application/ld\+json">(.*?)</script>', self.html, flags=re.S)
        self.assertIsNotNone(ld)
        data = json.loads(ld.group(1))
        self.assertEqual(data["url"], f"{SITE}/")
        self.assertNotIn("offers", data)
        self.assertNotIn("aggregateRating", data)

    def test_icons_and_share_image_have_expected_sizes(self) -> None:
        expected = {
            "favicon-32.png": (32, 32),
            "apple-touch-icon.png": (180, 180),
            "icon-192.png": (192, 192),
            "icon-512.png": (512, 512),
            "og-image.png": (1200, 630),
        }
        for name, size in expected.items():
            with Image.open(PUBLIC / name) as im:
                self.assertEqual(im.size, size, name)
        with Image.open(PUBLIC / "favicon.ico") as ico:
            self.assertEqual(ico.format, "ICO")
        # 기본 템플릿 아이콘이 다시 들어오지 않게 한다
        self.assertFalse((PUBLIC / "favicon.svg").exists())
        manifest = json.loads((PUBLIC / "manifest.webmanifest").read_text(encoding="utf-8"))
        for icon in manifest["icons"]:
            self.assertTrue((PUBLIC / icon["src"].lstrip("/")).is_file(), icon["src"])

    def test_robots_and_sitemap(self) -> None:
        robots = (PUBLIC / "robots.txt").read_text(encoding="utf-8")
        self.assertIn("Disallow: /admin", robots)
        self.assertIn(f"Sitemap: {SITE}/sitemap.xml", robots)
        ns = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [el.text for el in ET.parse(PUBLIC / "sitemap.xml").getroot().findall("s:url/s:loc", ns)]
        self.assertIn(f"{SITE}/", locs)
        for loc in locs:
            path = loc.removeprefix(SITE).lstrip("/")
            if path:
                self.assertTrue((PUBLIC / path).is_file(), loc)

    def test_staging_and_admin_are_not_indexed(self) -> None:
        config = json.loads((FRONTEND / "vercel.json").read_text(encoding="utf-8"))
        rules = config.get("headers") or []
        noindex = [
            r
            for r in rules
            if any(h["key"] == "X-Robots-Tag" and "noindex" in h["value"] for h in r.get("headers", []))
        ]
        hosts = [cond["value"] for r in noindex for cond in r.get("has", []) if cond.get("type") == "host"]
        self.assertIn("napda-staging.vercel.app", hosts)
        self.assertTrue(any(r["source"].startswith("/admin") for r in noindex))


if __name__ == "__main__":
    unittest.main()
