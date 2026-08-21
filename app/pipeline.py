from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import yaml
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .database import SessionLocal, init_db
from .feeds import archive_paths, content_hash, extract_html, fetch_bytes, infer_language, normalize_url, parse_feed, simhash
from .models import Article, Brief, BriefItem, Event, EventArticle, Source, utcnow
from .settings import Settings, get_settings


TAG_RULES = {
    "technology": ["ai", "artificial intelligence", "chip", "semiconductor", "芯片", "人工智能"],
    "economy": ["economy", "inflation", "market", "trade", "经济", "通胀", "贸易"],
    "security": ["war", "military", "missile", "sanction", "战争", "军事", "制裁"],
    "climate": ["climate", "weather", "flood", "carbon", "气候", "洪水"],
    "politics": ["election", "government", "parliament", "president", "选举", "政府", "总统"],
    "public-health": ["health", "disease", "virus", "疫情", "疾病", "病毒"],
}


def load_source_definitions(path: Path) -> List[Dict[str, Any]]:
    payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return list(payload.get("sources", []))


def sync_sources(session: Session, settings: Settings) -> List[Source]:
    definitions = load_source_definitions(settings.sources_file)
    result: List[Source] = []
    for item in definitions:
        source = session.scalar(select(Source).where(Source.slug == item["slug"]))
        if not source:
            source = Source(slug=item["slug"], name=item["name"], region=item["region"], language=item.get("language", "en"), feed_url=item["feed_url"])
            session.add(source)
        source.name = item["name"]
        source.region = item["region"]
        source.language = item.get("language", "en")
        source.feed_url = item["feed_url"]
        source.homepage_url = item.get("homepage_url")
        source.priority = int(item.get("priority", 50))
        source.enabled = bool(item.get("enabled", True))
        result.append(source)
    session.commit()
    return result


def tags_for(text: str) -> List[str]:
    lowered = text.lower()
    return sorted({tag for tag, keywords in TAG_RULES.items() if any(keyword.lower() in lowered for keyword in keywords)})


def title_tokens(title: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]{3,}|[\u4e00-\u9fff]{2,}", title.lower()) if token not in {"news", "says", "said"}}


def similarity(a: str, b: str) -> float:
    left, right = title_tokens(a), title_tokens(b)
    if not left or not right:
        return 0.0
    return len(left & right) / max(1, len(left | right))


def event_public_id(when: datetime, ordinal: int) -> str:
    return f"EVT-{when.astimezone(timezone.utc):%Y%m%d}-{ordinal:04d}"


def _article_key(url: str, title: str) -> str:
    return content_hash(normalize_url(url) + "\n" + title)[:24]


def _save_archive(settings: Settings, source: Source, article_key: str, fetched_at: datetime, raw: bytes, clean: str) -> Tuple[str, str]:
    paths = archive_paths(settings, fetched_at, source.slug, article_key)
    paths["raw"].parent.mkdir(parents=True, exist_ok=True)
    paths["clean"].parent.mkdir(parents=True, exist_ok=True)
    paths["raw"].write_bytes(raw)
    paths["clean"].write_text(clean, encoding="utf-8")
    return str(paths["raw"].relative_to(settings.archive_root)), str(paths["clean"].relative_to(settings.archive_root))


def ingest_sources(limit: int = 40, settings: Optional[Settings] = None) -> Dict[str, int]:
    settings = settings or get_settings()
    init_db()
    session = SessionLocal()
    sources = sync_sources(session, settings)
    fetched = created = failed = 0
    per_source_limit = max(1, limit // max(1, len([source for source in sources if source.enabled])))
    try:
        for source in sources:
            if not source.enabled or fetched >= limit:
                continue
            try:
                feed_payload = fetch_bytes(source.feed_url, settings)
                # Keep the first snapshot geographically balanced instead of consuming
                # the whole limit from whichever source appears first in YAML.
                entries = list(parse_feed(feed_payload))[:per_source_limit]
                for entry in entries:
                    url = normalize_url(entry.get("url", ""))
                    title = (entry.get("title") or "").strip()
                    if not url or not title:
                        continue
                    existing = session.scalar(select(Article).where(Article.canonical_url == url))
                    if existing:
                        continue
                    published_at = entry.get("published_at") or utcnow()
                    try:
                        raw = fetch_bytes(url, settings) if settings.fetch_article_body else b""
                        extracted = extract_html(raw, url) if raw else {"title": title, "text": entry.get("summary", "")}
                    except Exception:
                        raw = b""
                        extracted = {"title": title, "text": entry.get("summary", "")}
                    body = extracted.get("text") or entry.get("summary", "") or title
                    final_title = extracted.get("title") or title
                    digest = content_hash(body)
                    key = _article_key(url, final_title)
                    raw_path, clean_path = _save_archive(settings, source, key, utcnow(), raw, body)
                    article = Article(source_id=source.id, title=final_title[:1000], url=url, canonical_url=url, published_at=published_at, language=infer_language(body, source.language), summary=(entry.get("summary") or body[:400])[:2000], body_text=body, content_hash=digest, simhash=simhash(body), raw_path=raw_path, clean_path=clean_path, content_group=digest[:12], processed=False, tags_json=json.dumps(tags_for(final_title + " " + body), ensure_ascii=False), metadata_json=json.dumps({"feed_title": title}, ensure_ascii=False))
                    session.add(article)
                    session.flush()
                    _assign_event(session, article, source)
                    created += 1
                    fetched += 1
                    if fetched >= limit:
                        break
                source.last_success_at = utcnow()
                source.last_error = None
            except Exception as exc:
                failed += 1
                source.last_error = f"{type(exc).__name__}: {exc}"[:2000]
            session.commit()
    finally:
        session.close()
    return {"sources": len(sources), "fetched": fetched, "created": created, "failed": failed}


def _assign_event(session: Session, article: Article, source: Source) -> Event:
    candidates = list(session.scalars(select(Event).where(Event.last_seen >= article.published_at - timedelta(days=7)).order_by(Event.last_seen.desc()).limit(80))) if article.published_at else []
    selected: Optional[Event] = None
    selected_score = 0.0
    for event in candidates:
        score = similarity(article.title, event.title)
        if score > selected_score:
            selected, selected_score = event, score
    if selected is None or selected_score < 0.22:
        ordinal = int(session.scalar(select(Event.id).order_by(Event.id.desc()).limit(1)) or 0) + 1
        selected = Event(public_id=event_public_id(article.published_at or utcnow(), ordinal), title=article.title[:1000], summary=article.summary, region=source.region, status="developing", importance=min(0.99, 0.35 + source.priority / 200), first_seen=article.published_at or utcnow(), last_seen=article.published_at or utcnow())
        session.add(selected)
        session.flush()
        reason = "new-event"
    else:
        selected.last_seen = max(selected.last_seen, article.published_at or utcnow())
        if len(article.title) > len(selected.title):
            selected.title = article.title[:1000]
        if article.summary and (not selected.summary or len(article.summary) > len(selected.summary)):
            selected.summary = article.summary
        reason = "title-overlap"
    link = EventArticle(event_id=selected.id, article_id=article.id, score=max(selected_score, 1.0 if reason == "new-event" else selected_score), reason=reason)
    session.add(link)
    article.processed = True
    return selected


def generate_brief(day: Optional[str] = None, settings: Optional[Settings] = None) -> Brief:
    settings = settings or get_settings()
    init_db()
    date_str = day or utcnow().date().isoformat()
    session = SessionLocal()
    try:
        brief = session.get(Brief, date_str)
        if brief:
            session.execute(delete(BriefItem).where(BriefItem.brief_date == date_str))
        else:
            brief = Brief(date=date_str, title=f"世界变化简报 · {date_str}")
            session.add(brief)
            session.flush()
        events = list(session.scalars(select(Event).where(Event.last_seen >= datetime.fromisoformat(date_str).replace(tzinfo=timezone.utc) - timedelta(days=2)).order_by(Event.importance.desc(), Event.last_seen.desc()).limit(30)))
        for position, event in enumerate(events):
            section = "lead" if position == 0 else "secondary" if position < 5 else "ongoing"
            session.add(BriefItem(brief_date=date_str, event_id=event.id, section=section, position=position, editorial_weight=event.importance, display_style="lead" if position == 0 else "card"))
        brief.generated_at = utcnow()
        session.commit()
        session.refresh(brief)
        return brief
    finally:
        session.close()


def run_local(limit: int = 40, settings: Optional[Settings] = None) -> Dict[str, Any]:
    settings = settings or get_settings()
    result = ingest_sources(limit=limit, settings=settings)
    from .translate import translate_existing
    result["translated"] = translate_existing(limit=max(limit, 200), settings=settings)
    brief = generate_brief(settings=settings)
    return {**result, "brief": brief.date}
