# data/

Optional supplementary data files for the domain evaluation pipeline.
None of these files are required — the scorer has built-in fallbacks.

## finnish_words.txt

One Finnish word per line (lowercase, no `.fi` suffix).
Used by `src/eval/feature_extract.py` to classify domains as `fi_word` pattern class,
which scores higher than generic domains of the same length.

Sources:
- Finnish language wordlists (public domain, e.g. kotus-sanalista)
- Manually curated high-value words

Format:
```
koira
talo
auto
kiinteisto
...
```

## cpc_data.csv

Optional CPC (cost-per-click) data for Finnish keywords.
Used to boost `score_cpc` for domains associated with high-value commercial keywords.

Format (CSV, no header required if using default column names):
```
keyword,cpc_eur
kiinteisto,4.20
auto,2.80
koira,0.50
...
```

If this file is absent, `score_cpc` defaults to 0 for all domains.

## drops/

Your dropcatch provider or ingest script writes the `.fi` drop list here as a plain text file (one SLD per line):
```
drops/YYYY-MM-DD.txt
```

Configure `DROPLIST_FILE` in `.env` to point to the latest file, or configure
`DROPLIST_URL` to fetch from a URL.
