from __future__ import annotations

from .celery_app import celery_app
from .pipeline import generate_brief, ingest_sources
from .publish import export_obsidian


@celery_app.task(name="app.tasks.fetch_task")
def fetch_task(limit: int = 80):
    return ingest_sources(limit=limit)


@celery_app.task(name="app.tasks.process_task")
def process_task():
    return {"status": "first-version processing is performed during ingest"}


@celery_app.task(name="app.tasks.analyze_task")
def analyze_task():
    return {"status": "rule-based event analysis complete; AI gateway is opt-in"}


@celery_app.task(name="app.tasks.publish_task")
def publish_task():
    brief = generate_brief()
    paths = export_obsidian(brief.date)
    return {"brief": brief.date, "files": len(paths)}
