# Japanese dictionary repo: plan

This repo supplies the offline Japanese–English dictionary that Kotoba Cinema uses for
click-to-look-up. It **converts JMdict into a ready-to-use SQLite file** and publishes it
as a **GitHub Release**. The app downloads that file once, verifies it, and works offline
from then on.

Status: **built** (2026-11-27). The converter, tests, README, licences and release workflow
are in this folder. Next: push to GitHub and run the workflow once. This plan is kept
for the reasoning; README.md is the reference.

---

## 1. Sources

| What | Link |
|---|---|
| JMdict project page (EDRDG) | https://www.edrdg.org/jmdict/j_jmdict.html |
| EDRDG licence (CC BY-SA 4.0 + conditions) | https://www.edrdg.org/edrdg/licence.html |
| Official download, English only (XML, gzip) | http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz |
| jmdict-simplified (JSON conversion, weekly releases) | https://github.com/scriptin/jmdict-simplified |
| jmdict-simplified latest release | https://github.com/scriptin/jmdict-simplified/releases/latest |

As of 2026-11-27, the latest jmdict-simplified release is `3.6.2+20261123231529`:
- `jmdict-eng-<version>.json.tgz`: **11.6 MB**, the full English dictionary (the one we want)
- `jmdict-eng-common-<version>.json.tgz`: 1.5 MB, common words only (a possible "lite" build)

**Input (decided):** the **official EDRDG file** `JMdict_e.gz` (10.6 MB, ~63 MB XML,
219,275 entries on 2026-11-27). The repo is its own source, with no third-party
conversion in between. The converter stream-parses the XML with the Python standard
library: about 15 s and under 50 MB of memory. jmdict-simplified stays only as a
reference.

## 2. Licence obligations (must do)

JMdict is © the Electronic Dictionary Research and Development Group (EDRDG), licensed
under **CC BY-SA 4.0**. See the licence page above for the exact terms. In practice:

- **Credit EDRDG** in this repo's README, in every release's notes, and inside the app
  (About box and README), with a link to the JMdict page and the licence page.
- **State the JMdict version/date** each release was built from.
- **Share-alike:** the converted SQLite file is a derivative, so it stays CC BY-SA 4.0.
  This applies to the dictionary data only, not to Kotoba Cinema's code.
- Keep this repo's own code (converter, workflow) under a separate licence, e.g. MIT. Say
  so clearly, so code and data aren't confused.

Attribution text to reuse:

> This product uses the JMdict dictionary file. This file is the property of the
> Electronic Dictionary Research and Development Group, and is used in conformance with
> the Group's licence. https://www.edrdg.org/jmdict/j_jmdict.html ·
> https://www.edrdg.org/edrdg/licence.html

Re-read the licence page before the first release, in case its conditions changed.

## 3. Repo layout (proposed)

```
japanese_dictionary/
  README.md              what this is + EDRDG attribution + code/data licences
  LICENSE                code licence (e.g. MIT)
  DATA_LICENSE.md        CC BY-SA 4.0 notice for the published dictionary files
  build/convert.py       jmdict-simplified JSON -> SQLite
  build/test_convert.py  checks a few known words (待つ, 映画, 見る …)
  .github/workflows/release.yml   scheduled/manual build + GitHub Release
  manifest.json          points to the current release (see §6)
```

No dictionary data is committed to git. Built files exist only as release assets. GitHub
rejects committed files over 100 MB, and data in the history would bloat every clone.

## 4. Output format (SQLite, small and app-friendly)

Each dictionary entry is stored once as compact JSON. A lookup table maps every written
form to its entries.

```sql
CREATE TABLE meta    (key TEXT PRIMARY KEY, value TEXT);          -- source version, build date, schema version
CREATE TABLE entries (id INTEGER PRIMARY KEY, common INTEGER, data TEXT);  -- data = compact JSON
CREATE TABLE terms   (term TEXT, entry_id INTEGER, kana INTEGER, common INTEGER);
CREATE INDEX terms_term ON terms(term);
```

- `entries.data` keeps what the popup needs:
  - kanji forms and readings (with "common" flags)
  - senses: English glosses, part of speech, usage notes (e.g. "usually written in kana")
  - nothing else (keeps size down)
- `terms` has a row for every kanji form and every reading. The app looks up the
  **dictionary form** Sudachi gives it (待って → 待つ), plus the reading, so homographs
  are told apart. Common entries are ranked first.
- `meta.schema_version` starts at `1`. The app refuses a file whose schema it doesn't
  know, instead of failing silently.

Size estimates, to be measured on the first build: about 60–100 MB as SQLite, about
15–25 MB compressed. The app's machine has little free disk, so the common-words-only
"lite" build (~1.5 MB source) is worth offering as a second asset.

## 5. Build and release process

1. **Fetch** the latest jmdict-simplified `jmdict-eng` release asset. Record its version
   tag (e.g. `3.6.2+20261123231529`).
2. **Convert** with `build/convert.py` → `jmdict-eng.sqlite`. Run `VACUUM` so the file is
   compact.
3. **Test** (`build/test_convert.py`):
   - known words resolve: 待つ → "to wait", 映画 → "movie", 見る → "to see"
   - kana-only lookup works (ラーメン)
   - the entry count is close to the previous release; a big drop means something broke
4. **Compress**: `jmdict-eng.sqlite.zst` (zstd) or `.gz` (simpler; Python can read it
   without extra packages).
5. **Checksum**: write `SHA256SUMS`.
6. **Publish** a GitHub Release tagged `jmdict-YYYY-MM-DD` with these assets:
   - `jmdict-eng.sqlite.gz`
   - `jmdict-eng-common.sqlite.gz` (optional lite build)
   - `SHA256SUMS`
   - release notes: source version, entry count, attribution text
7. **Update `manifest.json`** on the main branch to point at the new release.

Automation: `.github/workflows/release.yml`, run **monthly** (cron) plus on manual
dispatch. Monthly is plenty: JMdict changes daily, but slightly older data is fine for
learning. Skip the release when the source version hasn't changed since the last build.

## 6. How the app finds and verifies a dictionary

`manifest.json` (raw file on the main branch) is the single pointer:

```json
{
  "schema_version": 1,
  "latest": "jmdict-2026-11-27",
  "source": "jmdict-simplified 3.6.2+20261123231529",
  "assets": {
    "full":   { "url": "https://github.com/<you>/japanese_dictionary/releases/download/jmdict-2026-11-27/jmdict-eng.sqlite.gz",        "sha256": "…", "size": 0 },
    "common": { "url": "https://github.com/<you>/japanese_dictionary/releases/download/jmdict-2026-11-27/jmdict-eng-common.sqlite.gz", "sha256": "…", "size": 0 }
  }
}
```

Kotoba Cinema side:
- **First install:** the existing **Download models** step also fetches the dictionary
  (user's choice: full or lite). It verifies SHA-256, unpacks into the app's models
  folder, and checks `meta.schema_version`.
- **Updates happen only when the user asks** ("Check for dictionary update" button),
  never in the background. The app stays local-first; the only network request is for
  the manifest and the file, and no user data is sent.
- The app **pins a schema version**. A future breaking change (schema 2) gets a new
  manifest key, so older app versions keep downloading schema-1 files.
- Keep the previous dictionary file until the new one is verified, so a failed download
  never leaves the user without a dictionary.

## 7. Open questions

- Full only, or full + lite? (Disk space vs. coverage.)
- Add kanji details later from KANJIDIC2 (same EDRDG licence)? It would be a separate
  asset.
- Pitch accent: none of the free datasets checked so far has clearly compatible
  licensing. Leave it out unless one is verified.
- zstd vs gzip compression: gzip needs no extra dependency in the app.
- Who owns the repo/org name? It goes into the URLs above.
