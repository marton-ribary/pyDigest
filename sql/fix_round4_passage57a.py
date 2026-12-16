"""
Round 4 fix (B.6): recover D.23.2.57a.

D.23.2.57a is a distinct, lettered Digest fragment -- Marcianus's note on a
rescript quoted from book 2 of Papinian's monograph "de adulteriis" -- not
a continuation of D.23.2.57 (Marcianus's own Institutiones, book 2). The
pipeline's documented policy for a lettered reference ("text units split
by Mommsen and marked with a trailing letter... are merged into one long
text unit", Ddf_documentation.md) is meant for one long sentence by one
author split purely to avoid renumbering -- it does not fit an intercalated,
separately-introduced fragment from a different source. Applied here
anyway, it merged the rescript's text into text.id=7122 (passage 57) via
an in-line "^a^" marker, but dropped the one clause that actually makes it
fragment 57a: "In libro secundo de adulteriis Papiniani Marcianus notat:"
("In the second book of Papinian's On Adulteries, Marcianus notes:").

Confirmed directly against Marton's photograph of Mommsen's page: the
rescript text already sitting in text.id=7122 after "^a^" is exactly
D.23.2.57a's content (word for word, modulo u/v spelling -- Mommsen's page
prints "Diuus...Mouemur...auunculi...auia...uestrorum", already stored
here as "Divus...Movemur...avunculi...avia...vestrorum", matching this
db's existing v-normalisation convention). Only the introductory clause
was missing.

Also recovered no other content: Mommsen's apparatus footnote marker "1"
after "Divus" (no footnote text visible, and no footnote markers appear
anywhere else in this corpus) and the marginal "[Pon. 42, 1" cross-reference
and "S" (Sabinian) mass marker are typesetting/apparatus, not body text,
and are omitted here exactly as they are omitted everywhere else in this
database.

Schema: `passage_no` is a tinyint (plain integer) and cannot hold a letter
suffix. Per Marton's decision, a new nullable `passage_suffix` TEXT column
is added to `text` (NULL for all other rows) to hold it.

Fix:
  1. Add `text.passage_suffix` (nullable TEXT).
  2. Trim text.id=7122 back to passage 57's own, complete sentence.
  3. Insert a new row for 57a: passage_no=57, passage_suffix='a',
     jurist_id=19 (Marcianus -- he wrote the note), header set to describe
     it as his note, bko_id and book_id left NULL (Honore's BKO appendix
     does not catalogue this gloss at all -- checked directly against the
     already-parsed appendix text, no entry for a Marcianus note on
     Papinian anywhere in it).
"""
import sqlite3, shutil

SRC = "./digest.db"
BAK = "./digest_before_round4_passage57a.db"
shutil.copyfile(SRC, BAK)

con = sqlite3.connect(SRC)
con.execute("PRAGMA foreign_keys = OFF")
cur = con.cursor()

OLD_7122 = ('Qui in provincia officium aliquid gerit, prohibetur etiam consentire filio suo '
            'uxorem ducenti. ^a^ Divus Marcus et Lucius imperatores Flaviae Tertullae per '
            'mensorem libertum ita rescripserunt: "Movemur et temporis diuturnitate, quo '
            'ignara iuris in matrimonio avunculi tui fuisti, et quod ab avia tua collocata '
            'es, et numero liberorum vestrorum: idcircoque cum haec omnia in unum concurrunt, '
            'confirmamus statum liberorum vestrorum in eo matrimonio quaesitorum, quod ante '
            'annos quadraginta contractum est, perinde atque si legitime concepti fuissent".')

NEW_7122 = ('Qui in provincia officium aliquid gerit, prohibetur etiam consentire filio suo '
            'uxorem ducenti.')

RESCRIPT = ('Divus Marcus et Lucius imperatores Flaviae Tertullae per mensorem libertum ita '
            'rescripserunt: "Movemur et temporis diuturnitate, quo ignara iuris in matrimonio '
            'avunculi tui fuisti, et quod ab avia tua collocata es, et numero liberorum '
            'vestrorum: idcircoque cum haec omnia in unum concurrunt, confirmamus statum '
            'liberorum vestrorum in eo matrimonio quaesitorum, quod ante annos quadraginta '
            'contractum est, perinde atque si legitime concepti fuissent".')

TEXT_57A = 'In libro secundo de adulteriis Papiniani Marcianus notat: ' + RESCRIPT

# --- sanity checks ---
cur.execute("SELECT text FROM text WHERE id=7122")
assert cur.fetchone()[0] == OLD_7122
cur.execute("SELECT COUNT(*) FROM text WHERE book_no=23 AND section_no=2 AND passage_no=57")
assert cur.fetchone()[0] == 1
cur.execute("PRAGMA table_info(text)")
cols = [c[1] for c in cur.fetchall()]
assert 'passage_suffix' not in cols

# --- 1. schema: add passage_suffix ---
cur.execute("ALTER TABLE text ADD COLUMN passage_suffix TEXT")

# --- 2. trim passage 57 back to its own content ---
cur.execute("UPDATE text SET text=? WHERE id=7122", (NEW_7122,))

# --- 3. insert 57a ---
cur.execute("SELECT MAX(id) FROM text")
new_id = cur.fetchone()[0] + 1
cur.execute(
    """INSERT INTO text
       (id, text, section_id, jurist_id, header, book_no, section_no,
        passage_no, passage_suffix, textunit_no, bko_id, book_id)
       VALUES (?, ?, 223, 19, 'Marcian. not. ad Pap. de adult.', 23, 2, 57, 'a', 0, NULL, NULL)""",
    (new_id, TEXT_57A),
)

con.commit()

# --- verification ---
cur.execute("PRAGMA integrity_check")
assert cur.fetchone() == ("ok",)
cur.execute("PRAGMA foreign_key_check")
assert cur.fetchall() == []

cur.execute("SELECT id, passage_no, passage_suffix, jurist_id, header, text FROM text WHERE id IN (7122, ?)", (new_id,))
for r in cur.fetchall():
    print(r)
cur.execute("SELECT COUNT(*) FROM text WHERE passage_suffix IS NOT NULL")
print("rows with a passage_suffix set:", cur.fetchone()[0])
cur.execute("SELECT COUNT(*) FROM text WHERE jurist_id IS NULL")
print("rows with jurist_id NULL (should still be 3, the D.36.1 ones):", cur.fetchone()[0])

con.execute("VACUUM")
con.close()
print("OK, new text.id =", new_id)
