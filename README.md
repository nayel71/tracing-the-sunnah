# Tracing the Sunnah: build from the database

`salah_chronology.sqlite` is the only place content is edited. `index.html` is generated from it and should not be edited by hand.

```
salah_chronology.sqlite   edit content here
build.py                  reads the database, checks it, writes index.html
static/style.css          page styles (inlined into index.html at build time)
static/app.js             routing, search, evidence index, CSV export
index.html                generated output: one self-contained file
```

## Rebuilding

```
python3 build.py
```

Only the Python standard library is needed. The script stops without writing anything if the database has a broken reference, such as an evidence ID that doesn't exist or a topic with no area. It also warns about likely omissions, such as a chronology link that isn't placed on any topic page.

## What comes from where

| On the page | Table |
|---|---|
| Topic list, area, order | `topic_directory.area`; area order in `areas.sort_order`; topics are alphabetical within each area |
| Question under a topic title | `topic_pages.question` |
| Preliminary conclusion | `findings.status`, `findings.assessment` |
| Evidence cards on a topic | `findings.evidence_ids` plus every `evidence` row whose `topic` is that topic |
| Card details and chain notes | `evidence`, `chain_audit` |
| Hadith-critical judgments | `critical_judgments` |
| Chronology lists | derived from each record's `date_kind`, `ah_from`, `ah_to`, `layer` |
| Relationships on a topic page | `link_topics` (which links appear on which topic, in order) → `chronology_links` |
| "How to interpret the reports" | `topic_synthesis` (HTML fragments; `<b>` is allowed) |
| Early positions: comparison notes | `comparison_topics` → `school_comparisons` |
| Early positions: table rows | `topic_positions`; optional heading `topic_pages.positions_subheading` |
| Closing note under positions | standard wording, unless `topic_pages.positions_note` is set |
| Unresolved questions | `findings.research_gap` |
| Related studies | `topic_related` |
| Methods page | `methodology`, `regional_threads`, `school_comparisons`, `works` |

`topic_pages.includes_later_texts = 1` changes the headings to "early and later" for topics that cite post-formative jurists.

## Adding a topic

1. Add a row to `findings` (topic, status, assessment, evidence_ids, research_gap).
2. Add a row to `topic_directory` (topic, area) and to `topic_pages` (topic, question).
3. Add its `evidence` rows, with `topic` set to the new topic, and their `chain_audit` rows.
4. Optional: add `link_topics`, `comparison_topics`, `topic_positions`, `topic_synthesis` and `topic_related` rows.
5. Run `python3 build.py`.

The navigation, catalog tile, evidence count, pager, footer counts and search data all update automatically.
