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

## 4. Other issues noted but not altered

The original audit also flagged a small number of minor, lower-severity issues that
are **not** changed in this copy of the database, and are left as documented known
issues for a future pass:

* A handful of literal string `"nan"` values in some text columns (from pandas
  `NaN`s being cast to `str` at export time rather than being left as proper SQL
  NULLs).
* A small number of duplicate rows in the `work` table and duplicate `book_no` /
  `bko_rev_no` values.

None of these affect the `bko`/`text` linkage fixed above, and none were found to
be as severe as the primary bug.

## 5. Repository hygiene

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
