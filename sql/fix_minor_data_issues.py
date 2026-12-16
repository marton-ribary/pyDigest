import sqlite3, shutil

SRC = "./digest.db"
BAK = "./digest_before_minor_fixes.db"
shutil.copyfile(SRC, BAK)  # keep a pre-fix copy for diffing/rollback

con = sqlite3.connect(SRC)
con.execute("PRAGMA foreign_keys = OFF")  # we delete+repoint in a controlled order instead
cur = con.cursor()

log = []

# ---------------------------------------------------------------------
# 1. The mis-filed book: text id 812 (book 101 "Furius 1 ad ed.") was
#    stamped jurist_id=12/bko_id=174 (Iulianus / "Iul. ex Minic."),
#    disagreeing with its two sibling text units (1372, 2309 - same
#    book, same header) which correctly say jurist_id=8/bko_id=292
#    (Furius Anthianus / "Furius ad ed."), matching the book's own ref.
# ---------------------------------------------------------------------
cur.execute("UPDATE text SET jurist_id=8, bko_id=292 WHERE id=812")
log.append(f"text.id=812: corrected jurist_id 12->8, bko_id 174->292 ({cur.rowcount} row)")

# book 101 itself belongs to a Furius Anthianus work that doesn't exist
# yet in `work` (it was never its own Work_id upstream); create it, then
# repoint book 101 to it. bko.id=292 is Furius Anthianus's only entry
# (ref='Furius ad ed.', title='ad edictum', number_of_books=1).
cur.execute("SELECT MAX(id) FROM work")
new_work_id = cur.fetchone()[0] + 1
cur.execute(
    "INSERT INTO work(id, jurist_id, title, ref) VALUES (?,?,?,?)",
    (new_work_id, 8, 'ad edictum', 'ad edictum lib. 1')
)
log.append(f"work: inserted new row id={new_work_id} for Furius Anthianus 'ad edictum' "
           f"(no such work existed before - book 101 had been filed under a wrong, "
           f"unrelated work; ref/title constructed by analogy with similar single-book "
           f"works such as work.id=47 'ad Plautium lib. 1')")

cur.execute("UPDATE book SET work_id=? WHERE id=101", (new_work_id,))
log.append(f"book.id=101: work_id 16 -> {new_work_id}")

# work 16 ("ex Minicio"/Iulianus) now has zero books - it only ever
# existed to hold the misfiled book 101. Safe to delete.
cur.execute("SELECT COUNT(*) FROM book WHERE work_id=16")
assert cur.fetchone()[0] == 0, "work 16 still has books - aborting"
cur.execute("DELETE FROM work WHERE id=16")
log.append("work.id=16: deleted (orphaned phantom entry, 0 books left after the move above)")

# ---------------------------------------------------------------------
# 2. Genuine duplicate `work` rows (same jurist_id+ref+title, just split
#    across two ids). Merge the minority id into the majority id (by
#    book count), repointing book.work_id, then delete the minority row.
#    (The pairs that only share ref='nan' - Marcellus 70/71, Marcianus
#    81/83, Paulus 181/182/187 - are NOT duplicates: their titles differ,
#    they just both have a missing ref. Left untouched; see nan cleanup.)
# ---------------------------------------------------------------------
work_merges = [
    (17, 19),   # Gaius, ad edictum provinciale lib. 1-8, 19
    (42, 43),   # Gaius, regularum
    (109, 106), # Papinianus, de adulteriis  (109 has fewer books)
    (145, 123), # Paulus, de adulteriis
    (179, 184), # Paulus, regularum
    (194, 191), # Pomponius, enchiridii
    (236, 238), # Ulpianus, regularum
]
for minority, majority in work_merges:
    cur.execute("SELECT ref, title FROM work WHERE id=?", (minority,))
    ref, title = cur.fetchone()
    cur.execute("UPDATE book SET work_id=? WHERE work_id=?", (majority, minority))
    moved = cur.rowcount
    cur.execute("DELETE FROM work WHERE id=?", (minority,))
    log.append(f"work: merged id={minority} into id={majority} ({ref!r}) - {moved} book(s) repointed")

# ---------------------------------------------------------------------
# 3. Genuine duplicate `book` rows (same work_id+book_no, ref differs
#    only by stray punctuation/whitespace, or by an inconsistent jurist
#    abbreviation in one case - Iavolenus's epitome of Labeo is cited as
#    both "Iav." and "Lab." in the source text, confirmed by every text
#    unit under both ids already correctly carrying jurist_id=Iavolenus).
#    Merge minority (fewer texts) into majority (more texts).
# ---------------------------------------------------------------------
book_merges = [
    (20, 19),    # Callistratus, 'Call. 0 x.' / 'Call. 0. x.'
    (198, 197),  # Hermogenianus, extra period
    (729, 740),  # Paulus epit. Alfeni, double space
    (635, 636),  # Paulus imp. sent., abbreviation variant
    (1360, 1362),# Venuleius, double space
    (344, 235),  # Iavolenus ex post. Labeonis, 'Lab.' vs 'Iav.' header variant
]
for minority, majority in book_merges:
    cur.execute("SELECT ref FROM book WHERE id=?", (minority,))
    ref = cur.fetchone()[0]
    cur.execute("UPDATE text SET book_id=? WHERE book_id=?", (majority, minority))
    moved = cur.rowcount
    cur.execute("DELETE FROM book WHERE id=?", (minority,))
    log.append(f"book: merged id={minority} ({ref!r}) into id={majority} - {moved} text(s) repointed")

# ---------------------------------------------------------------------
# 4. Duplicate bko_rev_no (46, shared by bko.id 11 and 233). Every
#    neighbouring bko_no in Honore's sequence (57,58,60,61) has
#    bko_rev_no == bko_no; only bko.id=233 (bko_no=59) breaks that
#    pattern, and 59 is the one number missing from the bko_rev_no
#    sequence overall (1-275) - strong evidence bko_rev_no=46 is a
#    transcription slip for 59, not a real duplicate.
# ---------------------------------------------------------------------
cur.execute("SELECT bko_no, bko_rev_no FROM bko WHERE id=233")
before = cur.fetchone()
cur.execute("UPDATE bko SET bko_rev_no=59 WHERE id=233")
log.append(f"bko.id=233: bko_rev_no corrected {before[1]} -> 59 (matches its own bko_no=59, "
            f"fills the one gap in the 1-275 sequence, matches the bko_no==bko_rev_no pattern "
            f"of its immediate neighbours)")

# ---------------------------------------------------------------------
# 5. Literal string "nan" -> proper NULL, wherever a pandas export left
#    it behind (work.title/ref, bko.mass/group_type/group_name/title).
# ---------------------------------------------------------------------
nan_cols = [("work","title"), ("work","ref"), ("bko","mass"),
            ("bko","group_type"), ("bko","group_name"), ("bko","title")]
total_nan = 0
for table, col in nan_cols:
    cur.execute(f"UPDATE {table} SET {col} = NULL WHERE {col} = 'nan'")
    total_nan += cur.rowcount
    if cur.rowcount:
        log.append(f"{table}.{col}: {cur.rowcount} literal 'nan' cells -> NULL")
log.append(f"TOTAL nan cells cleaned: {total_nan}")

con.commit()
con.execute("VACUUM")
con.close()

print("\n".join(log))
