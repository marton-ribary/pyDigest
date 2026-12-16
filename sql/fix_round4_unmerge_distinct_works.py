import sqlite3, shutil

SRC = "./digest.db"
BAK = "./digest_before_round4_unmerge.db"
shutil.copyfile(SRC, BAK)  # keep a pre-fix copy for diffing/rollback

con = sqlite3.connect(SRC)
con.execute("PRAGMA foreign_keys = OFF")  # we insert+repoint in a controlled order instead
cur = con.cursor()

log = []

# ---------------------------------------------------------------------
# Partial reversal of the `work_merges` step in fix_minor_data_issues.py
# (round 2).
#
# That step treated 7 same-jurist/same-ref `work` pairs as accidental
# duplicate rows and merged each minority id into the majority id. Two
# independent external sources - Lenel's Palingenesia Iuris Civilis
# (1889) and Honore's reconstruction of the Bluhme-Krueger Ordo (2006,
# unchanged in the 2008 revision) - confirm that 6 of those 7 pairs are
# in fact two genuinely distinct works by the same jurist that merely
# share an identical title: a multi-book treatise and a separately
# transmitted "liber singularis" (single-book) edition of the same
# title. Honore lists each as its own numbered Bluhme-Krueger entry with
# its own book count (e.g. BK 29 "Papininus 2 de adulteriis" and BK 30
# "Papinianus 1 de adulteriis" - no book-range suffix tying them to one
# larger work, unlike e.g. BK 98 "Gaius 30 ad edictum provinciale lib.
# 1-8, 19", where "30" repeats across several BK entries whose titles
# carry lib.-ranges that tile one single 30-book work).
#
# The database's own `book` table already carries the matching signal,
# untouched by round 2: in every one of these 6 pairs, the minority
# work's one book is book_no=0 with a ref already marked "l. s."
# (liber singularis) - e.g. book.id=192 "Gai. l. s. reg." - exactly the
# convention the database already uses elsewhere for standalone
# single-book works (see e.g. book.id=337 "Iul. ad Urs. Ferocem.",
# book.id=423 "Marcell. l. s. resp."). Round 2 treated that book_no=0
# row as if it were just another installment of the majority work's
# numbered sequence, which it is not.
#
# The 7th pair, Gaius `ad edictum provinciale` (work.id 17/19), is
# different in kind: Honore's entries for it repeat the same total book
# count (30) and carry lib.-ranges that tile one continuous work with no
# gap and no book_no=0/"l. s." marker on either side (book.id=104, the
# sole book under work.id=17, is plain book_no=1, not 0). That pair
# really is one work accidentally split across two rows and is NOT
# reversed here; the round 2 merge for it stands.
# ---------------------------------------------------------------------

# Each tuple: (restored work id, jurist_id, title, ref, book_no=0 book id
# to move back, work id it currently sits under).
unmerges = [
    (109, 23, 'de adulteriis', 'de adulteriis', 614, 106),  # Papinianus
    (145, 25, 'de adulteriis', 'de adulteriis', 860, 123),  # Paulus
    (179, 25, 'regularum',     'regularum',     894, 184),  # Paulus
    (194, 26, 'enchiridii',    'enchiridii',   1011, 191),  # Pomponius
    (236, 34, 'regularum',     'regularum',    1341, 238),  # Ulpianus
    ( 42,  9, 'regularum',     'regularum',     192,  43),  # Gaius
]

for restored_id, jurist_id, title, ref, book_id, current_work_id in unmerges:
    # Sanity check: the book we're about to move really is the book_no=0
    # ("liber singularis") row, and it really is currently filed under
    # the majority work id.
    cur.execute("SELECT work_id, book_no, ref FROM book WHERE id=?", (book_id,))
    wid, book_no, book_ref = cur.fetchone()
    assert wid == current_work_id and book_no == 0, (
        f"book.id={book_id} is not where expected "
        f"(work_id={wid}, book_no={book_no}) - aborting"
    )
    # work.id should currently be free (deleted by round 2).
    cur.execute("SELECT COUNT(*) FROM work WHERE id=?", (restored_id,))
    assert cur.fetchone()[0] == 0, f"work.id={restored_id} unexpectedly already exists"

    cur.execute(
        "INSERT INTO work(id, jurist_id, title, ref) VALUES (?,?,?,?)",
        (restored_id, jurist_id, title, ref)
    )
    cur.execute("UPDATE book SET work_id=? WHERE id=?", (restored_id, book_id))
    log.append(
        f"work: restored id={restored_id} ({ref!r}, liber singularis) - "
        f"book.id={book_id} ({book_ref!r}) repointed back from work.id={current_work_id}"
    )

con.commit()
con.execute("VACUUM")

# ---------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------
cur.execute("PRAGMA integrity_check")
assert cur.fetchone()[0] == "ok"
cur.execute("PRAGMA foreign_key_check")
assert cur.fetchall() == []

for restored_id, jurist_id, title, ref, book_id, former_majority_id in unmerges:
    cur.execute("SELECT COUNT(*) FROM book WHERE work_id=?", (restored_id,))
    assert cur.fetchone()[0] == 1
    cur.execute("SELECT COUNT(*) FROM book WHERE work_id=?", (former_majority_id,))
    remaining = cur.fetchone()[0]
    assert remaining >= 1, f"work.id={former_majority_id} unexpectedly left with no books"

# The one pair we deliberately leave merged.
cur.execute("SELECT COUNT(*) FROM work WHERE id=17")
assert cur.fetchone()[0] == 0, "work.id=17 (Gaius ad edictum provinciale) should stay merged"

log.append("Verified: 6 work rows restored (109,145,179,194,236,42), each with exactly "
           "1 book; their former majority ids retain their remaining books; "
           "integrity/FK checks clean; Gaius 17/19 (ad edictum provinciale) left merged.")

con.close()

print("\n".join(log))
