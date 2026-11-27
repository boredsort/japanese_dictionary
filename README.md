# Japanese dictionary (JMdict → SQLite)

Offline Japanese–English dictionary files, built from the official **JMdict** and
published as GitHub Releases. [Kotoba Cinema](#used-by) downloads them for click-to-look-up.

- **Source:** the official JMdict file from EDRDG, http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz,
  downloaded fresh at build time. No third-party conversions are used.
- **Output:** a ready-to-query SQLite file, gzip-compressed, plus checksums.
- **Updates:** a GitHub Action rebuilds on the 1st of every month and publishes a new
  release when JMdict has changed.

| Release asset | Contents | Download | Unpacked |
|---|---|---|---|
| `jmdict-eng.sqlite.gz` | all entries (~219,000) | ~23 MB | ~64 MB |
| `jmdict-eng-common.sqlite.gz` | common words only (~22,700) | ~2.5 MB | ~7 MB |
| `SHA256SUMS` | checksums of the two files | | |
| `manifest.json` | the release description (also on the default branch) | | |

Sizes are from the 2026-11-27 build.

## Attribution and licences

**Dictionary data.** This product uses the JMdict dictionary file. This file is the
property of the [Electronic Dictionary Research and Development Group](https://www.edrdg.org/),
and is used in conformance with the Group's [licence](https://www.edrdg.org/edrdg/licence.html).
JMdict project page: https://www.edrdg.org/jmdict/j_jmdict.html

The converted dictionary files in the releases are a derivative of JMdict and are
distributed under the same licence, **CC BY-SA 4.0**. See [DATA_LICENSE.md](DATA_LICENSE.md).

**Code.** The scripts and workflow in this repository are under the [MIT licence](LICENSE).

## For apps: how to get and use the dictionary

1. Fetch the manifest:
   `https://raw.githubusercontent.com/boredsort/japanese_dictionary/HEAD/manifest.json`
   (`HEAD` = the default branch, currently `master`)
2. Pick `assets.full` or `assets.common`, download its `url`, and check the file's SHA-256
   against `sha256`.
3. Gunzip it and open it with SQLite. Refuse it unless `meta.schema_version` is a version
   you support (currently `1`).

Checking for updates should happen only when the user asks; nothing about the user is
sent, only the files are downloaded. Keep the previous file until the new one is verified.

### SQLite layout (schema 1)

```sql
meta    (key TEXT PRIMARY KEY, value TEXT)    -- see below
entries (id INTEGER PRIMARY KEY,               -- JMdict ent_seq
         common INTEGER,                       -- 1 if any form is common
         data TEXT)                            -- compact JSON, see below
terms   (term TEXT, entry_id INTEGER,          -- every kanji form and every reading
         kana INTEGER, common INTEGER)         -- kana=1 for readings; index on term
```

`meta` keys: `schema_version`, `variant` (`full`/`common`), `source`, `source_url`,
`dict_date` (JMdict's own creation date), `built_at`, `entries`, `license`, `attribution`,
and `tags`: a JSON object mapping tag codes to descriptions (`"v5t"` → `"Godan verb with
'tsu' ending"`).

Look a word up by its **dictionary form** (待つ, not 待って), most common first:

```sql
SELECT e.data FROM terms t JOIN entries e ON e.id = t.entry_id
WHERE t.term = ? GROUP BY e.id ORDER BY MAX(t.common) DESC, e.common DESC, e.id;
```

`entries.data` JSON keys (empty fields are omitted):

| Key | Meaning |
|---|---|
| `k` | kanji forms: `[{ "t": text, "c": 1 if common, "i": [info tags] }]` |
| `r` | readings: `[{ "t": text, "c": 1 if common, "nk": 1 if not a true reading of the kanji, "rs": [kanji forms it applies to], "i": [info tags] }]` |
| `s` | senses: `[{ "g": [English glosses], "p": [part-of-speech tags], "m": [misc tags], "f": [field tags], "d": [dialect tags], "n": [notes], "x": [cross-references], "a": [antonyms], "sk"/"sr": [kanji/readings the sense is limited to], "ls": [{ "l": language, "t": source word }] }]` |

Tags are JMdict's own codes; expand them with `meta.tags`. A sense without its own part
of speech inherits the previous sense's, as JMdict specifies; the converter fills it in.

Example (待つ, shortened):

```json
{"k":[{"t":"待つ","c":1},{"t":"俟つ"}],"r":[{"t":"まつ","c":1}],
 "s":[{"g":["to wait"],"p":["v5t","vt","vi"]},{"g":["to await","to look forward to","to anticipate"],"p":["v5t","vt","vi"]}]}
```

## Building locally

Python 3.10 or newer, standard library only.

```bash
python build/convert.py --out dist                       # downloads JMdict_e.gz into work/
python build/convert.py --out dist --input JMdict_e.gz   # or use a file you already have
python build/lookup.py dist/jmdict-eng.sqlite 待つ 映画 かもしれない
python -m unittest -v build/test_convert.py              # parser rules (offline)
JMDICT_DB=dist/jmdict-eng.sqlite python -m unittest -v build/test_convert.py   # + real data
```

The build takes about 15 s and under 50 MB of memory: the XML is streamed, not loaded.

## Releases (automatic)

`.github/workflows/release.yml` runs on the 1st of each month, or from **Actions → Build
and release dictionary → Run workflow**:

1. runs the parser tests
2. downloads JMdict and converts it
3. checks the built files (known words, entry counts, checksums)
4. stops if a release for that JMdict date already exists
5. otherwise publishes release `jmdict-YYYY-MM-DD` with the assets above
6. commits the new `manifest.json` to the default branch

It needs no secrets: it uses the built-in `GITHUB_TOKEN`. If the default branch is protected,
allow GitHub Actions to push, or the last step fails (the release itself is still
published).

## Used by

- Kotoba Cinema: a local-first app for learning Japanese from movies.
