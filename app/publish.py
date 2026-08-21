from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from sqlalchemy import select

from .database import SessionLocal, init_db
from .models import Article, Brief, BriefItem, Event, EventArticle
from .settings import Settings, get_settings


def _safe_name(value: str) -> str:
    return "".join(char if char.isalnum() or char in "-_" else "-" for char in value).strip("-")[:80]


def export_obsidian(day=None, settings=None) -> List[Path]:
    settings = settings or get_settings()
    init_db()
    date_str = day or datetime.now(timezone.utc).date().isoformat()
    root = settings.obsidian_root
    published = root / "Published"
    research = root / "Research"
    (published / "00-Daily").mkdir(parents=True, exist_ok=True)
    (published / "01-Events").mkdir(parents=True, exist_ok=True)
    (published / "02-Threads").mkdir(parents=True, exist_ok=True)
    (research / "00-Inbox").mkdir(parents=True, exist_ok=True)
    (research / "01-Event-Notes").mkdir(parents=True, exist_ok=True)
    (research / "99-Templates").mkdir(parents=True, exist_ok=True)
    session = SessionLocal()
    written: List[Path] = []
    try:
        brief = session.get(Brief, date_str)
        if not brief:
            return written
        brief_items = list(session.scalars(select(BriefItem).where(BriefItem.brief_date == date_str).order_by(BriefItem.position)))
        items = [session.get(Event, item.event_id) for item in brief_items]
        items = [item for item in items if item is not None]
        daily_lines = ["---", f"date: {date_str}", "type: daily-brief", "managed_by: globalnews", "---", "", f"# 世界变化简报 · {date_str}", "", "> 事实主库：GlobalNews PostgreSQL/SQLite。此文件是 Published 投影。", ""]
        for index, event in enumerate(items, start=1):
            link = f"[[{event.public_id}]]"
            daily_lines.extend([f"## {index}. {event.title_zh or event.title}", "", f"- 事件：{link}", f"- 区域：{event.region}", f"- 状态：{event.status}", f"- 重要度：{event.importance:.2f}", "", event.summary_zh or event.summary or "（暂无摘要）", ""])
        daily_path = published / "00-Daily" / f"{date_str}.md"
        daily_path.write_text("\n".join(daily_lines), encoding="utf-8")
        written.append(daily_path)
        for event in items:
            links = list(session.scalars(select(EventArticle).where(EventArticle.event_id == event.id).order_by(EventArticle.score.desc()).limit(20)))
            event_lines = ["---", f"event_id: {event.public_id}", "type: event", "managed_by: globalnews", f"region: {event.region}", f"status: {event.status}", f"importance: {event.importance:.2f}", "---", "", f"# {event.title_zh or event.title}", "", event.summary_zh or event.summary or "（暂无摘要）", "", "## 来源", ""]
            for link_row in links:
                article = session.get(Article, link_row.article_id)
                if article:
                    metadata = json.loads(article.metadata_json or "{}")
                    event_lines.append(f"- [{metadata.get('title_zh') or article.title}]({article.url}) — {article.source.name if article.source else '未知来源'}")
            event_lines.extend(["", "## 研究字段（用户可编辑）", "", f"研究笔记：[[Research/01-Event-Notes/{event.public_id}]]", ""])
            event_path = published / "01-Events" / f"{event.public_id}.md"
            event_path.write_text("\n".join(event_lines), encoding="utf-8")
            written.append(event_path)
            research_path = research / "01-Event-Notes" / f"{event.public_id}.md"
            if not research_path.exists():
                research_path.write_text("\n".join(["---", f"event_id: {event.public_id}", "watching: false", "request_deep_analysis: false", "manual_tags: []", "publish_to_web: false", "---", "", f"# 研究：{event.title}", "", "## 观察", "", "## 假设与反证", "", "## 备注", ""]), encoding="utf-8")
                written.append(research_path)
        inbox = research / "00-Inbox" / "README.md"
        if not inbox.exists():
            inbox.write_text("# Research Inbox\n\n把网页剪藏和待整理线索放在这里；系统不会把整篇研究笔记当成事实。\n", encoding="utf-8")
            written.append(inbox)
        return written
    finally:
        session.close()
