-- Source snapshots and observations are immutable. Repeated content can be
-- linked to multiple snapshots without losing the source or the row order.
CREATE TABLE snapshot (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL CHECK(length(trim(name)) > 0),
  kind TEXT NOT NULL CHECK(kind IN ('file','online','demo')),
  fingerprint TEXT NOT NULL UNIQUE,
  created TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now'))
);

CREATE TABLE provider (
  snapshot_id INTEGER NOT NULL REFERENCES snapshot(id),
  name TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN ('ok','empty','failed','partial')),
  row_count INTEGER NOT NULL CHECK(row_count >= 0),
  note TEXT NOT NULL DEFAULT '',
  PRIMARY KEY(snapshot_id,name)
) WITHOUT ROWID;

CREATE TABLE publication (
  id INTEGER PRIMARY KEY,
  digest TEXT NOT NULL UNIQUE,
  title TEXT NOT NULL,
  doi TEXT,
  year INTEGER CHECK (year BETWEEN 1000 AND 9999),
  venue TEXT NOT NULL,
  fields TEXT NOT NULL
);
-- Two providers can disagree about the same DOI. Never overwrite evidence.
CREATE INDEX by_doi ON publication(doi) WHERE doi IS NOT NULL;
CREATE INDEX by_year ON publication(year DESC, id);

CREATE TABLE author (
  id INTEGER PRIMARY KEY,
  display_name TEXT NOT NULL UNIQUE
);
CREATE TABLE authorship (
  paper_id INTEGER NOT NULL REFERENCES publication(id),
  ordinal INTEGER NOT NULL CHECK (ordinal >= 0),
  author_id INTEGER NOT NULL REFERENCES author(id),
  PRIMARY KEY(paper_id,ordinal)
) WITHOUT ROWID;
CREATE INDEX by_author ON authorship(author_id,paper_id);

CREATE TABLE observation (
  snapshot_id INTEGER NOT NULL,
  source TEXT NOT NULL,
  ordinal INTEGER NOT NULL,
  paper_id INTEGER NOT NULL REFERENCES publication(id),
  PRIMARY KEY(snapshot_id,source,ordinal),
  FOREIGN KEY(snapshot_id,source) REFERENCES provider(snapshot_id,name)
) WITHOUT ROWID;
CREATE INDEX by_paper ON observation(paper_id,snapshot_id);

CREATE VIRTUAL TABLE search USING fts5(title, authors, doi, tokenize='unicode61 remove_diacritics 2');

CREATE TABLE comparison (
  id INTEGER PRIMARY KEY,
  local_id INTEGER NOT NULL REFERENCES snapshot(id),
  remote_id INTEGER NOT NULL REFERENCES snapshot(id),
  author TEXT NOT NULL DEFAULT '',
  year TEXT NOT NULL DEFAULT '',
  created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CHECK(local_id <> remote_id)
);
CREATE TABLE finding (
  id INTEGER PRIMARY KEY,
  comparison_id INTEGER NOT NULL REFERENCES comparison(id),
  local_paper INTEGER REFERENCES publication(id),
  remote_paper INTEGER REFERENCES publication(id),
  status TEXT NOT NULL CHECK(status IN ('local','remote','matched','review')),
  reason TEXT NOT NULL,
  score REAL CHECK(score BETWEEN 0 AND 100),
  CHECK (local_paper IS NOT NULL OR remote_paper IS NOT NULL),
  UNIQUE(comparison_id,local_paper),
  UNIQUE(comparison_id,remote_paper)
);
CREATE INDEX finding_queue ON finding(comparison_id,status);
CREATE TABLE decision (
  id INTEGER PRIMARY KEY,
  finding_id INTEGER NOT NULL REFERENCES finding(id),
  verdict TEXT NOT NULL CHECK(verdict IN ('same','different','open')),
  created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX decision_latest ON decision(finding_id,id DESC);
CREATE VIEW review_queue AS
SELECT f.*, d.verdict, CASE d.verdict WHEN 'same' THEN 'matched'
       WHEN 'different' THEN 'different' ELSE f.status END AS outcome
  FROM finding f
  LEFT JOIN decision d ON d.id=(
    SELECT id FROM decision WHERE finding_id=f.id ORDER BY id DESC LIMIT 1
  );
