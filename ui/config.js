// Where the two services are.
// These addresses are for running everything on your laptop with docker compose.
// On Azure, the deploy pipeline replaces this file with the Azure addresses,
// so the pages themselves never change.
window.APP_CONFIG = {
  expensesUrl: "http://localhost:8001",
  budgetsUrl: "http://localhost:8002",
};