from __future__ import annotations

import calendar
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

try:
    import feedparser  # type: ignore
except ImportError:  # pragma: no cover - optional local fallback
    feedparser = None

try:
    import trafilatura  # type: ignore
except ImportError:  # pragma: no cover
    trafilatura = None

try:
    from bs4 import BeautifulSoup  # type: ignore
except ImportError:  # pragma: no cover
    BeautifulSoup = None

from .settings import Settings


TRACKING_KEYS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "gclid", "fbclid"}


def normalize_url(url: str) -> str:
    parts = urlsplit(url.strip())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in TRACKING_KEYS]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(query), ""))


def parse_date(value: Any) -> Optional[datetime]:
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    try:
        parsed = parsedate_to_datetime(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        pass
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _entry_date(entry: Any) -> Optional[datetime]:
    for key in ("published", "updated", "created", "pubDate"):
        value = entry.get(key) if hasattr(entry, "get") else None
        date = parse_date(value)
        if date:
            return date
    for key in ("published_parsed", "updated_parsed"):
        value = entry.get(key) if hasattr(entry, "get") else None
        if value:
            return datetime.fromtimestamp(calendar.timegm(value), tz=timezone.utc)
    return None


def fetch_bytes(url: str, settings: Settings) -> bytes:
    request = Request(url, headers={"User-Agent": settings.fetch_user_agent, "Accept": "application/rss+xml, application/atom+xml, text/xml, text/html;q=0.9"})
    with urlopen(request, timeout=settings.fetch_timeout_seconds) as response:
        chunks: List[bytes] = []
        size = 0
        while True:
            chunk = response.read(64 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > settings.max_article_bytes:
                raise ValueError("response exceeded MAX_ARTICLE_BYTES")
            chunks.append(chunk)
        return b"".join(chunks)


def parse_feed(payload: bytes) -> Iterable[Dict[str, Any]]:
    if feedparser:
        parsed = feedparser.parse(payload)
        for entry in parsed.entries:
            yield {
                "title": unescape(str(entry.get("title", "")).strip()),
                "url": str(entry.get("link", "")).strip(),
                "summary": unescape(re.sub(r"<[^>]+>", " ", str(entry.get("summary", "")))).strip(),
                "published_at": _entry_date(entry),
            }
        return
    # A small XML fallback keeps local source discovery useful before optional dependencies install.
    import xml.etree.ElementTree as ET

    root = ET.fromstring(payload)
    for item in root.findall(".//item"):
        def text(name: str) -> str:
            node = item.find(name)
            return (node.text or "").strip() if node is not None else ""

        yield {"title": unescape(text("title")), "url": text("link"), "summary": unescape(re.sub(r"<[^>]+>", " ", text("description"))).strip(), "published_at": parse_date(text("pubDate"))}


def extract_html(payload: bytes, url: str) -> Dict[str, str]:
    decoded = payload.decode("utf-8", errors="replace")
    title = ""
    if BeautifulSoup:
        soup = BeautifulSoup(decoded, "html.parser")
        title_node = soup.find("meta", attrs={"property": "og:title"}) or soup.find("title")
        title = str(title_node.get("content") if getattr(title_node, "get", None) and title_node.get("content") else title_node.get_text(" ", strip=True) if title_node else "")
    if trafilatura:
        text = trafilatura.extract(decoded, url=url, include_comments=False, include_tables=False) or ""
    elif BeautifulSoup:
        for node in BeautifulSoup(decoded, "html.parser")(["script", "style", "noscript"]):
            node.decompose()
        text = BeautifulSoup(decoded, "html.parser").get_text(" ", strip=True)
    else:
        text = re.sub(r"<[^>]+>", " ", decoded)
        text = re.sub(r"\s+", " ", unescape(text)).strip()
    return {"title": title.strip(), "text": re.sub(r"\s+", " ", text).strip()}


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def simhash(text: str) -> str:
    tokens = re.findall(r"[\w\u4e00-\u9fff]{2,}", text.lower())
    if not tokens:
        return "0" * 16
    vector = [0] * 64
    for token in tokens:
        digest = int(hashlib.blake2b(token.encode("utf-8"), digest_size=8).hexdigest(), 16)
        for bit in range(64):
            vector[bit] += 1 if digest & (1 << bit) else -1
    result = 0
    for bit, score in enumerate(vector):
        if score >= 0:
            result |= 1 << bit
    return f"{result:016x}"


def infer_language(text: str, fallback: str = "en") -> str:
    if not text:
        return fallback
    chinese = len(re.findall(r"[\u4e00-\u9fff]", text))
    letters = len(re.findall(r"[A-Za-z\u4e00-\u9fff]", text))
    return "zh" if letters and chinese / letters > 0.15 else fallback


def archive_paths(settings: Settings, fetched_at: datetime, source_slug: str, article_key: str) -> Dict[str, Path]:
    day = fetched_at.astimezone(timezone.utc)
    root = settings.archive_root / "raw-html" / f"{day.year:04d}" / f"{day.month:02d}" / f"{day.day:02d}" / source_slug
    clean_root = settings.archive_root / "clean-text" / f"{day.year:04d}" / f"{day.month:02d}" / f"{day.day:02d}" / source_slug
    return {"raw": root / f"{article_key}.html", "clean": clean_root / f"{article_key}.txt"}
