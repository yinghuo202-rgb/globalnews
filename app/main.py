from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select

from .database import SessionLocal, init_db
from .models import Article, Brief, BriefItem, Event, EventArticle, Source
from .settings import get_settings

app = FastAPI(title="GlobalNews", version="0.1.0")
templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/health", response_class=HTMLResponse)
def health() -> str:
    return "ok"


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    day = datetime.now(timezone.utc).date().isoformat()
    session = SessionLocal()
    try:
        brief = session.get(Brief, day)
        items = []
        if brief:
            items = list(session.scalars(select(Event).join(BriefItem, BriefItem.event_id == Event.id).where(BriefItem.brief_date == day).order_by(BriefItem.position).limit(30)))
        return templates.TemplateResponse("index.html", {"request": request, "brief": brief, "events": items, "day": day})
    finally:
        session.close()


@app.get("/briefs/{day}", response_class=HTMLResponse)
def brief_page(day: str, request: Request):
    session = SessionLocal()
    try:
        brief = session.get(Brief, day)
        if not brief:
            raise HTTPException(status_code=404, detail="brief not found")
        events = list(session.scalars(select(Event).join(BriefItem, BriefItem.event_id == Event.id).where(BriefItem.brief_date == day).order_by(BriefItem.position)))
        return templates.TemplateResponse("index.html", {"request": request, "brief": brief, "events": events, "day": day})
    finally:
        session.close()


@app.get("/events/{public_id}", response_class=HTMLResponse)
def event_page(public_id: str, request: Request):
    session = SessionLocal()
    try:
        event = session.scalar(select(Event).where(Event.public_id == public_id))
        if not event:
            raise HTTPException(status_code=404, detail="event not found")
        links = list(session.scalars(select(EventArticle).where(EventArticle.event_id == event.id).order_by(EventArticle.score.desc())))
        articles = [session.get(Article, link.article_id) for link in links]
        return templates.TemplateResponse("event.html", {"request": request, "event": event, "articles": [article for article in articles if article]})
    finally:
        session.close()


@app.get("/search", response_class=HTMLResponse)
def search(q: str, request: Request):
    session = SessionLocal()
    try:
        query = f"%{q.strip()}%"
        articles = list(session.scalars(select(Article).where((Article.title.ilike(query)) | (Article.body_text.ilike(query))).order_by(Article.published_at.desc()).limit(50))) if q.strip() else []
        return templates.TemplateResponse("search.html", {"request": request, "q": q, "articles": articles})
    finally:
        session.close()
