#!/usr/bin/env python3
"""Build the offline dictionary files from the official JMdict (EDRDG).

    python build/convert.py --out dist [--input JMdict_e.gz] [--repo owner/name]

Steps:
  1. download http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz (or use --input)
  2. stream-parse the XML (constant memory) into two SQLite files:
       jmdict-eng.sqlite         every entry
       jmdict-eng-common.sqlite  "common" entries only (lite build)
  3. gzip them, write SHA256SUMS, manifest.json and RELEASE_NOTES.md

Only the Python standard library is used. The SQLite layout is documented in README.md.
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

SOURCE_URL = "http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz"
SCHEMA_VERSION = 1
USER_AGENT = "japanese-dictionary-build/1 (+https://www.edrdg.org/jmdict/j_jmdict.html)"

# An entry/form is "common" if it carries one of these priority markers (the same rule
# JMdict's own documentation and most dictionary apps use).
COMMON_PRI = {"news1", "ichi1", "spec1", "spec2", "gai1"}

ATTRIBUTION = (
    "This product uses the JMdict dictionary file. This file is the property of the "
    "Electronic Dictionary Research and Development Group, and is used in conformance with "
    "the Group's licence. https://www.edrdg.org/jmdict/j_jmdict.html "
    "https://www.edrdg.org/edrdg/licence.html"
)

ENTITY_DECL = re.compile(r'<!ENTITY\s+([\w.-]+)\s+"([^"]*)"\s*>')
ENTITY_REF = re.compile(r"&([\w.-]+);")
CREATED = re.compile(r"<!--\s*JMdict created:\s*(\d{4}-\d{2}-\d{2})\s*-->")
XML_BUILTIN = {"amp", "lt", "gt", "quot", "apos"}


# --------------------------------------------------------------------------- download


def download(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    tmp = dest.with_suffix(dest.suffix + ".part")
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(tmp, dest)
    return dest


# --------------------------------------------------------------------------- parsing


def _texts(el: ET.Element, tag: str) -> list[str]:
    return [c.text or "" for c in el.findall(tag)]


def parse_entry(el: ET.Element) -> dict:
    """One <entry> -> compact dict (keys documented in README.md)."""
    kanji = []
    for k in el.findall("k_ele"):
        item = {"t": k.findtext("keb", "")}
        if COMMON_PRI & set(_texts(k, "ke_pri")):
            item["c"] = 1
        if inf := _texts(k, "ke_inf"):
            item["i"] = inf
        kanji.append(item)
    kana = []
    for r in el.findall("r_ele"):
        item = {"t": r.findtext("reb", "")}
        if COMMON_PRI & set(_texts(r, "re_pri")):
            item["c"] = 1
        if r.find("re_nokanji") is not None:
            item["nk"] = 1  # not a true reading of the kanji forms
        if restr := _texts(r, "re_restr"):
            item["rs"] = restr  # applies only to these kanji forms
        if inf := _texts(r, "re_inf"):
            item["i"] = inf
        kana.append(item)
    senses = []
    last_pos: list[str] = []
    for s in el.findall("sense"):
        pos = _texts(s, "pos")
        # JMdict rule: a sense without <pos> inherits the previous sense's <pos>.
        if pos:
            last_pos = pos
        else:
            pos = last_pos
        item: dict = {"g": _texts(s, "gloss")}
        if pos:
            item["p"] = pos
        for key, tag in (("m", "misc"), ("f", "field"), ("d", "dial"), ("x", "xref"), ("a", "ant"),
                         ("sk", "stagk"), ("sr", "stagr")):
            if vals := _texts(s, tag):
                item[key] = vals
        if info := _texts(s, "s_inf"):
            item["n"] = info
        lsrc = [{"l": ls.get("{http://www.w3.org/XML/1998/namespace}lang", "eng"), "t": ls.text or ""}
                for ls in s.findall("lsource")]
        if lsrc:
            item["ls"] = lsrc
        senses.append(item)
    return {"id": int(el.findtext("ent_seq", "0")), "k": kanji, "r": kana, "s": senses}


def is_common(entry: dict) -> bool:
    return any(f.get("c") for f in entry["k"] + entry["r"])


def iter_entries(path: Path, meta: dict):
    """Stream entries from JMdict_e(.gz). Fills meta["tags"] (abbreviation -> description)
    and meta["dict_date"] from the file header/comments.

    JMdict writes tags as DTD entities (<pos>&v1;</pos>, declared as "Ichidan verb"). We
    keep the short name ("v1") in the data and store the descriptions once in meta, so the
    parser is fed the entity *names* instead of expanding them."""
    opener = gzip.open if path.suffix == ".gz" else open
    tags: dict[str, str] = {}
    parser = ET.XMLPullParser(events=("end",))
    in_body = False
    with opener(path, "rt", encoding="utf-8") as f:
        for line in f:
            if not in_body:
                for name, desc in ENTITY_DECL.findall(line):
                    tags[name] = desc
                if (m := CREATED.search(line)):
                    meta["dict_date"] = m.group(1)
                if "<JMdict>" in line:
                    in_body = True
                    line = line[line.index("<JMdict>"):]
                else:
                    continue
            if "<!--" in line and (m := CREATED.search(line)):
                meta["dict_date"] = m.group(1)
            line = ENTITY_REF.sub(lambda m: m.group(1) if m.group(1) in tags and m.group(1) not in XML_BUILTIN else m.group(0), line)
            parser.feed(line)
            for _event, el in parser.read_events():
                if el.tag == "entry":
                    yield parse_entry(el)
                    el.clear()
    parser.close()
    meta["tags"] = tags


# --------------------------------------------------------------------------- SQLite


SCHEMA = """
CREATE TABLE meta    (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE entries (id INTEGER PRIMARY KEY, common INTEGER NOT NULL, data TEXT NOT NULL);
CREATE TABLE terms   (term TEXT NOT NULL, entry_id INTEGER NOT NULL, kana INTEGER NOT NULL, common INTEGER NOT NULL);
"""


def open_db(path: Path) -> sqlite3.Connection:
    path.unlink(missing_ok=True)
    db = sqlite3.connect(path)
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;" + SCHEMA)
    return db


def add_entry(db: sqlite3.Connection, e: dict) -> None:
    common = 1 if is_common(e) else 0
    data = json.dumps({k: e[k] for k in ("k", "r", "s")}, ensure_ascii=False, separators=(",", ":"))
    db.execute("INSERT INTO entries VALUES (?,?,?)", (e["id"], common, data))
    seen = set()
    for kana, forms in ((0, e["k"]), (1, e["r"])):
        for f in forms:
            if (f["t"], kana) in seen:
                continue
            seen.add((f["t"], kana))
            db.execute("INSERT INTO terms VALUES (?,?,?,?)", (f["t"], e["id"], kana, 1 if f.get("c") else 0))


def finish_db(db: sqlite3.Connection, meta: dict, count: int, variant: str) -> None:
    rows = {
        "schema_version": str(SCHEMA_VERSION),
        "variant": variant,
        "source": "JMdict (EDRDG), English",
        "source_url": SOURCE_URL,
        "dict_date": meta.get("dict_date", ""),
        "built_at": meta["built_at"],
        "entries": str(count),
        "tags": json.dumps(meta.get("tags", {}), ensure_ascii=False),
        "license": "CC BY-SA 4.0 (EDRDG licence: https://www.edrdg.org/edrdg/licence.html)",
        "attribution": ATTRIBUTION,
    }
    db.executemany("INSERT INTO meta VALUES (?,?)", rows.items())
    db.execute("CREATE INDEX terms_term ON terms(term)")
    db.commit()
    db.execute("VACUUM")
    db.close()


# --------------------------------------------------------------------------- outputs


def gzip_file(src: Path) -> Path:
    dst = src.with_suffix(src.suffix + ".gz")
    with open(src, "rb") as fi, gzip.GzipFile(dst, "wb", compresslevel=9, mtime=0) as fo:
        shutil.copyfileobj(fi, fo, 1 << 20)
    return dst


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def build(input_path: Path, out: Path, repo: str | None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    meta: dict = {"built_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    full_path, lite_path = out / "jmdict-eng.sqlite", out / "jmdict-eng-common.sqlite"
    full, lite = open_db(full_path), open_db(lite_path)
    n_full = n_lite = 0
    for e in iter_entries(input_path, meta):
        add_entry(full, e)
        n_full += 1
        if is_common(e):
            add_entry(lite, e)
            n_lite += 1
        if n_full % 20000 == 0:
            print(f"  {n_full} entries…", file=sys.stderr)
    if not meta.get("dict_date"):
        raise SystemExit("could not find 'JMdict created: YYYY-MM-DD' in the source file")
    finish_db(full, meta, n_full, "full")
    finish_db(lite, meta, n_lite, "common")

    tag = f"jmdict-{meta['dict_date']}"
    assets = {}
    sums = []
    for key, path, count in (("full", full_path, n_full), ("common", lite_path, n_lite)):
        gz = gzip_file(path)
        digest = sha256(gz)
        sums.append(f"{digest}  {gz.name}")
        assets[key] = {
            "file": gz.name,
            "url": f"https://github.com/{repo}/releases/download/{tag}/{gz.name}" if repo else None,
            "sha256": digest,
            "size": gz.stat().st_size,
            "unpacked_size": path.stat().st_size,
            "entries": count,
        }
    (out / "SHA256SUMS").write_text("\n".join(sums) + "\n")
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "latest": tag,
        "dict_date": meta["dict_date"],
        "built_at": meta["built_at"],
        "source": "JMdict (EDRDG), English",
        "source_url": SOURCE_URL,
        "license": "CC BY-SA 4.0 — see DATA_LICENSE.md",
        "attribution": ATTRIBUTION,
        "assets": assets,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    (out / "RELEASE_NOTES.md").write_text(
        f"JMdict (English) as of **{meta['dict_date']}**, converted to SQLite (schema {SCHEMA_VERSION}).\n\n"
        f"| File | Entries | Download | Unpacked |\n|---|---|---|---|\n"
        + "".join(f"| `{a['file']}` | {a['entries']:,} | {a['size'] / 1e6:.1f} MB | {a['unpacked_size'] / 1e6:.1f} MB |\n"
                  for a in assets.values())
        + f"\nVerify with `sha256sum -c SHA256SUMS`.\n\n"
        f"**Licence:** the dictionary data is CC BY-SA 4.0. {ATTRIBUTION}\n"
    )
    return manifest


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("dist"))
    ap.add_argument("--input", type=Path, help="local JMdict_e or JMdict_e.gz (skips the download)")
    ap.add_argument("--work", type=Path, default=Path("work"), help="download folder")
    ap.add_argument("--repo", help="GitHub owner/name, used for asset URLs in manifest.json")
    a = ap.parse_args()
    src = a.input
    if src is None:
        print(f"Downloading {SOURCE_URL}", file=sys.stderr)
        src = download(SOURCE_URL, a.work / "JMdict_e.gz")
    manifest = build(src, a.out, a.repo)
    print(json.dumps({k: manifest[k] for k in ("latest", "dict_date")} |
                     {k: {"entries": v["entries"], "MB": round(v["size"] / 1e6, 1)} for k, v in manifest["assets"].items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
