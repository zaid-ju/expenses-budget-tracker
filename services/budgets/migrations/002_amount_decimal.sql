-- 002: store budget amounts as exact money values instead of FLOAT.
-- FLOAT is approximate (0.1 + 0.2 = 0.30000000000000004); DECIMAL(10, 2) keeps
-- exactly 2 decimals, which is what the API already allows. Existing rows are
-- converted in place, so no data is lost.

ALTER TABLE budgets ALTER COLUMN amount DECIMAL(10, 2) NOT NULL;