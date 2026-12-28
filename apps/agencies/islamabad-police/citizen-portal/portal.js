"use strict";
const $ = (id) => document.getElementById(id);
function showTab(name) {
  document.querySelectorAll(".tab").forEach((node) => node.classList.add("hidden"));
  const panel = $("tab-" + name);
  if (panel) panel.classList.remove("hidden");
  document.querySelectorAll("[data-tab]").forEach((node) => node.classList.toggle("active", node.dataset.tab === name));
}
document.querySelectorAll("[data-tab]").forEach((node) => node.addEventListener("click", () => showTab(node.dataset.tab)));
document.querySelectorAll("[data-go]").forEach((node) => node.addEventListener("click", () => showTab(node.dataset.go)));
$("complaintForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const category = $("category").value;
  if (!category || !$("description").value.trim()) return;
  $("submissionResult").classList.remove("hidden");
  $("submissionResult").textContent = "Prototype preview only. Your sample " + category.toLowerCase() + " has not been submitted or saved. No reference number has been issued. A production version will issue a server-generated reference only after successful backend persistence.";
});
$("trackButton").addEventListener("click", () => {
  const ref = $("reference").value.trim();
  const result = $("trackingResult");
  result.classList.remove("hidden");
  if (ref !== "IPD-DEMO-2026-0014") {
    result.textContent = "No live lookup is available. The only reference shown by this prototype is IPD-DEMO-2026-0014.";
    return;
  }
  result.innerHTML = "<strong>Sample record — not a real complaint</strong><div class='timeline'><div class='step'><strong>Submitted</strong><br><span class='muted small'>Synthetic example</span></div><div class='step'><strong>Under initial review</strong><br><span class='muted small'>Synthetic example</span></div><div class='step'><strong>Awaiting assignment</strong><br><span class='muted small'>Synthetic example</span></div></div>";
});