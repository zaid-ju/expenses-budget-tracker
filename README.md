# Personal Expense & Budget Tracker (Assignment 2)

Record expenses and set monthly budgets per category. In Assignment 1 this was one Flask app with one SQLite database. In Assignment 2 it is split into two services, each with its own SQL Server database, a static UI, and a CI/CD pipeline that deploys to Azure.

**Live:** https://zjumeanieu2024ui.z1.web.core.windows.net

The first request after a quiet period can take up to a minute (cold start: the container starts and the database resumes). The UI then shows "The service is starting up... Please try again shortly."

## Architecture

```
Browser ──> UI (static files: ui/)
   │
   ├──> expenses service ──> expenses database   (only expenses_user can open it)
   │          ▲
   │          │ GET /expenses/summary?month=YYYY-MM  (2 s timeout)
   │          │
   └──> budgets service ───> budgets database    (only budgets_user can open it)
```

| Part | Folder | What it does |
|---|---|---|
| expenses service | `services/expenses/` | Flask JSON API: `GET/POST /expenses`, `GET /expenses/summary`, `GET /health` |
| budgets service | `services/budgets/` | Flask JSON API: `GET/POST /budgets`, `GET /health`. Asks expenses for monthly totals; if expenses is down, budgets are still shown with spending marked unavailable |
| UI | `ui/` | Static HTML + JavaScript; calls both services from the browser |
| System description | `system.yaml`, `openapi/` | Machine-readable description of the services and their APIs |
| Decisions | `ADR.md` | ADRs 1–5 (Assignment 1) and 6–10 (Assignment 2) |

## Run locally

Needs Docker Desktop.

```powershell
docker compose up --build
```

Then open http://localhost:8080. Expenses runs on http://localhost:8001 and budgets on http://localhost:8002. SQL Server runs in a container; `db/init.sql` creates the two databases and one login per service, and each service runs its own migrations when it starts.

The passwords in `docker-compose.yaml` are local-only defaults, and can be overridden with the environment variables `SA_PASSWORD`, `EXPENSES_DB_PASSWORD` and `BUDGETS_DB_PASSWORD`.

To see the partial-failure behaviour: `docker compose stop expenses`, then reload the Budgets page.

## Run the tests

Each service has its own tests, which use a fake database, so no SQL Server is needed. Use Python 3.12 (the same as the Docker images).

```powershell
cd services/expenses
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest --cov=app --cov=db --cov=expenses --cov=migrate --cov-report=term-missing
.\.venv\Scripts\python.exe -m ruff check .
```

The same for `services/budgets`, with `--cov=app --cov=budgets --cov=db --cov=expenses_client --cov=migrate`.

## Migrations

Each service has numbered SQL files in `migrations/`. `migrate.py` runs before the web server starts, applies only the files not yet recorded in the `schema_migrations` table, and runs each file in a transaction (see ADR 7).

| Migration | Change |
|---|---|
| `001_init.sql` | Creates the service's table and the `health_probe` table |
| `002_amount_decimal.sql` | Changes `amount` from `FLOAT` to `DECIMAL(10, 2)`, on data already in the Azure databases |

## CI/CD

- `.github/workflows/ci.yaml` runs on every branch and pull request: ruff, pytest with a 70% coverage gate per service, and image builds.
- `.github/workflows/cd.yaml` runs on every push to `main`: it runs CI (which pushes both images to GHCR tagged with the commit SHA), signs in to Azure with OIDC, updates both Container Apps, writes `ui/config.js` with the services' addresses, uploads the UI, and waits for `/health` on both services.

Changes reach `main` only through pull requests.

## Azure

| Resource | Name | Region |
|---|---|---|
| Resource group | `rg-zjumean-ieu2024` | switzerlandnorth |
| Storage static website (UI) | `zjumeanieu2024ui` | switzerlandnorth |
| Container Apps environment | `zjumean-ieu2024-env` | switzerlandnorth |
| Container Apps | `zjumean-ieu2024-expenses`, `zjumean-ieu2024-budgets` | switzerlandnorth |
| SQL server | `zjumean-ieu2024-sql-austriaeast` | austriaeast |
| SQL databases (serverless) | `zjumean-ieu2024-expenses-db`, `zjumean-ieu2024-budgets-db` | austriaeast |
| Managed identity (pipeline) | `zjumean-ieu2024-github` | switzerlandnorth |

Two deviations from the deployment guide, both caused by my subscription's regions (details in ADR 8):

- Switzerland North and Italy North returned `RegionDoesNotAllowProvisioning` for SQL servers, so the SQL server is in Austria East, and its name ends in `-austriaeast`.
- The free database offer returned `ProvisioningDisabled` in Austria East and Denmark East, so the databases are serverless General Purpose (0.5–1 vCore, 2 GB) with a 60-minute auto-pause.

### Initial setup (run once, in Azure Cloud Shell, Bash)

These are the commands I ran. Passwords are not included: they were generated with `openssl rand -hex 12`, and the two database passwords are stored only as GitHub secrets.

```bash
# 1. Subscription and allowed regions
az account set --subscription "Azure for Students"
az policy assignment list --query "[].{name:displayName, regions:parameters.listOfAllowedLocations.value}" -o json

PREFIX=zjumean-ieu2024
RG=rg-$PREFIX
LOCATION=switzerlandnorth
SQL_LOCATION=austriaeast
SQL_SERVER=$PREFIX-sql-austriaeast
UI_STORAGE=zjumeanieu2024ui
ENV_NAME=$PREFIX-env
GH_REPO=zaid-ju/expenses-budget-tracker

# 2. Providers and resource group
for p in Microsoft.App Microsoft.OperationalInsights Microsoft.Sql Microsoft.Storage Microsoft.ManagedIdentity; do
  az provider register --namespace $p
done
az group create --name $RG --location $LOCATION

# 3. UI: storage static website
az storage account create --name $UI_STORAGE --resource-group $RG --location $LOCATION \
  --sku Standard_LRS --kind StorageV2
az storage blob service-properties update --account-name $UI_STORAGE \
  --static-website --index-document index.html
az storage account show --name $UI_STORAGE --resource-group $RG --query primaryEndpoints.web -o tsv

# 4. SQL server, firewall, two serverless databases
az sql server create --name $SQL_SERVER --resource-group $RG --location $SQL_LOCATION \
  --admin-user sqladmin --admin-password "<admin password>"
az sql server firewall-rule create --resource-group $RG --server $SQL_SERVER \
  --name AllowAzureServices --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0
for svc in expenses budgets; do
  az sql db create --resource-group $RG --server $SQL_SERVER --name $PREFIX-$svc-db \
    --edition GeneralPurpose --compute-model Serverless --family Gen5 \
    --capacity 1 --min-capacity 0.5 --backup-storage-redundancy Local \
    --auto-pause-delay 60 --max-size 2GB
done

# One contained user per database, which can only open its own database
# (sqlcmd from https://github.com/microsoft/go-sqlcmd, since Cloud Shell did not have it)
sqlcmd -S $SQL_SERVER.database.windows.net -d $PREFIX-expenses-db -U sqladmin -P "<admin password>" -Q "
CREATE USER expenses_user WITH PASSWORD = '<expenses password>';
ALTER ROLE db_ddladmin ADD MEMBER expenses_user;
ALTER ROLE db_datareader ADD MEMBER expenses_user;
ALTER ROLE db_datawriter ADD MEMBER expenses_user;"
# ...the same for budgets_user on $PREFIX-budgets-db

# 5. Container Apps environment and two apps (placeholder image, replaced by the first deploy)
az containerapp env create --name $ENV_NAME --resource-group $RG --location $LOCATION
az containerapp create --name $PREFIX-expenses --resource-group $RG --environment $ENV_NAME \
  --image mcr.microsoft.com/k8se/quickstart:latest \
  --ingress external --target-port 8000 --min-replicas 0 --max-replicas 1 --cpu 0.25 --memory 0.5Gi \
  --secrets "database-url=mssql://expenses_user:<expenses password>@$SQL_SERVER.database.windows.net:1433/$PREFIX-expenses-db" \
  --env-vars DATABASE_URL=secretref:database-url CORS_ORIGIN=https://zjumeanieu2024ui.z1.web.core.windows.net
az containerapp create --name $PREFIX-budgets --resource-group $RG --environment $ENV_NAME \
  --image mcr.microsoft.com/k8se/quickstart:latest \
  --ingress external --target-port 8000 --min-replicas 0 --max-replicas 1 --cpu 0.25 --memory 0.5Gi \
  --secrets "database-url=mssql://budgets_user:<budgets password>@$SQL_SERVER.database.windows.net:1433/$PREFIX-budgets-db" \
  --env-vars DATABASE_URL=secretref:database-url CORS_ORIGIN=https://zjumeanieu2024ui.z1.web.core.windows.net \
             EXPENSES_URL=https://zjumean-ieu2024-expenses.calmtree-641ad24d.switzerlandnorth.azurecontainerapps.io

# 6. The pipeline's identity: Contributor on the resource group only, trusted from main via OIDC
az identity create --name $PREFIX-github --resource-group $RG --location $LOCATION
PRINCIPAL_ID=$(az identity show --name $PREFIX-github --resource-group $RG --query principalId -o tsv)
RG_ID=$(az group show --name $RG --query id -o tsv)
az role assignment create --assignee-object-id $PRINCIPAL_ID --assignee-principal-type ServicePrincipal \
  --role Contributor --scope $RG_ID
# GitHub sent both forms of the subject, so both are registered
az identity federated-credential create --name github-main --identity-name $PREFIX-github --resource-group $RG \
  --issuer https://token.actions.githubusercontent.com --audiences api://AzureADTokenExchange \
  --subject "repo:${GH_REPO}:ref:refs/heads/main"
az identity federated-credential create --name github-main-ids --identity-name $PREFIX-github --resource-group $RG \
  --issuer https://token.actions.githubusercontent.com --audiences api://AzureADTokenExchange \
  --subject "repo:zaid-ju@327419886/expenses-budget-tracker@1404845385:ref:refs/heads/main"

# 9. Reader access for the professors
az role assignment create --assignee amartini@faculty.ie.edu --role Reader --scope $RG_ID
az role assignment create --assignee bserra@faculty.ie.edu --role Reader --scope $RG_ID
```

**7. GitHub settings** (repository → Settings → Secrets and variables → Actions):

- Secrets: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `EXPENSES_DB_PASSWORD`, `BUDGETS_DB_PASSWORD`
- Variables: `PREFIX=zjumean-ieu2024`, `RESOURCE_GROUP=rg-zjumean-ieu2024`, `UI_STORAGE=zjumeanieu2024ui`
- The two GHCR packages (`expenses`, `budgets`) are public, so Container Apps can pull them.

From then on, only the CD pipeline changes what runs on Azure.

## Logs

```bash
az containerapp logs show --name zjumean-ieu2024-expenses --resource-group rg-zjumean-ieu2024 --type console --tail 50
```

Every request is logged as one line: method, path, status and duration.

## AI usage

See `AI_USAGE.md`.