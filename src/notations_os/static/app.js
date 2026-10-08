"use strict";
const token = document.querySelector('meta[name="csrf"]').content;
const message = document.getElementById("message");
let paused = false;
let busy = false;
const labels = {backtest: "Backtest", propose: "Paper proposal", gate: "Paper eligibility check", analyze: "Engineering analysis", capabilities: "Capabilities", market_data: "Market snapshot"};
async function api(path, value) {
  const options = value === undefined ? {} : {method: "POST", headers: {"Content-Type": "application/json", "X-Notations-CSRF": token}, body: JSON.stringify(value)};
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request unavailable");
  return data;
}
function controls() {
  document.querySelectorAll("[data-work]").forEach(button => {button.disabled = paused || busy;});
}
function node(tag, text, cls) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (cls) element.className = cls;
  return element;
}
async function refresh() {
  const state = await api("/api/overview");
  paused = state.paused;
  document.getElementById("activity").textContent = paused ? "New work paused" : "Ready for research";
  document.getElementById("pause").textContent = paused ? "Resume new work" : "Pause new work";
  for (const name of ["nfp", "ncp"]) {
    const peer = state.systems.find(item => item.id === name);
    document.getElementById(name + "-status").textContent = peer ? (peer.connected ? "Connected peer" : "Disconnected") : "Not bound";
  }
  const list = document.getElementById("runs");
  list.replaceChildren();
  if (!state.runs.length) list.append(node("p", "Your research record will appear here.", "empty"));
  for (const run of state.runs) {
    const row = node("article", undefined, "run");
    const head = node("div", undefined, "run-head");
    head.append(node("span", run.system.toUpperCase(), "tag"), node("strong", labels[run.operation] || run.operation), node("span", run.state.replaceAll("_", " "), "state"));
    row.append(head, node("p", run.note), node("code", "Request " + run.request_id));
    const value = run.result;
    if (value && value.final_equity) row.append(node("p", "Final simulated equity: " + value.final_equity + " quote units · Synthetic research"));
    if (value && value.status) row.append(node("p", "Domain status: " + value.status.replaceAll("_", " ")));
    if (value && value.proposal_id && run.operation === "propose") {
      const check = node("button", "Recheck paper eligibility", "text-button");
      check.dataset.work = "";
      check.addEventListener("click", () => execute("nfp", "gate", {proposal_id: value.proposal_id}));
      row.append(check);
    }
    const details = node("details");
    details.append(node("summary", "View retained evidence"), node("pre", JSON.stringify(run, null, 2)));
    row.append(details);
    list.append(row);
  }
  controls();
}
async function execute(system, operation, args) {
  if (busy) return;
  busy = true;
  controls();
  // Retain the visible identity even when the browser loses the response.
  const request_id = crypto.randomUUID();
  message.textContent = "Working… Request " + request_id;
  try {
    const run = await api("/api/run", {system, operation, arguments: args, request_id});
    message.textContent = labels[operation] + ": " + run.state.replaceAll("_", " ") + ".";
    await refresh();
  } catch (error) {
    message.textContent = error.message + " Request " + request_id + ". Refresh history before starting another run.";
  } finally { busy = false; controls(); }
}
document.getElementById("backtest-form").addEventListener("submit", event => {event.preventDefault(); execute("nfp", "backtest", {dataset: "market", lookback: Number(document.getElementById("lookback").value)});});
document.getElementById("proposal-form").addEventListener("submit", event => {event.preventDefault(); execute("nfp", "propose", {dataset: "market", quantity: document.getElementById("quantity").value});});
document.getElementById("market").addEventListener("click", () => execute("nfp", "market_data", {dataset: "market"}));
document.getElementById("nfp-capabilities").addEventListener("click", () => execute("nfp", "capabilities", {}));
document.getElementById("ncp-capabilities").addEventListener("click", () => execute("ncp", "capabilities", {}));
document.getElementById("analyze").addEventListener("click", () => execute("ncp", "analyze", {source: "source", graph: "baseline"}));
document.getElementById("pause").addEventListener("click", async () => {
  try { await api("/api/pause", {paused: !paused}); await refresh(); message.textContent = paused ? "New work paused. Existing records remain available." : "New work resumed."; }
  catch (error) {message.textContent = error.message;}
});
document.getElementById("refresh").addEventListener("click", () => refresh().catch(error => {message.textContent = error.message;}));
refresh().then(() => {message.textContent = paused ? "New work paused. Existing records remain available." : "Ready. Both demo systems use synthetic data.";}).catch(error => {message.textContent = error.message;});
