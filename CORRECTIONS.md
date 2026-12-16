# Corrections to `digest.db` and the data pipeline

This file documents a data-integrity audit of `digest.db` (the SQLite database of
Justinian's *Digest* produced by this pipeline), the bug that audit found, and the
fix applied in this copy of the repository.

## 1. The problem

An audit of `digest.db` found that the `bko_id` foreign key on the `text` table was
essentially unusable: when `text.bko_id` was joined to `bko.id` and the resulting
`bko.jurist_id` was compared against the `text`/`work`/`book` chain's own jurist
attribution, **19,219 of 21,055 text units (91.3%) pointed at the wrong `bko` row**.
For 32 of the 37 jurists, including Ulpianus (42.6% of the entire *Digest*), *every
single* text unit resolved to the wrong reference. The `work` and `book` tables, and
every other foreign key in the database, were unaffected (2 mismatches out of
21,055, both attributable to pre-existing boundary cases, not to this bug).

A worked example: the opening text unit of the *Digest*, D. 1.1.1 (Ulpianus, book 1
of the *Institutiones*), had `bko_id = 267` in the unpatched database, which
resolves to `bko.ref = 'Proc. 7-11 epist.'` — a work by a completely different
jurist, Proculus. It should resolve to `bko.id = 6`, `ref = 'Ulp. inst.'`.

## 2. Root cause

The bug is in `script/Ddf_IDs_002.py` and `sql/D_sql_load_data.py`, and traces to
two *different, incompatible* ways the pipeline numbered the 293 entries of the
Bluhme-Krüger Ordo (the "BKO", a classification of the works cited in the *Digest*):

* **`BKO_id`** (`script/Ddf_IDs_002.py`): built by alphabetically sorting the 293
  unique `BKO_key` label strings (`sorted(df.BKO_key.unique())`) and numbering them
  0–292 in that order. This is the id carried through `dump/Ddf_IDs_v003.csv` as the
  `BKO_id` column, and it is what the original (unpatched) `sql/D_sql_load_data.py`
  assigned directly to `text.bko_id`.

* **`bib_id`** (`script/Ddf_IDs_004.py`): built as the literal row-position
  (`DataFrame.index`) of each entry in `dump/BKO_v006.csv`/`BKO_v007.csv`/
  `BKO_v008.csv`. Critically, `BKO_v006.csv` had been **manually re-sorted** (grouped
  by jurist) relative to the earlier, canonical Bluhme-Krüger-ordered
  `BKO_v004.csv` (commit message: "Manually added title column in BKO"). This later,
  jurist-grouped `bib_id` is what `sql/D_sql_load_data.py` assigns as `bko.id`, the
  primary key of the `bko` table.

Both indices run 0–292 (293 entries), so nothing ever raised an error or a row-count
mismatch — but they are two unrelated permutations of the same range. Loading
`text.bko_id` straight from the first scheme while `bko.id` uses the second silently
scrambles every join between the two tables.

The one key that *is* stable and independently validated end-to-end by the
pipeline's own checks (`script/Ddf_BKO_check_1.py` through `_4.py`, each confirming
all 293 unique `BKO_key` labels match a `Work_ref` with 0 unmatched) is the
shorthand bibliographic label itself — e.g. `"Ulp. inst."` — which survives
unchanged into the final database as `bko.ref`.

## 3. The fix

`sql/D_sql_load_data.py` now builds a lookup from this stable label to `bko.id`
(`bko_ref_to_id`, built from `bko_df.ref` right after `bko_df` is constructed) and
resolves every text unit's `bko_id` by looking up its `BKO_key` label in that map,
instead of taking the mismatched `ids.BKO_id` column directly. The change is marked
inline in the script with `FIX:` comments; the original buggy line is kept as a
comment for reference. No other column, table, or script in the pipeline needed to
change — `work`, `book`, `jurist`, `section`, and the rest of `bko` were already
correct.

`sql/digest.db` in this repository has been regenerated with the fix applied, via an
equivalent SQLite-level patch (same lookup, applied directly to the shipped
database rather than by re-running the whole pipeline from the raw text — the
pipeline's intermediate CSV snapshots were used only to confirm the fix was
correct, not as the mechanism for producing this file). The result was verified by
re-running the same three-way jurist-consistency check used in the original audit:

* **Before:** 19,219 / 21,055 mismatches (91.3%)
* **After:** 0 / 21,055 mismatches (0.00%) — all 37 jurists at 100% internal
  consistency
* D. 1.1.1 now resolves to `bko.id = 6`, `ref = 'Ulp. inst.'`, `jurist = 'Ulpianus'`,
  as expected.

## 4. Minor issues: found, and now fixed

A second pass (18 December 2026) addressed every minor/lower-severity issue the
original audit had flagged but left alone. The fix script is kept in the repo as
`sql/fix_minor_data_issues.py` for a full, re-runnable record of exactly what
changed and why; the summary below is the same reasoning in prose.

### 4.1 The one remaining work/book mismatch

The original audit's work/book check had 2 mismatches out of 21,055 (both from one
book). Investigating that book (`book.id=101`, ref `"Furius 1 ad ed."`) found three
text units sharing it, two already correctly tagged `jurist_id=8`
(Furius Anthianus) / `bko_id=292` ("Furius ad ed.") and one (`text.id=812`)
incorrectly tagged `jurist_id=12` (Iulianus) / `bko_id=174` ("Iul. ex Minic."). The
book itself had never had a legitimate home: it was filed under `work.id=16`, a
row labelled "Iulianus / ex Minicio" that, on inspection, existed *only* to hold
this one misfiled book — no genuine Iulianus book pointed to it. Furius Anthianus
had no `work` row at all, despite having his own `bko` entry (`id=292`,
"ad edictum").

Fix: corrected `text.id=812` to match its two siblings (`jurist_id=8`,
`bko_id=292`); created a new `work` row (`id=250`, jurist Furius Anthianus, title
"ad edictum") since none existed; repointed `book.id=101` to it; deleted the
now-empty phantom `work.id=16`. The work/book check is now 0/21,055, matching the
`bko` check.

### 4.2 Duplicate `work` rows

Of the 13 pairs the original "same jurist + same `ref`" query flagged, only 7 were
genuine duplicates (identical `ref` *and* `title`, one arbitrarily split across two
ids by the pipeline). The other 6 apparent "pairs" (Marcellus, Marcianus, and a
3-way group under Paulus) were a false positive of that query: they share only a
*missing* `ref` (`NULL`/`"nan"`), while their `title`s show they are genuinely
different works. Those were correctly left as separate rows.

The 7 genuine duplicates were merged (books repointed to the majority id, the
minority row deleted): Gaius *ad edictum provinciale*, Gaius *regularum*,
Papinianus *de adulteriis*, Paulus *de adulteriis*, Paulus *regularum*, Pomponius
*enchiridii*, Ulpianus *regularum*.

### 4.3 Duplicate `book_no` within the same work

All 6 flagged groups turned out to be the same underlying book, split into two
rows by an inconsistency in the source text: five by stray punctuation or
whitespace (an extra period or double space in the `ref`, e.g. `"Call. 0 x."` vs
`"Call. 0. x."`), and one — Iavolenus's epitome of Labeo's posthumous works, book
6 — by an inconsistent citation abbreviation (`"Iav. 6 ex post. Labeonis."` vs
`"Lab. 6 ex post. Labeonis."`); every text unit under both ids already correctly
carried `jurist_id` = Iavolenus, confirming it's one book cited two ways rather
than a real jurist mix-up. Each pair was merged (texts repointed to whichever id
had more of them, the other row deleted).

### 4.4 Duplicate `bko_rev_no`

`bko.id=233` ("Marcell. l. s. resp.", `bko_no=59`) had `bko_rev_no=46`, colliding
with `bko.id=11`. Every other entry near it in the sequence (`bko_no` 57, 58, 60,
61) has `bko_rev_no == bko_no`; and 59 was the *only* number missing from the
overall 1-275 `bko_rev_no` sequence. Both facts point the same way, so
`bko.id=233`'s `bko_rev_no` was corrected from 46 to 59.

**Superseded — see §5.** This was a reasonable inference from the data alone, but
it was wrong: 59 turned out to be `bko.id=233`'s own Krüger number (`bko_no`),
not its Honoré number. The real fix, confirmed directly against Honoré's 2006
article, is in §5.

### 4.5 Literal `"nan"` strings

185 cells across `work.title` (5), `work.ref` (14), `bko.mass` (25),
`bko.group_type` (25), `bko.group_name` (111) and `bko.title` (5) held the literal
text `"nan"` (a pandas-to-SQL export artifact) instead of a proper SQL `NULL`. All
185 were set to `NULL`.

### 4.6 Result

Row counts after these fixes: `work` 250 → 243 (7 duplicates merged, 1 phantom
deleted, 1 new row added), `book` 1,381 → 1,375 (6 duplicates merged), `text`
unchanged at 21,055 (one row corrected in place, none added or removed). Every
check this document uses to describe the database — referential integrity, the
three-way jurist consistency check (both via `bko` and via `work`/`book`), the
duplicate scans, and the `"nan"` scan — now returns clean.

## 5. Correcting §4.4: the real Honoré number is "46 bis", not 59

§4.4's fix (46 → 59) assumed the collision was a simple transcription slip. It
wasn't: 59 is `bko.id=233`'s own Krüger number — already correctly stored,
untouched, in `bko_no` — not its Honoré number at all.

The real answer, confirmed directly against Honoré's 2006 article ("Justinian's
Digest. The distribution of authors and works to the three committees," *Roman
Legal Tradition* 3 (2006): 1–47): Honoré's revised number for "Marcell. l. s.
resp." (Marcellus 1 *responsorum*) is **"46 bis"** — an intercalary number he
inserts between his own 46 (`bko.id=11`, "Ulp. l. s. reg.") and 47, keeping both
in group `g` ("regulae"). The original pipeline's loader evidently truncated
"46 bis" down to "46" when populating `bko_rev_no`, which is exactly what
created the collision in the first place — and exactly why §4.4's pattern-based
guess (which only had the *numbers* to go on, not Honoré's own text) landed on
the wrong resolution.

"46 bis" isn't representable as a plain integer, so `bko_rev_no`'s column type
was widened from `smallint` to `varchar(10)` (see `D_sql_create_tables.py`).
Nothing joins on `bko_rev_no` — the real relational link is `text.bko_id` →
`bko.id` — so widening it is safe; every other row's existing integer value is
preserved, just stored as its text form (e.g. `46` → `"46"`). Fix and
verification: `sql/fix_bko_rev_no_46bis.py`.

## 6. Repository hygiene

This copy of the repository omits a small number of files from the original GitLab
repository that are build/editor artifacts rather than project content:
`__pycache__/` (compiled `.pyc` bytecode), `.ipynb_checkpoints/` (Jupyter
autosave copies of the notebooks already present in `demo/`), and a stray Vim swap
file (`dump/.ROMTEXT.txt.swp`).

By request, this copy also omits the `dump/` folder's ~70 intermediate CSV/text
snapshots from the data pipeline (e.g. the eight successive `BKO_v00X.csv`
versions, the many `Ddf_v1XX.csv` text-unit snapshots, the NLP/word-embedding
corpora and TF-IDF matrices). These are reproducibility artifacts of the pipeline
runs, not inputs needed to use the database; the final `sql/digest.db` is the
object of record. All of the pipeline scripts that reference these files
(`script/*.py`) are kept as-is for documentation of the method, but will need the
original `dump/` inputs (available on request, or regenerable by re-running the
pipeline against the source text) if anyone wants to re-run them from scratch.
One `images/` file, `norm_top50_ward_euc_clusters.png` (a clustering diagnostic
plot, ~425 KB), was also left out for the same reason - everything else in
`images/` is included, preferring the rendered `.svg`/`.png`/`.jpg` form of each
diagram over its editable `.graphml` (yEd) source where both existed.
