"""Tests for the converter.

    python -m unittest -v build/test_convert.py                       # parser rules, no download
    JMDICT_DB=dist/jmdict-eng.sqlite python -m unittest -v build/test_convert.py   # + real data

The parser tests use a tiny JMdict-shaped sample, so they run offline in milliseconds.
The data tests (skipped without JMDICT_DB) check known words in a real build, so a broken
build is caught before it is released.
"""

from __future__ import annotations

import gzip
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import convert  # noqa: E402
import lookup  # noqa: E402

SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE JMdict [
<!ELEMENT JMdict (entry*)>
<!ENTITY v5t "Godan verb with 'tsu' ending">
<!ENTITY vt "transitive verb">
<!ENTITY vi "intransitive verb">
<!ENTITY n "noun (common) (futsuumeishi)">
<!ENTITY uk "word usually written using kana alone">
<!ENTITY sK "search-only kanji form">
]>
<!-- JMdict created: 2026-01-02 -->
<JMdict>
<entry>
<ent_seq>1</ent_seq>
<k_ele><keb>待つ</keb><ke_pri>ichi1</ke_pri></k_ele>
<k_ele><keb>俟つ</keb><ke_inf>&sK;</ke_inf></k_ele>
<r_ele><reb>まつ</reb><re_pri>ichi1</re_pri></r_ele>
<sense><pos>&v5t;</pos><pos>&vt;</pos><gloss>to wait</gloss></sense>
<sense><gloss>to await</gloss><gloss>to look forward to</gloss></sense>
</entry>
<entry>
<ent_seq>2</ent_seq>
<r_ele><reb>ラーマン</reb></r_ele>
<sense><pos>&n;</pos><misc>&uk;</misc><gloss>rare word &amp; test</gloss></sense>
</entry>
</JMdict>
"""


class ParserRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        src = Path(cls.tmp.name) / "JMdict_e.gz"
        with gzip.open(src, "wt", encoding="utf-8") as f:
            f.write(SAMPLE)
        cls.meta = {}
        cls.entries = list(convert.iter_entries(src, cls.meta))
        cls.manifest = convert.build(src, Path(cls.tmp.name) / "dist", "someone/japanese_dictionary")
        cls.out = Path(cls.tmp.name) / "dist"

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_tags_keep_short_names_and_descriptions_go_to_meta(self):
        e = self.entries[0]
        self.assertEqual(e["s"][0]["p"], ["v5t", "vt"])
        self.assertEqual(self.meta["tags"]["v5t"], "Godan verb with 'tsu' ending")
        self.assertEqual(e["k"][1]["i"], ["sK"])

    def test_sense_without_pos_inherits_previous(self):
        self.assertEqual(self.entries[0]["s"][1]["p"], ["v5t", "vt"])

    def test_common_flags(self):
        e = self.entries[0]
        self.assertEqual(e["k"][0].get("c"), 1)
        self.assertIsNone(e["k"][1].get("c"))
        self.assertTrue(convert.is_common(e))
        self.assertFalse(convert.is_common(self.entries[1]))

    def test_builtin_xml_entities_still_decoded(self):
        self.assertEqual(self.entries[1]["s"][0]["g"], ["rare word & test"])

    def test_dict_date_and_manifest(self):
        self.assertEqual(self.meta["dict_date"], "2026-01-02")
        m = self.manifest
        self.assertEqual(m["latest"], "jmdict-2026-01-02")
        self.assertEqual(m["assets"]["full"]["entries"], 2)
        self.assertEqual(m["assets"]["common"]["entries"], 1)
        self.assertTrue(m["assets"]["full"]["url"].endswith("/someone/japanese_dictionary/releases/download/jmdict-2026-01-02/jmdict-eng.sqlite.gz"))
        sums = (self.out / "SHA256SUMS").read_text()
        self.assertIn(m["assets"]["full"]["sha256"], sums)

    def test_lookup_by_any_written_form(self):
        db = sqlite3.connect(self.out / "jmdict-eng.sqlite")
        self.assertEqual([e["id"] for e in lookup.lookup(db, "待つ")], [1])
        self.assertEqual([e["id"] for e in lookup.lookup(db, "俟つ")], [1])
        self.assertEqual([e["id"] for e in lookup.lookup(db, "まつ")], [1])
        meta = dict(db.execute("SELECT key, value FROM meta"))
        self.assertEqual(meta["schema_version"], str(convert.SCHEMA_VERSION))
        self.assertIn("Electronic Dictionary Research and Development Group", meta["attribution"])
        self.assertIn("edrdg.org/edrdg/licence.html", meta["attribution"])


DB = os.environ.get("JMDICT_DB")


@unittest.skipUnless(DB, "set JMDICT_DB to a built jmdict-eng.sqlite to check real data")
class RealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        cls.meta = dict(cls.db.execute("SELECT key, value FROM meta"))

    def first_gloss(self, term):
        hits = lookup.lookup(self.db, term)
        self.assertTrue(hits, f"no entry for {term}")
        return hits[0]["s"][0]["g"]

    def test_known_words(self):
        self.assertIn("to wait", self.first_gloss("待つ"))
        self.assertIn("movie", self.first_gloss("映画")[0])
        self.assertIn("to see", self.first_gloss("見る"))
        self.assertIn("ramen", self.first_gloss("ラーメン")[0])
        self.assertIn("may", self.first_gloss("かもしれない"))

    def test_size_is_plausible(self):
        n = int(self.meta["entries"])
        # The full dictionary has ~200k entries, the common subset ~20k. A large drop means
        # the source format changed or the download was truncated.
        floor = 150_000 if self.meta["variant"] == "full" else 15_000
        self.assertGreater(n, floor)
        self.assertEqual(n, self.db.execute("SELECT COUNT(*) FROM entries").fetchone()[0])

    def test_tags_present(self):
        tags = json.loads(self.meta["tags"])
        self.assertIn("v5t", tags)
        self.assertGreater(len(tags), 100)


if __name__ == "__main__":
    unittest.main()
