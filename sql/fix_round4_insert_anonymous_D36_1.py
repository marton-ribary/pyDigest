"""
Round 4 fix (B.2): insert the three passages of D.36.1 that are entirely
absent from the live `text` table: D.36.1.45, D.36.1.84, D.36.1.85.

Confirmed missing by direct query before this fix:
  - D.36.1.45: a gap between passage_no 44 and 46 (both present).
  - D.36.1.84/85: the live db's D.36.1 title stopped dead at passage_no=83
    (MAX(passage_no)=83 for book_no=36, section_no=1). Marton confirmed
    against Mommsen directly that 85 is indeed the title's last passage,
    so 84 and 85 are the only two missing beyond 83 -- nothing further.

Text supplied by Marton, from Mommsen's edition. All three passages are
printed there in italics and WITHOUT a jurist/work headnote (i.e. they are
anonymous interpolations into the title, not attributed to any named
jurist). Per Marton's explicit instruction, stored here with NO
attribution at all:
  - jurist_id, bko_id, book_id, header: all NULL. (None of these columns
    are declared NOT NULL in the schema, and NULL foreign keys trivially
    satisfy referential-integrity checking, so this does not violate any
    constraint. These three rows are nonetheless the first NULLs of any
    kind anywhere in the 21,055-row `text` table -- see CORRECTIONS.md
    section 8 for the implications this has for anything downstream that
    assumes every text unit resolves to a jurist/work/book.)
  - book_no/section_no/passage_no/textunit_no/section_id: filled in
    normally -- these are just the standard Digest citation numbers and
    are unaffected by the attribution question. section_id=223 matches
    the neighbouring passages (title: "ad senatus consultum trebellianum").

The leading/trailing "..." (U+2026) in each passage is kept literally, per
Marton's explicit instruction: this is how Mommsen marks these specific
anonymous insertions, distinct from the existing "^...^" caret convention
already used elsewhere in this table for ordinary mid-sentence manuscript
lacunae (see e.g. text.id 6463, 6612, 6664, 7405) -- that convention is
untouched here. Only cosmetic whitespace (a stray space before a comma,
most likely a transcription artifact, not part of Mommsen's own
typesetting) has been normalised.
"""
import sqlite3, shutil

SRC = "./digest.db"
BAK = "./digest_before_round4_insert_D36_1.db"
shutil.copyfile(SRC, BAK)

con = sqlite3.connect(SRC)
con.execute("PRAGMA foreign_keys = OFF")
cur = con.cursor()

rows = [
    (45, "\u2026 Qui rogatus est restituere quod ex bonis alicuius ad eum peruenit, "
         "ea restituit quae ex hereditate habet, non quae habet ex persona sua \u2026"),
    (84, "\u2026 Si quis eum, quem debere sibi dicit eo negante, heredem scripserit "
         "eumque rogauerit, ut hereditatem restituat alii, uideamus de iure debiti \u2026"),
    (85, "\u2026 Si filio familias hereditas restituta sit, uideamus, quatenus actiones "
         "hereditariae post emancipationem ei et in eum dentur"),
]

# --- sanity checks before changing anything ---
cur.execute("SELECT COUNT(*) FROM text WHERE book_no=36 AND section_no=1 AND passage_no IN (45,84,85)")
assert cur.fetchone()[0] == 0, "one of these passages already exists"
cur.execute("SELECT MAX(passage_no) FROM text WHERE book_no=36 AND section_no=1")
assert cur.fetchone()[0] == 83
cur.execute("SELECT MAX(id) FROM text")
next_id = cur.fetchone()[0] + 1

log = []
for passage_no, text in rows:
    cur.execute(
        """INSERT INTO text
           (id, text, section_id, jurist_id, header, book_no, section_no,
            passage_no, textunit_no, bko_id, book_id)
           VALUES (?, ?, 223, NULL, NULL, 36, 1, ?, 0, NULL, NULL)""",
        (next_id, text, passage_no),
    )
    log.append(f"inserted text.id={next_id} for D.36.1.{passage_no}")
    next_id += 1

con.commit()

# --- verification ---
cur.execute("PRAGMA integrity_check")
assert cur.fetchone() == ("ok",)
cur.execute("PRAGMA foreign_key_check")
assert cur.fetchall() == []

cur.execute(
    "SELECT id, passage_no, textunit_no, section_id, jurist_id, header, bko_id, book_id, text "
    "FROM text WHERE book_no=36 AND section_no=1 AND passage_no IN (45,84,85) ORDER BY passage_no"
)
for r in cur.fetchall():
    print(r)

cur.execute("SELECT MIN(passage_no), MAX(passage_no), COUNT(DISTINCT passage_no) FROM text WHERE book_no=36 AND section_no=1")
print("D.36.1 passage_no range / distinct count now:", cur.fetchone())
cur.execute("SELECT COUNT(*) FROM text WHERE jurist_id IS NULL")
print("total NULL-jurist rows in db now:", cur.fetchone()[0])

con.execute("VACUUM")
con.close()
for l in log:
    print(l)
print("OK")
