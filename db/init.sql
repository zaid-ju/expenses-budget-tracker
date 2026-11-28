-- Runs once when docker compose starts (the db-init container).
-- Creates one database and one login per service, so each service can only
-- open its own database: expenses_user can't read budgets, and the other way round.
-- The tables themselves are created later by each service's migrations.
-- $(EXPENSES_PASSWORD) and $(BUDGETS_PASSWORD) are filled in by sqlcmd -v.

IF DB_ID('expenses') IS NULL CREATE DATABASE expenses;
GO
IF DB_ID('budgets') IS NULL CREATE DATABASE budgets;
GO

IF SUSER_ID('expenses_user') IS NULL
    CREATE LOGIN expenses_user WITH PASSWORD = '$(EXPENSES_PASSWORD)';
GO
USE expenses;
IF USER_ID('expenses_user') IS NULL
    CREATE USER expenses_user FOR LOGIN expenses_user;
ALTER ROLE db_owner ADD MEMBER expenses_user;
GO

USE master;
IF SUSER_ID('budgets_user') IS NULL
    CREATE LOGIN budgets_user WITH PASSWORD = '$(BUDGETS_PASSWORD)';
GO
USE budgets;
IF USER_ID('budgets_user') IS NULL
    CREATE USER budgets_user FOR LOGIN budgets_user;
ALTER ROLE db_owner ADD MEMBER budgets_user;
GO
PRINT 'Databases and logins are ready';