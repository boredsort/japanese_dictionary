# Dictionary data licence

The dictionary files published in this repository's **Releases**
(`jmdict-eng.sqlite.gz`, `jmdict-eng-common.sqlite.gz`) are converted from **JMdict**.

> This product uses the JMdict dictionary file. This file is the property of the
> Electronic Dictionary Research and Development Group, and is used in conformance with
> the Group's licence.
>
> - JMdict: https://www.edrdg.org/jmdict/j_jmdict.html
> - EDRDG licence: https://www.edrdg.org/edrdg/licence.html

JMdict is licensed under the **Creative Commons Attribution-ShareAlike 4.0 International**
licence (CC BY-SA 4.0), https://creativecommons.org/licenses/by-sa/4.0/, together with the
conditions on the EDRDG licence page above.

The converted files are a derivative work and are distributed under **the same licence**.
Each release states the JMdict version (creation date) it was built from.

What the conversion changes: the XML is restructured into SQLite tables and compact JSON,
and tag entities are kept as their codes with the descriptions stored once in the
`meta` table. No entries, glosses or tags are added. Entries are removed only in the
`common` build, which contains just the entries marked common.

Anyone redistributing these files, or apps that ship or download them, must keep this
attribution, link to the licence, and pass on the same licence for the data. This does
not affect the licence of their own code.
