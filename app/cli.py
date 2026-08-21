from __future__ import annotations

import argparse
import json

from .database import init_db
from .pipeline import generate_brief, ingest_sources, run_local
from .publish import export_obsidian
from .translate import translate_existing


def main() -> None:
    parser = argparse.ArgumentParser(prog="globalnews")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db")
    ingest = sub.add_parser("ingest")
    ingest.add_argument("--limit", type=int, default=40)
    local = sub.add_parser("run-local")
    local.add_argument("--limit", type=int, default=40)
    brief = sub.add_parser("brief")
    brief.add_argument("--day", default=None)
    export = sub.add_parser("export-obsidian")
    export.add_argument("--day", default=None)
    translation = sub.add_parser("translate-existing")
    translation.add_argument("--limit", type=int, default=200)
    args = parser.parse_args()
    if args.command == "init-db":
        init_db()
        print("database initialized")
    elif args.command == "ingest":
        print(json.dumps(ingest_sources(args.limit), ensure_ascii=False, indent=2, default=str))
    elif args.command == "run-local":
        print(json.dumps(run_local(args.limit), ensure_ascii=False, indent=2, default=str))
    elif args.command == "brief":
        print(generate_brief(args.day).date)
    elif args.command == "export-obsidian":
        print(json.dumps([str(path) for path in export_obsidian(args.day)], ensure_ascii=False, indent=2))
    elif args.command == "translate-existing":
        print(json.dumps({"translated": translate_existing(args.limit)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
