// Small helpers shared by the pages: calling a service and showing messages.

// Calls a service and returns the JSON answer.
// If anything goes wrong, it throws an Error with a message we can show.

const STARTING_UP_MESSAGE =
  "The service is starting up after being idle. This can take up to a minute. " +
  "Please try again shortly.";

async function callService(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    // On Azure, a service that was idle has to start up first (cold start),
    // and during that time the browser often can't get any answer at all.
    throw new Error(STARTING_UP_MESSAGE);
  }

  if (response.status === 503) {
    // 503 = "Service Unavailable": starting up, or its database is waking up.
    throw new Error(STARTING_UP_MESSAGE);
  }

  let data = null;
  try {
    data = await response.json();
  } catch (error) {
    data = null; // the answer was not JSON
  }

  if (!response.ok) {
    // Our services always send {"error": "..."} when something is wrong.
    if (data !== null && data.error) {
      throw new Error(data.error);
    }
    throw new Error("Request failed with status " + response.status);
  }
  return data;
}

// Sends a JS object as JSON in a POST request.
function postJson(url, body) {
  return callService(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

// Shows a message above the form. isError = true shows it in red.
function showMessage(text, isError) {
  const box = document.getElementById("message");
  box.textContent = text;
  if (isError) {
    box.className = "message error";
  } else {
    box.className = "message success";
  }
}

// Adds one row to a table. textContent (not innerHTML) is used on purpose:
// if someone types <script> in a description, it is shown as text, not run.
function addRow(table, values) {
  const row = table.insertRow();
  for (const value of values) {
    const cell = row.insertCell();
    cell.textContent = value;
  }
  return row;
}

// 12.5 -> "€12.50", -5 -> "-€5.00"
function formatEuros(amount) {
  if (amount < 0) {
    return "-€" + (-amount).toFixed(2);
  }
  return "€" + amount.toFixed(2);
}