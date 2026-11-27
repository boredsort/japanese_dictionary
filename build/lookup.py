#!/usr/bin/env python3
"""Look words up in a built dictionary file (also a reference for app integrations).

    python build/lookup.py dist/jmdict-eng.sqlite 食べる 待つ ラーメン

Look up the *dictionary form* (待つ, not 待って). Common entries are listed first.
"""

from __future__ import annotations

import json
import sqlite3
import sys

QUERY = """
SELECT e.id, e.common, e.data, MAX(t.common) AS form_common
FROM terms t JOIN entries e ON e.id = t.entry_id
WHERE t.term = ?
GROUP BY e.id
ORDER BY form_common DESC, e.common DESC, e.id
LIMIT ?
"""


def lookup(db: sqlite3.Connection, term: str, limit: int = 5) -> list[dict]:
    out = []
    for eid, common, data, _ in db.execute(QUERY, (term, limit)):
        d = json.loads(data)
        out.append({"id": eid, "common": bool(common), **d})
    return out


def describe(entry: dict, tags: dict[str, str]) -> str:
    forms = "、".join(k["t"] for k in entry["k"]) or ""
    readings = "、".join(r["t"] for r in entry["r"])
    head = f"{forms}【{readings}】" if forms else readings
    lines = [head + ("  (common)" if entry["common"] else "")]
    for i, s in enumerate(entry["s"], 1):
        pos = "; ".join(tags.get(p, p) for p in s.get("p", []))
        lines.append(f"  {i}. {'; '.join(s['g'])}" + (f"   [{pos}]" if pos else ""))
    return "\n".join(lines)


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    db = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
    tags = json.loads(db.execute("SELECT value FROM meta WHERE key='tags'").fetchone()[0])
    for term in sys.argv[2:]:
        hits = lookup(db, term)
        print(f"== {term}: {len(hits)} entr{'y' if len(hits) == 1 else 'ies'}")
        for e in hits[:3]:
            print(describe(e, tags))
    return 0


if __name__ == "__main__":
    sys.exit(main())
