from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    region: Mapped[str] = mapped_column(String(50), index=True)
    language: Mapped[str] = mapped_column(String(20), default="en")
    feed_url: Mapped[str] = mapped_column(String(1000), unique=True)
    homepage_url: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    priority: Mapped[int] = mapped_column(Integer, default=50)
    last_success_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    articles = relationship("Article", back_populates="source")


class Article(Base):
    __tablename__ = "articles"
    __table_args__ = (UniqueConstraint("canonical_url", name="uq_article_canonical_url"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id"), index=True)
    title: Mapped[str] = mapped_column(String(1000))
    url: Mapped[str] = mapped_column(String(2000))
    canonical_url: Mapped[str] = mapped_column(String(2000), index=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    language: Mapped[str] = mapped_column(String(20), default="en")
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    body_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    simhash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    raw_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    clean_path: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    content_group: Mapped[Optional[str]] = mapped_column(String(100), index=True)
    processed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    tags_json: Mapped[str] = mapped_column(Text, default="[]")
    metadata_json: Mapped[str] = mapped_column(Text, default="{}")
    source = relationship("Source", back_populates="articles")
    event_links = relationship("EventArticle", back_populates="article", cascade="all, delete-orphan")

    @property
    def display_title(self) -> str:
        try:
            return json.loads(self.metadata_json or "{}").get("title_zh") or self.title
        except (TypeError, ValueError):
            return self.title

    @property
    def display_summary(self) -> str:
        try:
            return json.loads(self.metadata_json or "{}").get("summary_zh") or self.summary or self.body_text or ""
        except (TypeError, ValueError):
            return self.summary or self.body_text or ""


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(1000))
    title_zh: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    summary_zh: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    region: Mapped[str] = mapped_column(String(50), default="international", index=True)
    status: Mapped[str] = mapped_column(String(40), default="developing")
    importance: Mapped[float] = mapped_column(Float, default=0.5, index=True)
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    links = relationship("EventArticle", back_populates="event", cascade="all, delete-orphan")


class EventArticle(Base):
    __tablename__ = "event_articles"
    __table_args__ = (UniqueConstraint("event_id", "article_id", name="uq_event_article"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    article_id: Mapped[int] = mapped_column(ForeignKey("articles.id"), index=True)
    score: Mapped[float] = mapped_column(Float, default=1.0)
    reason: Mapped[str] = mapped_column(String(100), default="new-event")
    event = relationship("Event", back_populates="links")
    article = relationship("Article", back_populates="event_links")


class Brief(Base):
    __tablename__ = "briefs"

    date: Mapped[str] = mapped_column(String(10), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    items = relationship("BriefItem", back_populates="brief", cascade="all, delete-orphan")


class BriefItem(Base):
    __tablename__ = "brief_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    brief_date: Mapped[str] = mapped_column(ForeignKey("briefs.date"), index=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id"), index=True)
    section: Mapped[str] = mapped_column(String(50), default="secondary")
    position: Mapped[int] = mapped_column(Integer, default=0)
    editorial_weight: Mapped[float] = mapped_column(Float, default=0.5)
    display_style: Mapped[str] = mapped_column(String(50), default="card")
    brief = relationship("Brief", back_populates="items")
    event = relationship("Event")


class UserAnnotation(Base):
    __tablename__ = "user_annotations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_public_id: Mapped[str] = mapped_column(String(40), index=True)
    watching: Mapped[bool] = mapped_column(Boolean, default=False)
    request_deep_analysis: Mapped[bool] = mapped_column(Boolean, default=False)
    manual_tags_json: Mapped[str] = mapped_column(Text, default="[]")
    source_file: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Translation(Base):
    __tablename__ = "translations"
    __table_args__ = (UniqueConstraint("source_hash", "target_lang", name="uq_translation_source_target"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_hash: Mapped[str] = mapped_column(String(64), index=True)
    target_lang: Mapped[str] = mapped_column(String(20), default="zh-CN")
    source_text: Mapped[str] = mapped_column(Text)
    translated_text: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(50), default="google")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
