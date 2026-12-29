-- Each source owns its contributions. Removing it also removes its old counts.
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    sha256 TEXT NOT NULL,
    parser_version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS year_counts (
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    year TEXT NOT NULL,
    sentences INTEGER NOT NULL CHECK (sentences > 0),
    tokens INTEGER NOT NULL CHECK (tokens > 0),
    PRIMARY KEY (source_id, year)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS lemma_counts (
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    lemma TEXT NOT NULL,
    frequency INTEGER NOT NULL CHECK (frequency > 0),
    PRIMARY KEY (source_id, lemma)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS pair_counts (
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    year TEXT NOT NULL,
    relation TEXT NOT NULL,
    first_lemma TEXT NOT NULL,
    second_lemma TEXT NOT NULL,
    frequency INTEGER NOT NULL CHECK (frequency > 0),
    PRIMARY KEY (source_id, year, relation, first_lemma, second_lemma)
) WITHOUT ROWID;

CREATE VIEW IF NOT EXISTS lemma_totals AS
SELECT lemma, SUM(frequency) AS frequency
FROM lemma_counts
GROUP BY lemma;

CREATE VIEW IF NOT EXISTS pair_totals AS
SELECT relation, first_lemma, second_lemma, SUM(frequency) AS frequency
FROM pair_counts
GROUP BY relation, first_lemma, second_lemma;

-- Pool the denominators across source files before normalizing.
CREATE VIEW IF NOT EXISTS yearly_rates AS
WITH sizes AS (
    SELECT year, SUM(tokens) AS tokens
    FROM year_counts
    WHERE year <> 'unknown'
    GROUP BY year
), counts AS (
    SELECT year, relation, first_lemma, second_lemma, SUM(frequency) AS frequency
    FROM pair_counts
    WHERE year <> 'unknown'
    GROUP BY year, relation, first_lemma, second_lemma
)
SELECT c.*, s.tokens AS year_tokens,
       1000000.0 * c.frequency / s.tokens AS per_million
FROM counts AS c
JOIN sizes AS s ON s.year = c.year;
