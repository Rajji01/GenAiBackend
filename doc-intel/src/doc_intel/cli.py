"""docintel CLI — P1 stub: ingest / show / list (all FREE, local DB only)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docintel")
    parser.add_argument("--db", default=None, help="database URL (default: env or sqlite:///docintel.db)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_ingest = sub.add_parser("ingest", help="ingest local files (checksum-idempotent)")
    p_ingest.add_argument("paths", nargs="+")

    p_show = sub.add_parser("show", help="one document + its fields")
    p_show.add_argument("id", type=int)

    p_parse = sub.add_parser("parse", help="run the parse ladder on a document (FREE)")
    p_parse.add_argument("id", type=int)

    sub.add_parser("list", help="all documents, newest first")

    args = parser.parse_args(argv)
    engine = db.get_engine(args.db)

    with Session(engine) as session:
        if args.cmd == "ingest":
            for p in args.paths:
                path = Path(p)
                if not path.is_file():
                    print(f"SKIP {p}: not a file")
                    continue
                doc, created = db.ingest_document(session, path.name, path.read_bytes())
                print(f"{'NEW' if created else 'DUP'} doc {doc.id} {doc.filename} [{doc.status}]")
            return 0

        if args.cmd == "parse":
            from . import parse as parse_mod

            doc = session.get(db.Document, args.id)
            if doc is None:
                print(f"no document {args.id}")
                return 1
            parse_mod.parse_document(session, doc)
            print(f"doc {doc.id} [{doc.status}] route={doc.parse_route} "
                  f"reason={doc.failure_reason}")
            return 0 if doc.status == db.PARSED else 1

        if args.cmd == "show":
            doc = session.get(db.Document, args.id)
            if doc is None:
                print(f"no document {args.id}")
                return 1
            print(f"doc {doc.id} {doc.filename} [{doc.status}] route={doc.parse_route} "
                  f"reason={doc.failure_reason}")
            for f in db.list_fields(session, doc.id):
                mark = "ok" if f.evidence_verified else (f.flagged_reason or "unverified")
                print(f"  {f.name} = {f.value!r} conf={f.confidence} [{mark}]")
            return 0

        # list
        docs = session.execute(
            select(db.Document).order_by(db.Document.id.desc())
        ).scalars()
        for doc in docs:
            print(f"doc {doc.id} {doc.filename} [{doc.status}]")
        return 0


if __name__ == "__main__":
    sys.exit(main())
