(() => {
  "use strict";
  // Fictional catalogue fixtures only. No legal text, official status, or government source is represented.
  const records = [
    {title:"Illustrative Federal Act — Sample Record A",citation:"Demo citation · FC-0001",jurisdiction:"Federal",type:"Act",year:"2024",status:"As enacted",language:"English"},
    {title:"Illustrative Federal Rules — Sample Record B",citation:"Demo citation · FR-0002",jurisdiction:"Federal",type:"Rules",year:"2023",status:"Consolidated",language:"English / Urdu"},
    {title:"Illustrative Punjab Ordinance — Sample Record C",citation:"Demo citation · PB-0003",jurisdiction:"Punjab",type:"Ordinance",year:"2022",status:"Prospective",language:"Urdu"},
    {title:"Illustrative Sindh Regulations — Sample Record D",citation:"Demo citation · SD-0004",jurisdiction:"Sindh",type:"Regulations",year:"2021",status:"Repealed",language:"English"},
    {title:"Illustrative Khyber Pakhtunkhwa Act — Sample Record E",citation:"Demo citation · KP-0005",jurisdiction:"Khyber Pakhtunkhwa",type:"Act",year:"2020",status:"As enacted",language:"English"},
    {title:"Illustrative Balochistan Rules — Sample Record F",citation:"Demo citation · BL-0006",jurisdiction:"Balochistan",type:"Rules",year:"2019",status:"Consolidated",language:"Urdu / English"}
  ];
  const $ = (id) => document.getElementById(id);
  const controls = ["query", "jurisdiction", "instrument", "year", "status"];
  const results = $("results");
  const count = $("result-count");
  const empty = $("empty-state");

  function render() {
    const q = $("query").value.trim().toLocaleLowerCase();
    const jurisdiction = $("jurisdiction").value;
    const instrument = $("instrument").value;
    const year = $("year").value.trim();
    const status = $("status").value;
    const found = records.filter((r) => {
      const haystack = [r.title, r.citation, r.jurisdiction, r.type, r.year, r.status, r.language].join(" ").toLocaleLowerCase();
      return (!q || haystack.includes(q)) &&
        (!jurisdiction || r.jurisdiction === jurisdiction) &&
        (!instrument || r.type === instrument) &&
        (!year || r.year === year) &&
        (!status || r.status === status);
    });
    results.replaceChildren();
    for (const r of found) {
      const article = document.createElement("article");
      article.className = "law-card";
      const details = document.createElement("div");
      const title = document.createElement("h3");
      title.textContent = r.title;
      const citation = document.createElement("p");
      citation.className = "citation";
      citation.textContent = r.citation;
      const meta = document.createElement("div");
      meta.className = "meta";
      for (const value of [r.jurisdiction, r.type, r.year, r.status, r.language, "DEMO DATA"]) {
        const tag = document.createElement("span");
        tag.className = "tag";
        tag.textContent = value;
        meta.append(tag);
      }
      details.append(title, citation, meta);
      const link = document.createElement("span");
      link.className = "record-link";
      link.textContent = "Preview unavailable";
      article.append(details, link);
      results.append(article);
    }
    count.textContent = `Showing ${found.length} of ${records.length} demonstration records`;
    empty.hidden = found.length !== 0;
  }

  $("search-form").addEventListener("submit", (event) => { event.preventDefault(); render(); });
  for (const id of controls.slice(1)) $(id).addEventListener("input", render);
  $("clear-filters").addEventListener("click", () => {
    for (const id of controls) $(id).value = "";
    render();
  });
  $("language-toggle").addEventListener("click", (event) => {
    const pressed = event.currentTarget.getAttribute("aria-pressed") === "true";
    event.currentTarget.setAttribute("aria-pressed", String(!pressed));
    event.currentTarget.textContent = pressed ? "اردو" : "English";
    // Language switch is a visual affordance only until reviewed translations exist.
    event.currentTarget.title = "Language selection is not connected in this prototype";
  });
  render();
})();
