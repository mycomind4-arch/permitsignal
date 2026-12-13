# Humboldt Accela human-review sample

The connector has passed a bounded live integration test. Before relying on its opportunity classifications, review a small set of actual public records.

## Generate the sample

In GitHub, open **Actions → Humboldt Accela Human Review Sample → Run workflow** on branch `main`.

The manual-only workflow searches the prior seven days in the Humboldt County Building and Planning/Administrative Permits modules, then uploads a JSON artifact containing at most 25 records. The artifact expires after seven days. It does not write to the production database.

The local equivalent is:

```bash
python scripts/build_accela_review_sample.py --days 7 --limit 25
```

## Data minimization

The sample excludes applicant/owner fields, parcel numbers, full addresses, and free-text project titles/descriptions because titles can contain individual names. It includes structured record type/status, trade matches, public record reference, and evidence URL so each classification can be checked against its source.

## Review checklist

For each sampled record, assess:

1. Is this a genuine development, construction, permit, or planning opportunity?
2. Does the public source title/description accurately support the record classification?
3. Is the Building vs Planning module classification correct?
4. Are the suggested trades supported by the text, or are they false positives?
5. Is the source status represented faithfully?
6. Is the evidence URL usable and tied to the correct record?

Record false positives and missed trade matches. Do not treat a successful parse as proof of commercial relevance. If the sample shows weak trade matches, refine the keyword/trade rules before adding more sources or automation.
