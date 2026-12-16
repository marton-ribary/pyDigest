import sqlite3, shutil

SRC = "./digest.db"
BAK = "./digest_before_46bis_fix.db"
shutil.copyfile(SRC, BAK)  # keep a pre-fix copy for diffing/rollback

con = sqlite3.connect(SRC)
cur = con.cursor()

log = []

# ---------------------------------------------------------------------
# Correction to the bko_rev_no fix made in fix_minor_data_issues.py.
#
# That script resolved the bko.id=11 / bko.id=233 bko_rev_no=46 collision
# by setting bko.id=233 to 59 - on the (reasonable-looking, but wrong)
# theory that 59 was simply mis-typed as 46. In fact 59 is bko.id=233's
# own Krüger number (already correctly stored in bko_no, untouched by
# either fix) - not its Honoré number at all.
#
# The real answer, confirmed directly against Honoré's 2006 article: the
# entry for "Marcell. l. s. resp." (Marcellus 1 responsorum) is Honoré's
# "46 bis" - an intercalary number Honoré inserts between his own 46
# (Ulp. l. s. reg., bko.id=11) and 47, keeping both in group g ("regulae").
# The original pipeline's loader evidently truncated "46 bis" to "46" when
# populating bko_rev_no, which is what created the literal collision with
# bko.id=11 in the first place.
#
# "46 bis" isn't representable as a plain integer, so bko_rev_no's column
# type is widened from smallint to varchar(10) first (see the matching
# change in D_sql_create_tables.py). Nothing joins on bko_rev_no - it is
# purely descriptive (the real relational link is text.bko_id -> bko.id)
# - so widening it is safe. Every other row's existing integer value is
# preserved, just now stored as its text form (e.g. 46 -> "46").
# ---------------------------------------------------------------------
cur.execute("SELECT bko_rev_no FROM bko WHERE id=233")
before = cur.fetchone()[0]

cur.execute("PRAGMA foreign_keys=OFF")
cur.execute("""
CREATE TABLE bko_new (
            id smallint primary key,
            jurist_id tinyint,
            ref varchar(64),
            mass char(1),
            bko_no smallint,
            bko_rev_no varchar(10),
            group_type varchar(10),
            group_no tinyint,
            group_name varchar(64),
            title varchar(64),
            number_of_books tinyint,
            note text,
            foreign key (jurist_id) references jurist (id)
            )
""")
cur.execute("""
    INSERT INTO bko_new (id, jurist_id, ref, mass, bko_no, bko_rev_no, group_type,
                          group_no, group_name, title, number_of_books, note)
    SELECT id, jurist_id, ref, mass, bko_no,
           CASE WHEN id = 233 THEN '46 bis' ELSE CAST(bko_rev_no AS TEXT) END,
           group_type, group_no, group_name, title, number_of_books, note
    FROM bko
""")
cur.execute("DROP TABLE bko")
cur.execute("ALTER TABLE bko_new RENAME TO bko")
log.append(f"bko.id=233: bko_rev_no corrected {before!r} -> '46 bis' "
            f"(column widened smallint -> varchar(10); bko_no=59, Krüger's own number, "
            f"left untouched)")

con.commit()
con.execute("VACUUM")

# ---------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------
cur.execute("PRAGMA integrity_check")
assert cur.fetchone()[0] == "ok"
cur.execute("PRAGMA foreign_key_check")
assert cur.fetchall() == []
cur.execute("SELECT COUNT(*) FROM bko")
assert cur.fetchone()[0] == 293
cur.execute("SELECT bko_rev_no, COUNT(*) FROM bko WHERE bko_rev_no IS NOT NULL "
            "GROUP BY bko_rev_no HAVING COUNT(*) > 1")
assert cur.fetchall() == [], "unexpected duplicate bko_rev_no remains"
log.append("Verified: 293 bko rows, integrity/FK checks clean, no duplicate bko_rev_no remains.")

con.close()

print("\n".join(log))
