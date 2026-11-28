-- 001: the budgets table, moved from the Assignment 1 SQLite database.
-- Same changes as in the expenses service: INTEGER PRIMARY KEY AUTOINCREMENT
-- -> INT IDENTITY, TEXT -> NVARCHAR, REAL -> FLOAT.
-- The month stays text ("2026-10"), as in Assignment 1.

CREATE TABLE budgets (
    id INT IDENTITY(1, 1) PRIMARY KEY,
    category NVARCHAR(50) NOT NULL,
    amount FLOAT NOT NULL,
    month CHAR(7) NOT NULL,
    -- Same rule as Assignment 1: one budget per category per month.
    CONSTRAINT uq_budgets_category_month UNIQUE (category, month)
);

-- Used only by GET /health: it inserts a row here and undoes it,
-- to check the service can write to its database.
CREATE TABLE health_probe (
    id INT IDENTITY(1, 1) PRIMARY KEY,
    checked_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME()
);