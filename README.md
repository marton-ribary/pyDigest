# pyDigest - Roman Law in machine-readable format

> **This is a corrected copy of the original [GitLab repository](https://gitlab.surrey.ac.uk/mr0048/pydigest).**
> A data-integrity audit found that `text.bko_id` was joined to the wrong `bko` row
> for 91.3% of the *Digest*'s 21,055 text units, plus a handful of smaller issues
> (a misfiled book, some duplicate `work`/`book` rows, one Honoré reference number
> that needed Honoré's intercalary "46 bis" notation rather than a plain integer,
> and 185 literal `"nan"` strings left by a pandas export bug). A further round
> cross-checked the database against Lenel and Honoré directly, correcting several
> work/jurist mis-attributions, recovering a handful of passages missing from the
> `text` table entirely, and fixing a mislabelled BKO group.
> All of it is fixed in `sql/digest.db` here. The root cause and every fix are
> documented in full, with before/after verification numbers, in
> [`CORRECTIONS.md`](/CORRECTIONS.md). A small number of files present in the
> original repository (compiler/editor artifacts, and the large intermediate
> `dump/` CSV snapshots from the data pipeline) were intentionally left out of this
> copy - see the end of `CORRECTIONS.md` for exactly what and why.

The _Digest_ is the definitive Roman law compendium compiled under emperor Justinian I (533 CE). The project applies computational methods to the _Digest_ text to get deep insights about Roman law which would supplement and guide close reading research.

The research is carried out at the University of Surrey School of Law as part of an Early Career Research Fellowship funded by The Leverhulme Trust (ECF-2019-418). The project's current public [GitLab repository](https://gitlab.eps.surrey.ac.uk/mr0048/pydigest) includes scripts and files accompanied by detailed documentation.

<img src="/images/Leverhulme_Trust_RGB_blue.png"  height="120"> <img src="/images/Surrey_SoL_logo.jpg"  height="160"> <img src="/images/gitlab-logo-gray-rgb.png"  height="120">

## Project components

[0. "pyDigest" - General functions](/pyDigest_documentation.md)

[1. "Ddf" - Core _Digest_ dataframes](/Ddf_documentation.md)

[2. "NLP" - Natural Language Processing](/NLP_documentation.md)

[3. "SQL" - Relational database](/SQL_documentation.md)

[4. "Stats" - Statistical analysis and data visualisation](/Stats_documentation.md)