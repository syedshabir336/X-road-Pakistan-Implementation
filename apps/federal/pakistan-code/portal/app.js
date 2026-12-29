(() => {
  "use strict";
  // Synthetic examples remain explicitly fictional; the PPC record links to the official source.
  const records = [
    {title:"Pakistan Penal Code (PPC), 1860",citation:"Act No. XLV of 1860 · Promulgated 6 October 1860",jurisdiction:"Federal",type:"Act",year:"1860",status:"Under Review",language:"English",authority:"Ministry of Law and Justice",sourceUrl:"https://pakistancode.gov.pk/pdffiles/administratord5622ea3f15bfa00b17d2cf7770a8434.pdf",sourceLabel:"Official Pakistan Code PDF",notice:"The Ministry's catalogue marks this instrument Under Review. This record is source-linked metadata, not a verified consolidation."},
    {title:"Illustrative Federal Act — Sample Record A",citation:"Demo citation · FC-0001",jurisdiction:"Federal",type:"Act",year:"2024",status:"As enacted",language:"English",demo:true},
    {title:"Illustrative Federal Rules — Sample Record B",citation:"Demo citation · FR-0002",jurisdiction:"Federal",type:"Rules",year:"2023",status:"Consolidated",language:"English / Urdu",demo:true},
    {title:"Illustrative Punjab Ordinance — Sample Record C",citation:"Demo citation · PB-0003",jurisdiction:"Punjab",type:"Ordinance",year:"2022",status:"Prospective",language:"Urdu",demo:true},
    {title:"Illustrative Sindh Regulations — Sample Record D",citation:"Demo citation · SD-0004",jurisdiction:"Sindh",type:"Regulations",year:"2021",status:"Repealed",language:"English",demo:true},
    {title:"Illustrative Khyber Pakhtunkhwa Act — Sample Record E",citation:"Demo citation · KP-0005",jurisdiction:"Khyber Pakhtunkhwa",type:"Act",year:"2020",status:"As enacted",language:"English",demo:true},
    {title:"Illustrative Balochistan Rules — Sample Record F",citation:"Demo citation · BL-0006",jurisdiction:"Balochistan",type:"Rules",year:"2019",status:"Consolidated",language:"Urdu / English",demo:true}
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
      const haystack = [r.title, r.citation, r.jurisdiction, r.type, r.year, r.status, r.language, r.authority || ""].join(" ").toLocaleLowerCase();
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
      for (const value of [r.jurisdiction, r.type, r.year, r.status, r.language, ...(r.demo ? ["DEMO DATA"] : ["OFFICIAL SOURCE LINK"])]) {
        const tag = document.createElement("span");
        tag.className = "tag";
        tag.textContent = value;
        meta.append(tag);
      }
      details.append(title, citation, meta);
      if (r.notice) {
        const note = document.createElement("p");
        note.className = "citation";
        note.textContent = r.notice;
        details.append(note);
      }
      if (r.sourceUrl) {
        const link = document.createElement("a");
        link.className = "record-link";
        link.href = r.sourceUrl;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "Open official source PDF";
        article.append(details, link);
      } else {
        const unavailable = document.createElement("span");
        unavailable.className = "record-link";
        unavailable.textContent = "Preview unavailable";
        article.append(details, unavailable);
      }
      results.append(article);
    }
    count.textContent = `Showing ${found.length} of ${records.length} catalogue records`;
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
    event.currentTarget.title = "Language selection is not connected in this prototype";
  });
  render();
})();
