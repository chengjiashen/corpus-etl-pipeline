-- Which pairs are most frequent each year? Keep ties and exclude undated data.
WITH ranked AS (
    SELECT year, relation, first_lemma, second_lemma, frequency, year_tokens,
           per_million,
           DENSE_RANK() OVER (PARTITION BY year ORDER BY frequency DESC) AS position
    FROM yearly_rates
)
SELECT year, relation, first_lemma, second_lemma, frequency,
       year_tokens, ROUND(per_million, 2) AS per_million
FROM ranked
WHERE position = 1
ORDER BY year, relation, first_lemma, second_lemma;
