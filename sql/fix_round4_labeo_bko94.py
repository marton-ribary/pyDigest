"""
Round 4 fix: correct the jurist attribution of BK Ordo entry 94.

Authority: A.M. Honore, "Justinian's Digest: The Distribution of Authors and
Books" (2006), p. 13:

    "Finally Labeo should be accounted Sabinian, since all the texts from
    the first book of his posteriora epitomised Iavolenus, and some from
    the second book belong to that mass. The attribution of this work by
    the BK Ordo to Iavolenus was a mistake."

Honore's appendix (2006/2008) catalogues this 10-book work FOUR times, as
two cross-referenced pairs (author-view / epitomator-view) covering the
work's two halves:

    93 bis (from Krueger 265). Labeo 10 posteriorum a Iavoleno
            epitomatorum lib. 1-2 init.      [= first half, Labeo's view]
    94.     Iavolenus 10 ex posterioribus Labeonis lib. 1-2 init.
            (for later books see 265 bis)    [= first half, Iavolenus's view]
    265.    Labeo 10 posteriorum a Iavoleno epitomatorum lib. 2 fin.-10
                                               [= second half, Labeo's view]
    265 bis. Iavolenus 10 posteriorum Labeonis lib. 2 fin.-10
                                               [= second half, Iavolenus's view]

Krueger's original BK Ordo only numbered the Iavolenus-view entries (94 and,
implicitly, its continuation); Honore's revision re-files 94 as "93 bis"
(i.e. immediately after 93, in the Sabinian mass, as Labeo's own work,
epitomised by Iavolenus) and adds a second pair (265 / 265 bis) for the
work's second half.

Scope of this fix: the live db has already collapsed BOTH halves of this
10-book work into a single work (id=50, jurist_id=11/Iavolenus, 10 "book"
rows, book_no 1-10) tied to a single bko catalogue row (id=244, bko_no=94).
There is no separate db row for the second-half pair (265 / 265 bis) to
correct independently -- it was never represented. Honore's overall
conclusion ("Labeo should be accounted Sabinian") covers the whole work,
not only its first half, so this fix reattributes the entire collapsed
unit (bko id=244, work id=50, its 9 book rows, and the text rows that cite
it) from Iavolenus to Labeo, consistent with the db's existing (collapsed)
granularity. The finer author/epitomator + first-half/second-half split
that Honore's appendix preserves is NOT modeled here; it would require the
same person/role schema extension already flagged (and deferred) as the
Labeo/Iavolenus item in the project's open-items list. See CORRECTIONS.md
section 8 and the note left on bko.id=244 below.

bko_no (94) is left untouched, per the established convention that bko_no
is Krueger's original, unchanged number; bko_rev_no is updated to Honore's
revised label "93 bis".
"""
import sqlite3, shutil

SRC = "./digest.db"
BAK = "./digest_before_round4_labeo_bko94.db"
shutil.copyfile(SRC, BAK)

con = sqlite3.connect(SRC)
con.execute("PRAGMA foreign_keys = OFF")
cur = con.cursor()

HONORE_NOTE = (
    "Jurist corrected from Iavolenus (11) to Labeo (14) on the authority of "
    "Honore 2006, p.13: \"Finally Labeo should be accounted Sabinian, since "
    "all the texts from the first book of his posteriora epitomised "
    "Iavolenus, and some from the second book belong to that mass. The "
    "attribution of this work by the BK Ordo to Iavolenus was a mistake.\" "
    "Honore's revised number for this entry is 93 bis (cf. BK 93, Volusius "
    "Maecianus); Kruger's original number (94) is kept in bko_no. The "
    "work's second half (Honore's cross-referenced 265 / 265 bis pair) is "
    "not modeled separately in this db -- see CORRECTIONS.md section 8."
)

# --- sanity checks before changing anything ---
cur.execute("SELECT jurist_id, ref, mass, bko_no, bko_rev_no, title, number_of_books, note FROM bko WHERE id=244")
row = cur.fetchone()
assert row == (11, 'Iav. ex post. Labeonis.', 'S', 94, '94', 'ex posterioribus Labeonis', 10, None), row

cur.execute("SELECT jurist_id, title, ref FROM work WHERE id=50")
row = cur.fetchone()
assert row == (11, 'ex posterioribus Labeonis', 'ex posterioribus Labeonis lib. 1-2 init.'), row

cur.execute("SELECT id, book_no, ref FROM book WHERE work_id=50 ORDER BY book_no")
books = cur.fetchall()
assert [b[1] for b in books] == [1, 2, 3, 4, 5, 6, 8, 9, 10], books
for bid, bno, bref in books:
    assert bref == f"Iav. {bno} ex post. Labeonis.", (bid, bno, bref)

cur.execute("SELECT COUNT(*) FROM text WHERE bko_id=244 AND jurist_id<>11")
assert cur.fetchone()[0] == 0

# --- 1. bko catalogue entry ---
cur.execute(
    """UPDATE bko SET jurist_id=14, ref=?, title=?, bko_rev_no='93 bis', note=?
       WHERE id=244""",
    ('Lab. post.', 'posteriorum a Iavoleno epitomatorum', HONORE_NOTE),
)

# --- 2. work row ---
cur.execute(
    """UPDATE work SET jurist_id=14, title=?, ref=?
       WHERE id=50""",
    ('posteriorum a Iavoleno epitomatorum', 'posteriorum a Iavoleno epitomatorum'),
)

# --- 3. book rows (ref prefix + drop the now-redundant "Labeonis" suffix) ---
for bid, bno, _ in books:
    cur.execute("UPDATE book SET ref=? WHERE id=?", (f"Lab. {bno} post.", bid))

# --- 4. text rows citing this material ---
cur.execute("UPDATE text SET jurist_id=14 WHERE bko_id=244")
n_text = cur.rowcount

con.commit()

# --- verification ---
cur.execute("PRAGMA integrity_check")
assert cur.fetchone() == ("ok",)
cur.execute("PRAGMA foreign_key_check")
assert cur.fetchall() == []

cur.execute("SELECT jurist_id, ref, mass, bko_no, bko_rev_no, title, number_of_books FROM bko WHERE id=244")
print("bko.id=244 now:", cur.fetchone())
cur.execute("SELECT jurist_id, title, ref FROM work WHERE id=50")
print("work.id=50 now:", cur.fetchone())
cur.execute("SELECT id, book_no, ref FROM book WHERE work_id=50 ORDER BY book_no")
print("book rows now:")
for r in cur.fetchall():
    print(" ", r)
cur.execute("SELECT COUNT(*) FROM text WHERE bko_id=244 AND jurist_id=14")
print("text rows updated to jurist_id=14:", cur.fetchone()[0], "(rowcount reported:", n_text, ")")
cur.execute("SELECT COUNT(*) FROM text WHERE bko_id=244 AND jurist_id<>14")
print("text rows under bko 244 NOT jurist_id=14 (should be 0):", cur.fetchone()[0])

# Labeo now has two bko rows (268 edictal, 94/93bis sabinian); Iavolenus loses his only Sabinian row.
cur.execute("SELECT bko_no, bko_rev_no, mass FROM bko WHERE jurist_id=14 ORDER BY bko_no")
print("Labeo's bko rows now:", cur.fetchall())
cur.execute("SELECT bko_no, bko_rev_no, mass FROM bko WHERE jurist_id=11 ORDER BY bko_no")
print("Iavolenus's bko rows now:", cur.fetchall())

con.execute("VACUUM")
con.close()
print("OK")
