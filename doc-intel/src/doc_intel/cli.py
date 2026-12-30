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

    p_rev = sub.add_parser("review", help="human review verbs (IN_REVIEW docs only)")
    rev_sub = p_rev.add_subparsers(dest="verb", required=True)
    for verb in ("approve", "reject"):
        p = rev_sub.add_parser(verb)
        p.add_argument("id", type=int)
        p.add_argument("--reviewer", default="local")
    p_corr = rev_sub.add_parser("correct")
    p_corr.add_argument("id", type=int)
    p_corr.add_argument("field")
    p_corr.add_argument("value")
    p_corr.add_argument("--reviewer", default="local")

    p_rep = sub.add_parser("report", help="write the static review-queue HTML (FREE)")
    p_rep.add_argument("-o", "--out", default="review.html")

    sub.add_parser("candidates", help="golden candidates mined from corrections (FREE)")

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

        if args.cmd == "review":
            from . import review

            doc = session.get(db.Document, args.id)
            if doc is None:
                print(f"no document {args.id}")
                return 1
            if args.verb == "approve":
                review.approve_document(session, doc, reviewer=args.reviewer)
            elif args.verb == "reject":
                review.reject_document(session, doc, reviewer=args.reviewer)
            else:
                review.correct_field(session, doc, args.field, args.value,
                                     reviewer=args.reviewer)
                print(f"golden candidate queued: doc {doc.id} field {args.field}")
            print(f"doc {doc.id} [{doc.status}]")
            return 0

        if args.cmd == "report":
            from pathlib import Path as _P

            from . import report

            _P(args.out).write_text(report.render(session), encoding="utf-8")
            print(f"wrote {args.out}")
            return 0

        if args.cmd == "candidates":
            from . import review

            rows = review.list_candidates(session)
            if not rows:
                print("no golden candidates yet - corrections mine them")
            for c in rows:
                print(f"candidate {c.id}: doc {c.document_id} field {c.field_name} "
                      f"expected={c.expected_value!r}")
            return 0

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
