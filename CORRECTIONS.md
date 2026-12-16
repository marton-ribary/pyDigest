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

## 6. Correcting §4.2: 6 of the 7 "duplicates" were two distinct works, not one

§4.2's merge treated all 7 same-jurist/same-`ref` `work` pairs alike: identical
`ref` and `title` on both rows was taken as evidence of one work accidentally
split across two ids. For one pair that's correct. For the other six it isn't —
each is a multi-book treatise and a separately transmitted *liber singularis*
(single-book) edition of the same title, not a duplicate row.

Two independent external sources confirm this. Otto Lenel's *Palingenesia Iuris
Civilis* (1889) lists, for each of the six, a multi-book heading immediately
followed by its own "LIBER SINGULARIS" heading (e.g. for Paulus *regularum*:
"REGULARUM LIBRI VII" ending and "REGULARUM LIBER SINGULARIS" beginning on the
very next page, vol. I pp. 1222–1223). Honoré's reconstruction of the
Bluhme-Krüger Ordo ("Justinian's Digest: The Distribution of Authors and Works
to the Three Committees," *Roman Legal Tradition* 3 (2006): 1–47, unchanged on
this point in the 2008 revision) lists each as its own numbered entry with its
own book count and no book-range suffix tying it to the other: BK 29 "Papininus
[*sic*] 2 *de adulteriis*" / BK 30 "Papinianus 1 *de adulteriis*"; BK 31 "Paulus
3 *de adulteriis*" / BK 77 "Paulus 1 *de adulteriis*"; BK 39 "Paulus 1
*regularum*" / BK 43 "Paulus 7 *regularum*"; BK 37 "Ulpianus 7 *regularum*" /
BK 46 "Ulpianus 1 *regularum*"; BK 248 "Pomponius 2 *enchiridii*" / BK 249
"Pomponius 1 *enchiridii*"; BK 223 "Gaius 3 *regularum*" / BK 224 "Gaius 1
*regularum*". In each case the plain title with no `lib.` range, paired with a
*different* book count rather than a repeated one, is Honoré's signature for
two separate works — contrast Gaius *ad edictum provinciale* (BK 7, 98, 104,
...), where "30" repeats across every entry and each title's `lib.` range tiles
the same 30-book work with no overlap: genuinely one work, read in several
installments.

The database's own `book` table already carried the matching signal, untouched
by §4.2's merge: in each of the six pairs, the minority work's sole book is
`book_no=0` with a `ref` already marked `l. s.` (*liber singularis*) — e.g.
`book.id=192`, `"Gai. l. s. reg."` — the same convention the database already
uses elsewhere for standalone single-book works (e.g. `book.id=337`, `"Iul. ad
Urs. Ferocem."`). §4.2 treated that row as just another installment of the
majority work's numbered sequence; it is not. Gaius *ad edictum provinciale*
has no such row on either side (work.id=17's sole book is plain `book_no=1`),
which is the other half of why it alone was left merged.

Fix: the 6 affected `work` rows (Papinianus *de adulteriis*, Paulus *de
adulteriis*, Paulus *regularum*, Pomponius *enchiridii*, Ulpianus *regularum*,
Gaius *regularum*) were restored at their original ids, each holding its own
`book_no=0` row moved back off the majority id; §4.2's merge of Gaius *ad
edictum provinciale* (work.id 17/19) stands. `work` row count: 243 → 249.
Fix and verification: `sql/fix_round4_unmerge_distinct_works.py`.

## 7. Correcting bko.id=244 (BK 94): Labeo, not Iavolenus — **on Honoré's authority**

> **This correction is made on the authority of Honoré, not of the database's
> own internal evidence.** It reverses a mistake Honoré identifies in
> Krüger's original BK Ordo itself, not a mistake introduced by this
> pipeline. See the quotation below before changing it back.

Honoré, *Justinian's Digest: The Distribution of Authors and Books* (2006),
p. 13:

> "Finally Labeo should be accounted Sabinian, since all the texts from the
> first book of his posteriora epitomised Iavolenus, and some from the
> second book belong to that mass. The attribution of this work by the BK
> Ordo to Iavolenus was a mistake."

Honoré's appendix catalogues this 10-book work four times, as two
cross-referenced author/epitomator pairs covering its two halves:

```
93 bis (from Krueger 265). Labeo 10 posteriorum a Iavoleno
        epitomatorum lib. 1-2 init.        [1st half, Labeo's own work]
94.     Iavolenus 10 ex posterioribus Labeonis lib. 1-2 init.
        (for later books see 265 bis)      [1st half, Iavolenus's epitome]
265.    Labeo 10 posteriorum a Iavoleno epitomatorum lib. 2 fin.-10
                                            [2nd half, Labeo's own work]
265 bis. Iavolenus 10 posteriorum Labeonis lib. 2 fin.-10
                                            [2nd half, Iavolenus's epitome]
```

Krüger's original BK Ordo only numbered the Iavolenus-view entry (94);
Honoré's revision re-files it as "93 bis" — immediately after BK 93, in the
Sabinian mass, as Labeo's own work, epitomised by Iavolenus.

The database had already collapsed both halves of this 10-book work into a
single `work` row (id=50, 10 `book` rows) tied to a single `bko` catalogue
row (id=244, `bko_no=94`, jurist_id=11/Iavolenus). There is no second row
for the 265/265 bis pair to correct separately — that half was never
represented as its own entry. Honoré's conclusion ("Labeo should be
accounted Sabinian") is about the work as a whole, not only its first
half, so the fix reattributes the entire collapsed unit — `bko.id=244`,
`work.id=50`, its 9 `book` rows, and the 154 `text` rows that cite it —
from Iavolenus (jurist_id=11) to Labeo (jurist_id=14):

| field | before | after |
|---|---|---|
| `bko.jurist_id` | 11 (Iavolenus) | 14 (Labeo) |
| `bko.ref` | `Iav. ex post. Labeonis.` | `Lab. post.` |
| `bko.title` | `ex posterioribus Labeonis` | `posteriorum a Iavoleno epitomatorum` |
| `bko.bko_rev_no` | `94` | `93 bis` |
| `bko.bko_no` | 94 | 94 (unchanged — Krüger's original) |
| `bko.mass` | S (Sabinian) | S (unchanged — already correct) |
| `work.jurist_id` | 11 | 14 |
| `book.ref` (×9) | `Iav. N ex post. Labeonis.` | `Lab. N post.` |
| `text.jurist_id` (×154) | 11 | 14 |

A `note` on `bko.id=244` records the same Honoré citation at the data
level, so the correction's authority travels with the row.

Corroborating signal already in the database: once this row moves,
Iavolenus's five remaining `bko` rows are all Edictal (`E`) — this was his
only Sabinian-mass entry, and it no longer fits his otherwise-uniform
profile once reattributed.

**Not fixed here, deliberately out of scope**: Honoré's second half of the
work (the 265 / 265 bis pair) and the general author-vs-epitomator
distinction his four-entry structure preserves. Representing these would
need the same person/role schema extension already flagged — and
deferred — for the Labeo/Iavolenus item in the project's open-items list
(see `claude/digest_db_audit_findings.md`). Treat this fix as resolving the
specific BK 94/93 bis mistake Honoré names, not as a full model of the
work's compilation history.

Fix and verification: `sql/fix_round4_labeo_bko94.py`.

### Checked in passing: does the database account for every Honoré "bis" label?

Honoré's appendix uses "bis" for exactly three entries: **46 bis**, **93
bis**, **265 bis**.

| Honoré label | in this db? |
|---|---|
| 46 bis | ✅ `bko.id=233`, `bko_rev_no='46 bis'` (round 3) |
| 93 bis | ✅ `bko.id=244`, `bko_rev_no='93 bis'` (this fix) |
| 265 bis | ❌ not present — see above; this is the un-modeled second half of the same work, not a separate missed fix |

## 8. Inserting D.36.1.45, .84 and .85 (open item B.2): three anonymous passages, no headnote

B.2 flagged D.36.1.45 as missing entirely from `text` (a gap between passage_no 44 and 46, both
present). Checking further at Marton's prompt found the title's import stops dead at
passage_no=83 — nothing at all beyond it. Marton confirmed against Mommsen directly that 85 is
D.36.1's actual last passage, so 84 and 85 are the only two missing beyond 83; nothing further
in this title is absent.

All three passages are printed in Mommsen's edition in italics and **without** a jurist/work
headnote — anonymous insertions into the title, not attributed to any named jurist. Checked the
schema before deciding how to store that: of `text`'s 11 columns, only `text` itself (the Latin)
is declared `NOT NULL`; `jurist_id`, `header`, `bko_id`, `book_id` and `section_id` are all
nullable, and a NULL foreign key trivially satisfies referential-integrity checking, so leaving
them NULL violates nothing. It is, however, a first for this table: every one of the other
21,055 rows has all of these fields populated — zero NULLs anywhere before this fix. Anything
downstream (our own three-way jurist-consistency check, and whatever eventually renders
jurist/work/BKO groupings on the Index 2.0 site) needs to treat a NULL `jurist_id` as "no known
author," not as a bug to chase or silently drop.

Fix, on Marton's explicit instruction: inserted `text.id` 21055–21057 with `jurist_id`,
`header`, `bko_id` and `book_id` all NULL; `book_no=36`, `section_no=1`, `passage_no=45/84/85`,
`textunit_no=0`, `section_id=223` (matching the neighbouring passages, title "ad senatus
consultum trebellianum") filled in normally — the Digest citation itself is unaffected by the
attribution question. The leading/trailing "…" in each passage is kept **literally**, per
Marton's explicit instruction: this is how Mommsen marks these specific anonymous insertions,
distinct from the "^...^" caret convention already used elsewhere in this table for ordinary
mid-sentence manuscript lacunae (e.g. `text.id` 6463, 6612, 6664, 7405) — that convention is
untouched. Only a stray space before a comma (almost certainly a transcription artifact, not
part of Mommsen's own typesetting) was normalised.

D.36.1 is now a complete, gap-free passage_no range 1–85. B.2 is resolved as far as this db can
resolve it. Fix and verification: `sql/fix_round4_insert_anonymous_D36_1.py`.

## 9. Recovering D.23.2.57a (open item B.6): a new `passage_suffix` column, and a mis-merge undone

B.6 flagged D.23.2.57a as not fitting the `book_no`/`section_no`/`passage_no` model: `passage_no`
is a plain `tinyint`, with nowhere to put a letter suffix. Marton confirmed against Mommsen that
57a is real, and — crucially — that it is Marcianus's *note* on a rescript quoted from book 2 of
Papinian's *de adulteriis*, not a continuation of Marcianus's own *Institutiones* (D.23.2.57,
the passage immediately before it).

That distinction mattered more than it first looked. The pipeline's own documented policy for a
lettered reference heading (`Ddf_documentation.md`: "text units split by Mommsen and marked with
a trailing letter... are merged into one long text unit", the join marked in-line with `^a^`) is
designed for one long sentence by one author, split purely to avoid renumbering later text
units — not for an intercalated fragment introduced from a different source. Applied here
anyway, it had merged 57a's rescript text into `text.id=7122` (passage 57) behind an `^a^`
marker, but dropped the one clause that actually identifies it as fragment 57a: "*In libro
secundo de adulteriis Papiniani Marcianus notat:*" ("In the second book of Papinian's *On
Adulteries*, Marcianus notes:"). Confirmed directly against Marton's photograph of Mommsen's
page: the rescript text already in `text.id=7122` matched 57a's content word for word (modulo
u/v spelling — Mommsen's page prints "Diuus...Mouemur...auunculi...auia...uestrorum"; this
corpus already stores it v-normalised, "Divus...Movemur...avunculi...avia...vestrorum", matching
every other row). Mommsen's own footnote marker and marginal cross-reference/mass-letter next to
57a are apparatus, not body text, and are omitted here exactly as such marks are omitted
everywhere else in this corpus.

Fix:
1. Added `text.passage_suffix` (nullable `TEXT`, NULL on every other row) — a small, additive
   schema change, Marton's explicit choice over the alternatives.
2. Trimmed `text.id=7122` back to passage 57's own, complete sentence ("*Qui in provincia
   officium aliquid gerit, prohibetur etiam consentire filio suo uxorem ducenti.*").
3. Inserted a new row for 57a (`text.id=21058`): `passage_no=57`, `passage_suffix='a'`,
   `jurist_id=19` (Marcianus — he wrote the note), `header='Marcian. not. ad Pap. de adult.'`,
   with the recovered introductory clause prepended to the already-present (reused, not
   re-transcribed) rescript text. `bko_id` and `book_id` left NULL: Honoré's BKO appendix does
   not catalogue this gloss at all (checked directly against the already-parsed appendix text —
   no entry anywhere for a Marcianus note on Papinian), consistent with it being an appended
   editorial note rather than an independently-excerpted work in Bluhme's scheme.

In passing, also normalised the three B.2 insertions (§8 above, D.36.1.45/.84/.85) from
Mommsen's literal "u" spelling to this corpus's v-normalised convention (e.g.
peruenit→pervenit, uideamus→videamus), on the same authority (Marton, matching the convention
this fix surfaced).

Fix and verification: `sql/fix_round4_passage57a.py`, `sql/fix_round4_normalize_uv_b2.py`.

## 10. Correcting bko.group_name for group 18 (open item B.6, "ad Sabinum" review flag)

The partner's audit flagged this as a review item, not a proposed fix: `group_name='ad Sabinum'`
on the four `group_type='a', group_no=18` rows was "at least internally consistent but
unverified against Honoré's article." Checked directly against Honoré's 2006 appendix (already
parsed for B.3/B.5): `group_no=18` (`group_type='a'` = Honoré's authorship-based groups)
corresponds to his roman-numeral group **(xviii)**:

> **(xviii) Tryphoninus group. A.**
> 219. Tryphoninus 21 *disputationum* lib. 1–12
> 220. Paulus 3 *manualium*
> 221. Tryphoninus 21 *disputationum* lib. 13–21
> 222. Paulus 3 *decretorum*

— matching the four `bko` rows on file exactly (`bko_no` 219/220/221/222, same jurists, same
book counts). Honoré's own name for this group is "**Tryphoninus group**," not "ad Sabinum."
"ad Sabinum" is in fact the correct name of a *different* group — Honoré's "(i) ad Sabinum
group. S." (`group_type='s', group_no=1`: Ulpianus/Pomponius/Paulus's commentaries *ad
Sabinum*), which the database already stores correctly and separately. Group 18's name had
been overwritten with group 1's somewhere in the pipeline.

Fix: `bko.group_name` 'ad Sabinum' → 'Tryphoninus group' for the 4 rows with `group_type='a',
group_no=18` (`bko.id` 288, 109, 289, 110). `group_type`/`group_no` untouched — only the name
was wrong. Fix and verification: `sql/fix_round4_group18_name.py`.

## 11. Repository hygiene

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
