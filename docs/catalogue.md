# Catalogue design

[SQL schema](../pub_analyzer/schema.sql) · [Python transactions](../pub_analyzer/catalogue.py) · [Integration tests](../tests/test_catalogue.py)

The catalogue uses a full-field digest, including the citation key, to identify records. Two providers may use the same DOI with different titles, and both records persist.

Exact repeated metadata reuses a record, while each observation retains its provider and ordinal. Title matches are never automatic. Author names serve as labels and do not establish identity.

```mermaid
erDiagram
    snapshot ||--|{ provider : records
    provider ||--o{ observation : supplies
    publication ||--o{ observation : appears_in
    publication ||--o{ authorship : credits
    author ||--o{ authorship : contributes
    snapshot ||--o{ comparison : local
    snapshot ||--o{ comparison : reference
    comparison ||--o{ finding : produces
    publication |o--o{ finding : local_paper
    publication |o--o{ finding : remote_paper
    finding ||--o{ decision : receives
```

## Database structure

- `snapshot` holds `id`, `name`, `kind`, `fingerprint`, and `created`.
- `provider` holds `snapshot_id`, `name`, `status`, `row_count`, and `note`.
- `publication` holds `id`, `digest`, `title`, `doi`, `year`, `venue`, and parsed field JSON in `fields`.
- `author` holds `id` and `display_name`. `authorship` holds `paper_id`, `ordinal`, and `author_id`.
- `observation` holds `snapshot_id`, `source`, `ordinal`, and `paper_id`.
- `search` is an FTS5 table for title, authors, and DOI. Its rowid equals `publication.id`. FTS5 uses `unicode61` with diacritic removal and combines up to 12 bound prefix terms with `AND`.
- `comparison` holds `id`, `local_id`, `remote_id`, `author`, `year`, and `created`. `finding` holds `id`, `comparison_id`, `local_paper`, `remote_paper`, `status`, `reason`, and `score`. Each paper is unique per side within a comparison.
- `decision` holds `id`, `finding_id`, `verdict`, and `created`. The `review_queue` view projects the latest verdict per finding through an indexed subquery.

The application uses a database application ID to reject foreign databases and sets user_version to 1. Schema creation and subsequent writes run in transactions. The database is designed for local, single-user use.

Inspect definitions with `PRAGMA table_info` and `sqlite_schema`. Prefix a query with `EXPLAIN QUERY PLAN` to inspect its plan.

## Contributor ranking per collection

```sql
SELECT s.id, s.name, a.id, a.display_name,
       COUNT(DISTINCT o.paper_id) AS works
FROM snapshot AS s
JOIN observation AS o ON o.snapshot_id = s.id
JOIN authorship AS au ON au.paper_id = o.paper_id
JOIN author AS a ON a.id = au.author_id
GROUP BY s.id, s.name, a.id, a.display_name
ORDER BY s.name, works DESC, a.display_name;
```

## Findings by comparison and status

```sql
SELECT comparison_id, outcome, COUNT(*) AS findings
FROM review_queue
GROUP BY comparison_id, outcome
ORDER BY comparison_id, outcome;
```
