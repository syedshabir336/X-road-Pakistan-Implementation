"use strict";
const records = [
  {ref:"IPD-DEMO-2026-0014",category:"General complaint",received:"2026-12-18",priority:"Normal",status:"Awaiting triage",area:"Demo sector",description:"Fictional sample describing a non-urgent public-service concern.",owner:"Unassigned"},
  {ref:"IPD-DEMO-2026-0015",category:"Lost property",received:"2026-12-19",priority:"Low",status:"Under review",area:"Demo public location",description:"Fictional sample for testing the review workflow.",owner:"Demo intake unit"},
  {ref:"IPD-DEMO-2026-0016",category:"Police conduct",received:"2026-12-20",priority:"High",status:"Assigned",area:"Demo sector",description:"Fictional sample requiring supervisor review.",owner:"Demo supervisor"}
];
const $ = (id) => document.getElementById(id);
let selected = null;
function showTab(name) {
  document.querySelectorAll(".tab").forEach((node) => node.classList.add("hidden"));
  $("tab-" + name).classList.remove("hidden");
  document.querySelectorAll("[data-tab]").forEach((node) => node.classList.toggle("active", node.dataset.tab === name));
}
function statusClass(status) {
  return status === "Awaiting triage" ? "pending" : status === "Under review" ? "review" : "";
}
function renderRows() {
  $("queueRows").innerHTML = records.map((r, i) => "<tr><td><strong>" + r.ref + "</strong></td><td>" + r.category + "</td><td>" + r.received + "</td><td>" + r.priority + "</td><td><span class='tag " + statusClass(r.status) + "'>" + r.status + "</span></td><td><button class='btn secondary' data-open='" + i + "'>View</button></td></tr>").join("");
  $("recent").innerHTML = records.slice(0, 3).map((r) => "<div style='padding:12px 0;border-top:1px solid #edf1f3'><strong>" + r.ref + "</strong><div class='muted small'>" + r.category + " · " + r.status + "</div></div>").join("");
  document.querySelectorAll("[data-open]").forEach((node) => node.addEventListener("click", () => openRecord(Number(node.dataset.open))));
}
function openRecord(index) {
  selected = records[index];
  $("caseDetail").classList.remove("hidden");
  $("caseTitle").textContent = selected.category;
  $("caseRef").textContent = selected.ref;
  $("caseStatus").textContent = selected.status;
  $("caseStatus").className = "tag " + statusClass(selected.status);
  $("caseFields").innerHTML = [["Received", selected.received], ["Priority", selected.priority], ["General area", selected.area], ["Assigned unit", selected.owner], ["Description", selected.description]].map(([k,v]) => "<div class='tile'><div class='label'>" + k + "</div><div class='value'>" + v + "</div></div>").join("");
  $("caseMessage").textContent = "Prototype-only state. No action has been sent to a server or recorded in an official system.";
}
function updateStatus(status, owner) {
  if (!selected) return;
  selected.status = status;
  if (owner) selected.owner = owner;
  renderRows();
  openRecord(records.indexOf(selected));
  $("caseMessage").textContent = "Demo state changed to '" + status + "'. This is not a real assignment, investigation action or case update.";
}
document.querySelectorAll("[data-tab]").forEach((node) => node.addEventListener("click", () => showTab(node.dataset.tab)));
document.querySelectorAll("[data-go]").forEach((node) => node.addEventListener("click", () => showTab(node.dataset.go)));
$("assignBtn").addEventListener("click", () => updateStatus("Assigned", "Demo intake unit"));
$("reviewBtn").addEventListener("click", () => updateStatus("Under review"));
$("closeBtn").addEventListener("click", () => updateStatus("Closed — demo"));
renderRows();