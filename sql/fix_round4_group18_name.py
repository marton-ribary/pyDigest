"""
Round 4 fix (B.6, "Group 18 / ad Sabinum" item): correct bko.group_name for
group_type='a', group_no=18.

The partner's audit flagged this as a review item, not a proposed fix: the
group_name on file ("ad Sabinum") was "at least internally consistent but
unverified against Honore's article." Checked directly against Honore's
2006 appendix (already parsed in this round, for B.3/B.5): group_no=18
(group_type 'a' = Honore's authorship-based groups) corresponds to his
roman-numeral group (xviii):

    (xviii) Tryphoninus group. A.
    219. Tryphoninus 21 disputationum lib. 1-12
    220. Paulus 3 manualium
    221. Tryphoninus 21 disputationum lib. 13-21
    222. Paulus 3 decretorum

-- matching the four bko rows on file exactly (bko_no 219/220/221/222,
same jurists, same book counts). Honore's own name for this group is
"Tryphoninus group," not "ad Sabinum." "ad Sabinum" is in fact the correct
name of a different group entirely -- Honore's "(i) ad Sabinum group. S."
(group_type='s', group_no=1: Ulpianus/Pomponius/Paulus's commentaries ad
Sabinum) -- which the db already stores correctly and separately. Group
18's name appears to have been overwritten with group 1's name at some
point in the pipeline.

Fix: bko.group_name 'ad Sabinum' -> 'Tryphoninus group' for the 4 rows
with group_type='a', group_no=18 (bko.id 288, 109, 289, 110). group_type
and group_no are untouched -- only the name was wrong.
"""
import sqlite3, shutil

SRC = "./digest.db"
BAK = "./digest_before_round4_group18_name.db"
shutil.copyfile(SRC, BAK)

con = sqlite3.connect(SRC)
con.execute("PRAGMA foreign_keys = OFF")
cur = con.cursor()

AFFECTED_IDS = (288, 109, 289, 110)

# --- sanity checks ---
cur.execute(
    "SELECT id, group_type, group_no, group_name FROM bko WHERE group_type='a' AND group_no=18 ORDER BY id"
)
rows = cur.fetchall()
assert {r[0] for r in rows} == set(AFFECTED_IDS), rows
assert all(r[3] == 'ad Sabinum' for r in rows), rows
cur.execute("SELECT COUNT(*) FROM bko WHERE group_type='s' AND group_no=1 AND group_name='ad Sabinum'")
assert cur.fetchone()[0] == 3, "the genuine ad Sabinum group (s/1) should be untouched, 3 rows"

# --- fix ---
cur.execute(
    "UPDATE bko SET group_name='Tryphoninus group' WHERE group_type='a' AND group_no=18"
)
assert cur.rowcount == 4

con.commit()

# --- verification ---
cur.execute("PRAGMA integrity_check")
assert cur.fetchone() == ("ok",)

cur.execute(
    "SELECT id, jurist_id, bko_no, group_type, group_no, group_name FROM bko WHERE group_type='a' AND group_no=18 ORDER BY bko_no"
)
for r in cur.fetchall():
    print(r)
cur.execute("SELECT id, group_type, group_no, group_name FROM bko WHERE group_type='s' AND group_no=1")
print("genuine ad Sabinum group (unchanged):")
for r in cur.fetchall():
    print(" ", r)

con.execute("VACUUM")
con.close()
print("OK")
