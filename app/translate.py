from __future__ import annotations

import json
import hashlib
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Article, Event, Translation, utcnow
from .settings import Settings


def chinese_ratio(text: str) -> float:
    chars = re.findall(r"[A-Za-z\u4e00-\u9fff]", text or "")
    return len(re.findall(r"[\u4e00-\u9fff]", text or "")) / max(1, len(chars))


def _google_translate(text: str, settings: Settings) -> str:
    query = urllib.parse.urlencode({"client": "gtx", "sl": "auto", "tl": "zh-CN", "dt": "t", "q": text[:4500]})
    request = urllib.request.Request(
        "https://translate.googleapis.com/translate_a/single?" + query,
        headers={"User-Agent": settings.fetch_user_agent, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=settings.translation_timeout_seconds) as response:
        payload = json.loads(response.read().decode("utf-8"))
    parts = payload[0] if isinstance(payload, list) else []
    return "".join(str(part[0]) for part in parts if isinstance(part, list) and part and part[0]).strip()


def translate_text(text: Optional[str], settings: Settings, session: Optional[Session] = None) -> str:
    text = (text or "").strip()
    if not text or chinese_ratio(text) >= 0.15 or not settings.translation_enabled:
        return text
    source_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if session:
        cached = session.scalar(select(Translation).where(Translation.source_hash == source_hash, Translation.target_lang == "zh-CN"))
        if cached:
            return cached.translated_text
    try:
        # The local first version uses a keyless translation endpoint so it can
        # produce a Chinese snapshot before an AI Gateway key is configured.
        # The cache makes the endpoint a one-time import dependency.
        translated = _google_translate(text, settings) or text
    except Exception:
        translated = text
    if session and translated != text:
        session.add(Translation(source_hash=source_hash, target_lang="zh-CN", source_text=text, translated_text=translated, provider=settings.translation_provider))
        session.flush()
    return translated


def translate_article(session: Session, article: Article, settings: Settings) -> bool:
    metadata = json.loads(article.metadata_json or "{}")
    changed = False
    title_zh = translate_text(article.title, settings, session)
    summary_zh = translate_text(article.summary, settings, session)
    if title_zh and metadata.get("title_zh") != title_zh:
        metadata["title_zh"] = title_zh
        changed = True
    if summary_zh and metadata.get("summary_zh") != summary_zh:
        metadata["summary_zh"] = summary_zh
        changed = True
    metadata["translation"] = {"target": "zh-CN", "provider": settings.translation_provider, "updated_at": utcnow().isoformat()}
    article.metadata_json = json.dumps(metadata, ensure_ascii=False)
    return changed


def translate_existing(limit: int = 200, settings: Optional[Settings] = None) -> int:
    from .database import SessionLocal, init_db

    if settings is None:
        from .settings import get_settings
        settings = get_settings()
    init_db()
    session = SessionLocal()
    count = 0
    try:
        articles = list(session.scalars(select(Article).order_by(Article.id).limit(limit)))
        events = list(session.scalars(select(Event).order_by(Event.id).limit(limit)))
        cached = {item.source_text: item.translated_text for item in session.scalars(select(Translation).where(Translation.target_lang == "zh-CN"))}
        texts = []
        for article in articles:
            texts.extend([article.title, article.summary or ""])
        for event in events:
            texts.extend([event.title, event.summary or ""])
        unique = [text for text in dict.fromkeys(texts) if text and chinese_ratio(text) < 0.15 and text not in cached]
        with ThreadPoolExecutor(max_workers=6) as executor:
            futures = {executor.submit(translate_text, text, settings): text for text in unique}
            for future in as_completed(futures):
                source = futures[future]
                translated = future.result()
                cached[source] = translated
        for source, translated in list(cached.items()):
            if source and translated != source and not session.scalar(select(Translation).where(Translation.source_text == source, Translation.target_lang == "zh-CN")):
                session.add(Translation(source_hash=hashlib.sha256(source.encode("utf-8")).hexdigest(), target_lang="zh-CN", source_text=source, translated_text=translated, provider=settings.translation_provider))
        session.flush()
        for article in articles:
            metadata = json.loads(article.metadata_json or "{}")
            title_zh, summary_zh = cached.get(article.title, article.title), cached.get(article.summary or "", article.summary or "")
            if metadata.get("title_zh") != title_zh or metadata.get("summary_zh") != summary_zh:
                count += 1
            metadata.update({"title_zh": title_zh, "summary_zh": summary_zh, "translation": {"target": "zh-CN", "provider": settings.translation_provider, "updated_at": utcnow().isoformat()}})
            article.metadata_json = json.dumps(metadata, ensure_ascii=False)
        for event in events:
            title_zh, summary_zh = cached.get(event.title, event.title), cached.get(event.summary or "", event.summary or "")
            if event.title_zh != title_zh:
                count += 1
            event.title_zh, event.summary_zh = title_zh, summary_zh
        session.commit()
        return count
    finally:
        session.close()
