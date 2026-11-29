# Architecture Decision Records

## ADR 1 - Use Flask as the Backend Framework

**Status:** Accepted

**Context:**  
The application needs a Python web framework to handle browser requests, application routes, form submissions, and HTML responses. The application is intentionally small and monolithic.

**Decision:**  
I chose Flask as the backend framework.

**Alternatives considered:**  
Django was considered, but it provides many built-in features that are not required for this application.

**Consequences:**  
Flask keeps the application simple and requires only a small amount of setup. It also allows the application routes and backend logic to remain easy to understand. However, features that larger frameworks provide automatically would need to be added manually if the application grows.

## ADR 2 - Separate Expense and Budget Domains

**Status:** Accepted

**Context:**  
The application needs at least two distinct backend feature domains with their own responsibilities and data. The domains should also be separated enough that they could potentially become separate services in the future.

**Decision:**  
I separated the application into an Expense domain and a Budget domain. Expense-related functions are kept in `expenses.py`, while budget-related functions are kept in `budgets.py`.

**Alternatives considered:**  
I considered placing all of the application logic directly inside `app.py`, but this would mix routing, expense logic, and budget logic in one file.

**Consequences:**  
Each domain has a clearer responsibility and can be tested separately. The Flask routes connect the domains to the user interface. The Budget functionality still uses expense data to calculate spending, so the two domains are related, but their main responsibilities remain separate.

## ADR 3 - Use Two SQLite Tables for Expenses and Budgets

**Status:** Accepted

**Context:**  
Both application domains need persistent data. Expenses need to store individual transactions, while budgets need to store spending limits for a category and month.

**Decision:**  
I chose SQLite with two tables: `expenses` and `budgets`. The `expenses` table stores an id, description, amount, category, and date. The `budgets` table stores an id, category, amount, and month. A unique constraint on category and month prevents multiple budgets for the same category in the same month.

**Alternatives considered:**  
I considered storing expenses and budgets together, but they represent different types of data and have different responsibilities. I also considered using a larger database system, but SQLite is sufficient for a small single-user application and meets the assignment requirements.

**Consequences:**  
The two domains have separate tables while sharing one SQLite database. Budget spending can be calculated by matching the budget category and month with expense categories and dates. The remaining budget is calculated when needed instead of being stored, which prevents it from becoming outdated when new expenses are added.

## ADR 4 - Use Pytest for Automated Testing

**Status:** Accepted

**Context:**  
The application needs automated unit tests for the core business logic of both the Expense and Budget domains. Test coverage also needs to be measured.

**Decision:**  
I chose pytest for automated testing and pytest-cov for measuring code coverage. Tests are separated into `test_expenses.py` and `test_budgets.py`. Database tests use a temporary data directory so that test data does not affect the application's real SQLite database.

**Alternatives considered:**  
Python's built-in unittest framework was considered, but pytest provides simpler test syntax and useful features such as `pytest.raises`, `tmp_path`, and `monkeypatch`.

**Consequences:**  
The Expense and Budget domains can be tested independently and automatically. Temporary databases make the tests repeatable without modifying real application data. The additional testing dependencies must be included in `requirements.txt`.

## ADR 5 - Do Not Implement User Authentication

**Status:** Accepted

**Context:**  
The application is designed as a simple personal expense and budget tracker. User accounts and authentication would require additional routes, database tables, password handling, and security logic that are not necessary for demonstrating the two main application domains.

**Decision:**  
I decided not to implement user registration, login, or authentication in this version of the application.

**Alternatives considered:**  
I considered adding a user account system so that expenses and budgets could belong to different users.

**Consequences:**  
The application remains smaller and easier to understand, test, and deploy. However, it currently assumes a single user and would need authentication and user-specific data if it were expanded into a multi-user application.


## ADR 6 - Split the Application into an Expenses Service and a Budgets Service

**Status:** Accepted (replaces the single-app design of ADR 2 and the shared database of ADR 3)

**Date:** 2026-11-28

**Context:**  
Assignment 2 requires two services, each with its own container and its own database, that communicate over HTTP. In Assignment 1 the Expense and Budget domains were already separate files (ADR 2), but they shared one SQLite database, and `get_amount_spent()` in `budgets.py` read the `expenses` table directly with SQL. After the split, budgets can no longer read that table.

**Decision:**  
I split the application along the same seam as ADR 2. The expenses service owns the `expenses` table and the budgets service owns the `budgets` table, each in its own SQL Server database with its own login, so neither service can read the other's data. To show how much was spent, the budgets service calls `GET /expenses/summary?month=YYYY-MM` on the expenses service. It makes one call per month, not one per budget, and waits at most 2 seconds. If expenses is down or too slow, budgets still returns the budgets with spending marked as unavailable, and the UI shows a warning instead of an error.

**Alternatives considered:**  
I considered letting budgets read the expenses database directly, but then the two services would be tied together through the database and could not change their tables independently. I also considered calling expenses once for every budget, but that would make the budgets page slower with every budget added. A third option was copying expense totals into the budgets database, but that adds duplicated data that can go out of date.

**Consequences:**  
Each service can be built, tested and deployed on its own, and a failure in expenses does not take down budgets. The cost is that a database query became an HTTP call, which is slower and can fail, so budgets needs a timeout and a fallback. Some code is duplicated on purpose (`db.py`, `migrate.py`, the input checks) so that the services do not depend on shared code. Budgets and expenses are still linked only by the category text, as in Assignment 1, so there is no foreign key between them.

## ADR 7 - Versioned SQL Migrations That Run When Each Service Starts

**Status:** Accepted

**Date:** 2026-11-29

**Context:**  
In Assignment 1, `init_db()` created the tables with `CREATE TABLE IF NOT EXISTS`. That cannot change a table that already has data in it. Assignment 2 needs versioned migrations, including one that changes a table that already holds rows, and each service must manage its own database.

**Decision:**  
Each service has a `migrations/` folder with numbered `.sql` files (`001_init.sql`, `002_amount_decimal.sql`). `migrate.py` runs before the web server starts (it is in the Dockerfile's `CMD`). It records every file it has applied in a `schema_migrations` table, runs only the files that are not recorded yet, in name order, and runs each file and its record in one transaction, so a failed migration is rolled back and not marked as done. Migration 002 changes `amount` from `FLOAT` to `DECIMAL(10, 2)` in both services, on data that already exists on Azure.

**Alternatives considered:**  
I considered a migration library such as Alembic, but it adds a dependency and concepts I did not need for two small tables. I also considered running migrations by hand from my laptop, but then the deployed code and the database could get out of step.

**Consequences:**  
Every start of a container brings its database up to date automatically, both in docker compose and on Azure, and running it twice is safe. Migrations only go forward: undoing one needs a new migration. Because migrations run at start-up, a slow or paused database delays the start, which is why `migrate.py` connects with up to 8 retries.

## ADR 8 - Azure Container Apps and Serverless Azure SQL, Scaling to Zero

**Status:** Accepted

**Date:** 2026-11-29

**Context:**  
The system must run on my Azure for Students subscription and cost almost nothing when nobody uses it. My subscription only allows five regions (italynorth, denmarkeast, austriaeast, spaincentral, switzerlandnorth).

**Decision:**  
Each service runs as a Container App with 0 to 1 replicas, so no container runs while the app is idle. The UI is a Storage static website. Each service has its own serverless Azure SQL database on one SQL server, with its own contained user that can only open its own database. The Container Apps and the storage account are in Switzerland North. Switzerland North and Italy North did not accept new SQL servers ("RegionDoesNotAllowProvisioning"), so the SQL server is in Austria East. The free database offer returned "ProvisioningDisabled" in Austria East and Denmark East, so the databases are serverless General Purpose (0.5 to 1 vCore, 2 GB) with a 60-minute auto-pause, the shortest delay that was accepted.

**Alternatives considered:**  
I considered App Service, but it does not scale to zero on the cheap plans. I considered keeping a container always running to avoid cold starts, but that uses credit all day for a student project.

**Consequences:**  
An idle system costs almost nothing, but the first request after a quiet period is slow: the container has to start and the database may have to resume, which takes up to about a minute. During that time Azure can answer 503. The services connect with retries and backoff, the CD health check waits up to 5 minutes, and the UI shows "The service is starting up... Please try again shortly." instead of an error. Without the free offer, the databases use a small amount of credit while they are awake.

## ADR 9 - CI/CD with GitHub Actions, GHCR Images and OIDC Sign-in to Azure

**Status:** Accepted

**Date:** 2026-11-29

**Context:**  
Every change should be checked automatically, and only the pipeline should change what runs on Azure. The tests must not need a real SQL Server, and coverage must be at least 70% per service.

**Decision:**  
`ci.yaml` runs on every branch and pull request: ruff, pytest with a 70% coverage gate for each service, and Docker image builds. The tests use a fake database connection (`fakes.py`) and fake HTTP responses, so they run in seconds without SQL Server or network. On `main`, `cd.yaml` runs the same CI, pushes the images to GHCR tagged with the commit SHA, signs in to Azure as a managed identity using OIDC, points both Container Apps at the new images, writes `ui/config.js`, uploads the UI and waits for `/health` on both services.

**Alternatives considered:**  
I considered storing an Azure password or key as a GitHub secret, but IE accounts cannot create service principals, and OIDC means no long-lived credential exists. I considered tagging images `latest`, but a SHA tag shows exactly which commit is running, which `/health` also reports.

**Consequences:**  
A broken test or lint error stops a merge before it reaches Azure. The fake database cannot catch SQL Server-specific problems, so those are only found with docker compose or on Azure. The first deploy failed on two setup problems, both fixed: the federated credential needed the numeric form of the repository name, and the database password stored as a GitHub secret did not match the database user's password, so the services could not log in until both were reset to the same value.

## ADR 10 - Deliberately Not Built: Caching or Messaging Between Budgets and Expenses

**Status:** Accepted

**Date:** 2026-11-29

**Context:**  
The budgets page depends on totals from the expenses service. Larger systems often protect a call like this with a cache, a message queue or a circuit breaker.

**Decision:**  
I kept one synchronous HTTP call per month with a 2-second timeout, and a fallback that still shows the budgets when expenses is unavailable. I deliberately did not build a cache, a message queue or a copy of the totals in the budgets database.

**Alternatives considered:**  
A cache of the last known totals would show slightly old numbers instead of "unavailable". A message queue where expenses publishes every new expense would let budgets keep its own totals. Both would add infrastructure and data that can go out of date.

**Consequences:**  
The design is simple to explain and test, and the numbers shown are never stale. The cost is that spending is unavailable whenever expenses is down or cold-starting, and each budgets page load makes one HTTP call per month shown. If the app had many users or many months of budgets, a cache would be the first thing to add.