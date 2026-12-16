"""
Round 4 fix: normalise u/v spelling in the three B.2 insertions (D.36.1.45,
.84, .85, text.id 21055-21057) to match this database's own convention.

Confirmed again while working on B.6 (D.23.2.57a): the rescript text
already stored in text.id=7122 uses v-consonant spelling (Divus, Movemur,
avunculi, avia, vestrorum) even though Mommsen's own page prints it with
classical "u" (Diuus, Mouemur, auunculi, auia, uestrorum) -- i.e. this
corpus is v-normalised throughout, not a literal transcription of
Mommsen's typesetting. The three D.36.1 rows inserted for B.2 were typed
with Mommsen's literal "u" spelling; on Marton's instruction they are now
normalised to match the rest of the corpus. The leading/trailing "..."
already agreed for those rows is untouched -- this is spelling only.
"""
import sqlite3, shutil

SRC = "./digest.db"
BAK = "./digest_before_round4_normalize_uv_b2.db"
shutil.copyfile(SRC, BAK)

con = sqlite3.connect(SRC)
con.execute("PRAGMA foreign_keys = OFF")
cur = con.cursor()

changes = {
    21055: (
        '\u2026 Qui rogatus est restituere quod ex bonis alicuius ad eum peruenit, '
        'ea restituit quae ex hereditate habet, non quae habet ex persona sua \u2026',
        '\u2026 Qui rogatus est restituere quod ex bonis alicuius ad eum pervenit, '
        'ea restituit quae ex hereditate habet, non quae habet ex persona sua \u2026',
    ),
    21056: (
        '\u2026 Si quis eum, quem debere sibi dicit eo negante, heredem scripserit '
        'eumque rogauerit, ut hereditatem restituat alii, uideamus de iure debiti \u2026',
        '\u2026 Si quis eum, quem debere sibi dicit eo negante, heredem scripserit '
        'eumque rogaverit, ut hereditatem restituat alii, videamus de iure debiti \u2026',
    ),
    21057: (
        '\u2026 Si filio familias hereditas restituta sit, uideamus, quatenus actiones '
        'hereditariae post emancipationem ei et in eum dentur',
        '\u2026 Si filio familias hereditas restituta sit, videamus, quatenus actiones '
        'hereditariae post emancipationem ei et in eum dentur',
    ),
}

for tid, (old, new) in changes.items():
    cur.execute("SELECT text FROM text WHERE id=?", (tid,))
    assert cur.fetchone()[0] == old, f"text.id={tid} did not match expected pre-image"
    cur.execute("UPDATE text SET text=? WHERE id=?", (new, tid))

con.commit()

cur.execute("PRAGMA integrity_check")
assert cur.fetchone() == ("ok",)

for tid in changes:
    cur.execute("SELECT text FROM text WHERE id=?", (tid,))
    print(tid, cur.fetchone()[0])

con.execute("VACUUM")
con.close()
print("OK")
