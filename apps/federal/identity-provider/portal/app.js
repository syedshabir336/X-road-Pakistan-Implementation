(() => {
  const $ = (selector, root=document) => root.querySelector(selector);
  const $$ = (selector, root=document) => [...root.querySelectorAll(selector)];
  const state = { mode:null, citizenToken:null, staffKey:null, profile:null, section:"overview", treeDepth:3 };
  const content = $("#content");
  const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
  const date = value => value ? new Date(value).toLocaleString() : "—";
  const chip = status => `<span class="chip ${escapeHtml(String(status||"").toLowerCase())}">${escapeHtml(status||"UNKNOWN")}</span>`;
  const toast = (message, error=false) => { const el=$("#toast");el.textContent=message;el.className="toast show"+(error?" error":"");setTimeout(()=>el.classList.remove("show"),3500); };
  async function api(path, options={}, mode=state.mode) {
    const headers={"Content-Type":"application/json",...(options.headers||{})};
    const token=mode==="staff"?state.staffKey:state.citizenToken;
    if(token) headers.Authorization="Bearer "+token;
    const response=await fetch(path,{...options,headers});
    const body=await response.json().catch(()=>({}));
    if(!response.ok) throw new Error(body.detail||body.message||`Request failed (${response.status})`);
    return body;
  }
  function showApp(mode) {
    state.mode=mode;$("#auth-view").classList.add("hidden");$("#app-view").classList.remove("hidden");$("#logout").classList.remove("hidden");
    $("#citizen-nav").classList.toggle("hidden",mode!=="citizen");$("#staff-nav").classList.toggle("hidden",mode!=="staff");
    $("#workspace-label").textContent=mode==="citizen"?"CITIZEN WORKSPACE":"CENTRE SUPERVISOR WORKSPACE";
    $("#workspace-title").textContent=mode==="citizen"?"Your services":"Review workspace";
    $("#workspace-subtitle").textContent=mode==="citizen"?state.profile?.full_name+" · "+state.profile?.citizen_id:"Review consented synthetic relationship requests within your centre scope.";
    state.section=mode==="citizen"?"overview":"queue";setActiveNav();loadSection();
  }
  function setActiveNav(){ $$(".nav-tab").forEach(b=>b.classList.toggle("active",b.dataset.section===state.section)); }
  async function loadSection(){
    setActiveNav();content.innerHTML='<div class="loading">Loading…</div>';
    try{
      if(state.mode==="citizen") {
        if(state.section==="overview") await overview();
        if(state.section==="family") await family();
        if(state.section==="family-tree") await familyTree();
        if(state.section==="requests") await requests();
        if(state.section==="inbox") await inbox();
      } else if(state.section==="queue") await staffQueue();
      else if(state.section==="service-queue") await staffServiceQueue();
      else if(state.section==="correction-queue") await staffCorrectionQueue();
      else if(state.section==="family-history") await staffFamilyHistory();
    }catch(e){content.innerHTML=`<div class="empty">${escapeHtml(e.message)}</div>`;if(/session|authentication|expired/i.test(e.message)) logout(false);}
  }
  async function overview(){
    const [profile,reqs,rels,notices]=await Promise.all([
      api("/api/v1/citizens/me"),api("/api/v1/citizens/me/family-relationship-requests"),api("/api/v1/citizens/me/family-relationships"),api("/api/v1/citizens/me/notifications")
    ]);
    state.profile=profile;$("#workspace-subtitle").textContent=profile.full_name+" · "+profile.citizen_id;
    $("#unread-count").textContent=notices.filter(n=>!n.read_at).length||"";
    content.innerHTML=`<div class="grid">
      <div class="stat"><small>Family relationship requests</small><strong>${reqs.length}</strong></div>
      <div class="stat"><small>Approved family links</small><strong>${rels.length}</strong></div>
      <div class="stat"><small>Unread notifications</small><strong>${notices.filter(n=>!n.read_at).length}</strong></div>
    </div><div class="section-head"><div><h2>Citizen profile</h2><p>Read-only synthetic profile summary.</p></div></div>
    <div class="card"><div class="card-top"><div><h3>${escapeHtml(profile.full_name)}</h3><div class="meta">${escapeHtml(profile.citizen_id)} · ${escapeHtml(profile.identity_status)} · ${escapeHtml(profile.data_classification)}</div></div>${chip("ACTIVE")}</div>
    <div class="meta">District: ${escapeHtml(profile.district)}, ${escapeHtml(profile.province)}<br>Tehsil: ${escapeHtml(profile.tehsil)}<br>Family reference: ${escapeHtml(profile.family_id)}</div></div>
    <div class="section-head"><div><h2>Recent activity</h2><p>Latest relationship requests involving your account.</p></div><button class="button button-secondary" data-go="family">Manage family links</button></div>
    ${reqs.slice(0,3).map(requestCard).join("")||'<div class="empty">No family relationship requests yet.</div>'}`;
    $$("[data-go]",content).forEach(b=>b.onclick=()=>navigate(b.dataset.go));
  }
  function requestCard(r, staff=false){
    return `<article class="card"><div class="card-top"><div><h3>${escapeHtml(r.relationship_type)} relationship</h3><div class="meta">Request ${escapeHtml(r.request_id)}<br>${staff?"From "+escapeHtml(r.requester_citizen_id)+" · To "+escapeHtml(r.related_citizen_id):"Other citizen: "+escapeHtml(r.requester_citizen_id===state.profile?.citizen_id?r.related_citizen_id:r.requester_citizen_id)}<br>Submitted ${date(r.created_at)}</div></div>${chip(r.status)}</div>
    <div class="meta">Other party consent: ${escapeHtml(r.related_party_status||"PENDING")} ${r.note?" · "+escapeHtml(r.note):""}</div>${r.decision_reason?`<div class="meta">Review note: ${escapeHtml(r.decision_reason)}</div>`:""}</article>`;
  }
  async function family(){
    const [reqs,rels,corrections]=await Promise.all([api("/api/v1/citizens/me/family-relationship-requests"),api("/api/v1/citizens/me/family-relationships"),api("/api/v1/citizens/me/family-corrections")]);
    content.innerHTML=`<div class="section-head"><div><h2>Request a family link</h2><p>Both citizens must consent, then a centre supervisor reviews the request. This does not change legal identity records.</p></div></div>
    <form id="family-create" class="card form-card"><div class="form-grid">
      <label class="field">Other synthetic citizen ID<input name="related_citizen_id" placeholder="PK-SYN-…" required></label>
      <label class="field">Relationship<select name="relationship_type" required><option value="PARENT">Parent</option><option value="CHILD">Child</option><option value="SPOUSE">Spouse</option><option value="SIBLING">Sibling</option><option value="GUARDIAN">Guardian</option><option value="DEPENDENT">Dependent</option><option value="OTHER">Other</option></select></label>
    </div><label class="field">Note (optional)<textarea name="note" maxlength="500" placeholder="Brief context using fictional details only"></textarea></label><button class="button button-primary">Submit relationship request</button></form>
    <div class="section-head"><div><h2>Your requests</h2><p>Incoming requests can be accepted or declined below.</p></div></div>
    ${reqs.map(r=>`<article class="card"><div class="card-top"><div><h3>${escapeHtml(r.relationship_type)} · ${r.requester_citizen_id===state.profile.citizen_id?"Outgoing":"Incoming"}</h3><div class="meta">${escapeHtml(r.requester_citizen_id===state.profile.citizen_id?r.related_citizen_id:r.requester_citizen_id)}<br>${date(r.created_at)}</div></div>${chip(r.status)}</div><div class="meta">Consent: ${escapeHtml(r.related_party_status||"PENDING")}</div>
    ${r.related_citizen_id===state.profile.citizen_id&&r.status==="PENDING"&&r.related_party_status==="PENDING"?`<div class="actions"><button class="button button-primary" data-consent="ACCEPT" data-id="${escapeHtml(r.request_id)}">Accept</button><button class="button button-danger" data-consent="DECLINE" data-id="${escapeHtml(r.request_id)}">Decline</button></div>`:""}
    ${r.decision_reason?`<div class="meta">Decision: ${escapeHtml(r.decision_reason)}</div>`:""}</article>`).join("")||'<div class="empty">No relationship requests yet.</div>'}
    <div class="section-head"><div><h2>Approved family links</h2><p>Reviewed relationship graph; no changes to family IDs.</p></div></div>
    ${rels.map(r=>`<article class="card"><div class="card-top"><div><h3>${escapeHtml(r.relationship_type)}</h3><div class="meta">Linked synthetic citizen: ${escapeHtml(r.related_citizen_id)}</div></div>${chip("APPROVED")}</div><form class="correction-form" data-relationship="${escapeHtml(r.relationship_id)}"><div class="form-grid"><label class="field">Proposed relationship<select name="proposed_relationship_type" required><option value="" selected disabled>Choose corrected relationship</option><option value="PARENT">Parent</option><option value="CHILD">Child</option><option value="SPOUSE">Spouse</option><option value="SIBLING">Sibling</option><option value="GUARDIAN">Guardian</option><option value="DEPENDENT">Dependent</option><option value="OTHER">Other</option></select></label><label class="field">Reason<input name="reason" minlength="10" maxlength="500" required></label></div><button class="button button-secondary">Request correction</button></form></article>`).join("")||'<div class="empty">No approved family links yet.</div>'}<div class="section-head"><div><h2>Correction requests</h2><p>Both citizens must agree before staff review.</p></div></div>${corrections.map(r=>`<article class="card"><div class="card-top"><div><h3>${escapeHtml(r.current_relationship_type)} → ${escapeHtml(r.proposed_relationship_type)}</h3><div class="meta">${escapeHtml(r.correction_id)} · ${escapeHtml(r.requester_citizen_id===state.profile.citizen_id?"Submitted by you":"Submitted by "+r.requester_citizen_id)}</div></div>${chip(r.status)}</div><div class="meta">Other party consent: ${escapeHtml(r.other_party_status)} · ${escapeHtml(r.requester_reason)}</div>${r.other_citizen_id===state.profile.citizen_id&&r.status==="PENDING"&&r.other_party_status==="PENDING"?`<div class="actions"><button class="button button-primary" data-correction-consent="ACCEPT" data-id="${escapeHtml(r.correction_id)}">Accept</button><button class="button button-danger" data-correction-consent="DECLINE" data-id="${escapeHtml(r.correction_id)}">Decline</button></div>`:""}${r.decision_reason?`<div class="meta">Review: ${escapeHtml(r.decision_reason)}</div>`:""}</article>`).join("")||'<div class="empty">No correction requests.</div>'}`;
    $$(".correction-form",content).forEach(form=>form.onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(form));try{await api("/api/v1/citizens/me/family-relationships/"+encodeURIComponent(form.dataset.relationship)+"/corrections",{method:"POST",body:JSON.stringify(data)});toast("Correction request submitted for the other citizen consent.");family();}catch(err){toast(err.message,true);}});
    $$("[data-correction-consent]",content).forEach(b=>b.onclick=async()=>{try{await api("/api/v1/citizens/me/family-corrections/"+encodeURIComponent(b.dataset.id)+"/consent",{method:"POST",body:JSON.stringify({decision:b.dataset.correctionConsent,reason:"Responded in citizen portal"})});toast("Correction consent recorded.");family();}catch(e){toast(e.message,true);}});
    $("#family-create").onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.currentTarget));try{await api("/api/v1/citizens/me/family-relationship-requests",{method:"POST",body:JSON.stringify(data)});toast("Relationship request submitted.");family();}catch(err){toast(err.message,true);}};
    $$("[data-consent]",content).forEach(b=>b.onclick=async()=>{try{await api(`/api/v1/citizens/me/family-relationship-requests/${encodeURIComponent(b.dataset.id)}/consent`,{method:"POST",body:JSON.stringify({decision:b.dataset.consent,reason:b.dataset.consent==="ACCEPT"?"Accepted in citizen portal":"Declined in citizen portal"})});toast("Your response was recorded.");family();}catch(e){toast(e.message,true);}});
  }

  async function familyTree(){
    const depth=state.treeDepth||3;
    const tree=await api("/api/v1/citizens/me/family-tree?depth="+depth);
    const generations=new Map();
    tree.nodes.forEach(person=>{const level=person.generation;if(!generations.has(level))generations.set(level,[]);generations.get(level).push(person);});
    const names={[-5]:"Earlier generation",[-4]:"Earlier generation",[-3]:"Earlier generation",[-2]:"Grandparents / earlier",[-1]:"Parents / earlier",0:"Your generation",1:"Children / next generation",2:"Grandchildren / next generation",3:"Later generation",4:"Later generation",5:"Later generation"};
    const rows=[...generations.entries()].sort((a,b)=>a[0]-b[0]).map(([level,people])=>`<section class="tree-generation"><div class="tree-generation-label">${escapeHtml(level===0?"Your generation":level<0?"Connected relatives · "+Math.abs(level)+" link(s) away":"Connected relatives · "+level+" link(s) away")}</div><div class="tree-people">${people.map(person=>{const related=tree.edges.filter(edge=>edge.source===person.citizen_id||edge.target===person.citizen_id);return `<article class="tree-person"><div class="tree-avatar" aria-hidden="true">${escapeHtml((person.full_name||"?").trim().charAt(0).toUpperCase())}</div><div><strong>${escapeHtml(person.full_name)}</strong><div class="meta">${escapeHtml(person.citizen_id)}</div><div class="meta">${escapeHtml(person.identity_status)} · ${related.length} approved link(s)</div>${(person.history_events||[]).map(event=>`<div class="meta">${escapeHtml(event.event_type.replaceAll("_"," "))} · ${escapeHtml(event.effective_date)} · ${escapeHtml(event.note)}</div>`).join("")}</div></article>`;}).join("")}</div></section>`).join("");
    const links=tree.edges.map(edge=>`<article class="card tree-link"><div><strong>${escapeHtml(edge.relationship_type.replaceAll("_"," "))}</strong><div class="meta">${escapeHtml(edge.source)} ↔ ${escapeHtml(edge.target)}</div></div>${chip("APPROVED")}</article>`).join("");
    content.innerHTML=`<div class="section-head"><div><h2>Family tree</h2><p>Multi-generation view of approved synthetic relationships connected to your account.</p></div><label class="field tree-depth-control">Generations <select id="tree-depth"><option value="1">1 link</option><option value="2">2 links</option><option value="3" selected>3 links</option><option value="4">4 links</option><option value="5">5 links</option></select></label><button class="button button-secondary" id="refresh-tree">Refresh tree</button></div><div class="tree-disclaimer">Synthetic demonstration graph only. This is not an official NADRA family record and does not verify legal kinship.</div><div class="tree-summary"><span><strong>${tree.nodes.length}</strong> people</span><span><strong>${tree.edges.length}</strong> approved relationships</span><span><strong>${tree.depth}</strong> link depth</span></div>${rows||'<div class="empty">No approved family relationships are connected to this account yet.</div>'}<div class="section-head"><div><h2>Relationship connections</h2><p>Each connection originates from a consented and staff-approved request.</p></div></div>${links||'<div class="empty">No approved connections yet.</div>'}`;
    $("#tree-depth").value=String(depth);
    $("#tree-depth").onchange=event=>{state.treeDepth=Number(event.target.value);familyTree();};
    $("#refresh-tree").onclick=familyTree;
  }

  async function requests(){
    const [items,notifications]=await Promise.all([api("/api/v1/citizens/me/service-requests"),api("/api/v1/citizens/me/notifications")]);
    content.innerHTML=`<div class="section-head"><div><h2>Request a service</h2><p>Changes are reviewed by centre staff. Card issuance creates a reference only, not a physical credential.</p></div></div>
    <div class="grid"><form id="card-form" class="card"><h3>Demo card request</h3><label class="field">Request type<select name="card_type"><option>NEW</option><option>REPLACEMENT</option><option>RENEWAL</option></select></label><label class="field">Note<input name="note" maxlength="500"></label><button class="button button-primary">Submit request</button></form>
    <form id="profile-form" class="card"><h3>Profile change request</h3><label class="field">New present address<input name="present_address" maxlength="240"></label><label class="field">New district<input name="district" maxlength="80"></label><label class="field">Note<input name="note" maxlength="500"></label><button class="button button-secondary">Submit for review</button></form></div>
    <div class="section-head"><div><h2>Your service requests</h2><p>Submission and review status.</p></div></div>
    ${items.map(r=>`<article class="card"><div class="card-top"><div><h3>${escapeHtml(r.request_type.replaceAll("_"," "))}</h3><div class="meta">${escapeHtml(r.request_id)} · ${date(r.created_at)}</div></div>${chip(r.status)}</div><div class="meta">${escapeHtml(JSON.stringify(r.payload))}</div>${r.card_reference?`<div class="meta">Synthetic card reference: ${escapeHtml(r.card_reference)}</div>`:""}${r.decision_reason?`<div class="meta">Review note: ${escapeHtml(r.decision_reason)}</div>`:""}</article>`).join("")||'<div class="empty">No service requests yet.</div>'}`;
    $("#card-form").onsubmit=e=>submitService(e,"/api/v1/citizens/me/card-requests",d=>({card_type:d.card_type,note:d.note}));
    $("#profile-form").onsubmit=e=>submitService(e,"/api/v1/citizens/me/profile-change-requests",d=>Object.fromEntries(Object.entries(d).filter(([k,v])=>v)));
  }
  async function submitService(e,path,shape){e.preventDefault();try{await api(path,{method:"POST",body:JSON.stringify(shape(Object.fromEntries(new FormData(e.currentTarget))))});toast("Request submitted for review.");requests();}catch(err){toast(err.message,true);}}
  async function inbox(){
    const notices=await api("/api/v1/citizens/me/notifications");
    $("#unread-count").textContent=notices.filter(n=>!n.read_at).length||"";
    content.innerHTML=`<div class="section-head"><div><h2>Notifications</h2><p>Private in-app updates for this synthetic citizen account.</p></div><button class="button button-secondary" id="read-all">Mark all read</button></div>
    ${notices.map(n=>`<article class="card"><div class="card-top"><div><h3>${escapeHtml(n.message||n.event_type.replaceAll("_"," "))}</h3><div class="meta">${date(n.created_at)}</div></div>${chip(n.read_at?"READ":"UNREAD")}</div>${!n.read_at?`<div class="actions"><button class="button button-secondary" data-read="${escapeHtml(n.notification_id)}">Mark read</button></div>`:""}</article>`).join("")||'<div class="empty">Your inbox is clear.</div>'}`;
    $("#read-all").onclick=async()=>{try{await api("/api/v1/citizens/me/notifications/read-all",{method:"POST"});inbox();}catch(e){toast(e.message,true);}};
    $$("[data-read]",content).forEach(b=>b.onclick=async()=>{try{await api(`/api/v1/citizens/me/notifications/${encodeURIComponent(b.dataset.read)}/read`,{method:"POST"});inbox();}catch(e){toast(e.message,true);}});
  }
  async function staffQueue(){
    const rows=await api("/api/v1/centres/family-relationship-requests?status=PENDING");
    content.innerHTML=`<div class="section-head"><div><h2>Pending family relationship requests</h2><p>Requests are visible only when both synthetic citizens belong to your centre, unless you are a demo administrator.</p></div><button class="button button-secondary" id="refresh-queue">Refresh</button></div>
    ${rows.map(r=>requestCard(r,true)+`<article class="card"><div class="meta">Request ${escapeHtml(r.request_id)} · Consent: ${escapeHtml(r.related_party_status)}</div><label class="field">Decision reason<input id="reason-${escapeHtml(r.request_id)}" value="Synthetic records reviewed" maxlength="500"></label><div class="actions"><button class="button button-primary" data-decision="APPROVE" data-id="${escapeHtml(r.request_id)}" ${r.related_party_status!=="ACCEPTED"?"disabled":""}>Approve</button><button class="button button-danger" data-decision="REJECT" data-id="${escapeHtml(r.request_id)}">Reject</button><button class="button button-secondary" data-audit="${escapeHtml(r.request_id)}">View audit</button></div><div id="audit-${escapeHtml(r.request_id)}"></div></article>`).join("")||'<div class="empty">No pending requests in your review scope.</div>'}`;
    $("#refresh-queue").onclick=staffQueue;
    $$("[data-decision]",content).forEach(b=>b.onclick=async()=>{const reason=$("#reason-"+CSS.escape(b.dataset.id)).value;try{await api(`/api/v1/centres/family-relationship-requests/${encodeURIComponent(b.dataset.id)}/decision`,{method:"POST",body:JSON.stringify({decision:b.dataset.decision,reason})});toast("Decision recorded.");staffQueue();}catch(e){toast(e.message,true);}});
    $$("[data-audit]",content).forEach(b=>b.onclick=async()=>{try{const events=await api(`/api/v1/centres/family-relationship-requests/${encodeURIComponent(b.dataset.audit)}/audit`);$("#audit-"+CSS.escape(b.dataset.audit)).innerHTML=`<div class="meta"><strong>Audit history</strong><br>${events.map(ev=>escapeHtml(ev.event_type)+" · "+escapeHtml(ev.actor_id)+" · "+date(ev.occurred_at)).join("<br>")}</div>`;}catch(e){toast(e.message,true);}});
  }


  async function staffFamilyHistory(){
    content.innerHTML='<div class="section-head"><div><h2>Family member history</h2><p>Record synthetic deceased-member annotations and historical clarifications. These notes do not alter a citizen identity status or an authoritative record.</p></div></div><form id="history-form" class="card form-card"><label class="field">Synthetic citizen ID<input name="citizen_id" required maxlength="32"></label><div class="form-grid"><label class="field">Event type<select name="event_type"><option value="DECEASED_RECORDED">Deceased recorded (synthetic)</option><option value="HISTORICAL_NOTE">Historical relationship note</option><option value="STATUS_CLARIFICATION">Status clarification</option></select></label><label class="field">Effective date<input name="effective_date" type="date" required></label></div><label class="field">Evidence/context note<textarea name="note" minlength="3" maxlength="500" required></textarea></label><button class="button button-primary">Record history annotation</button><button class="button button-secondary" type="button" id="load-history">Load history</button></form><div id="history-results"></div>';
    $("#history-form").onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.currentTarget));const citizenId=data.citizen_id;delete data.citizen_id;try{await api("/api/v1/citizens/"+encodeURIComponent(citizenId)+"/family-history-events",{method:"POST",body:JSON.stringify(data)});toast("Synthetic family history annotation recorded.");loadHistory(citizenId);}catch(err){toast(err.message,true);}};
    $("#load-history").onclick=()=>loadHistory($("#history-form [name=citizen_id]").value.trim());
    async function loadHistory(citizenId){if(!citizenId){toast("Enter a synthetic citizen ID.",true);return;}try{const rows=await api("/api/v1/citizens/"+encodeURIComponent(citizenId)+"/family-history-events");$("#history-results").innerHTML='<div class="section-head"><div><h2>Recorded history</h2></div></div>'+(rows.map(row=>'<article class="card"><div class="card-top"><div><h3>'+escapeHtml(row.event_type.replaceAll("_"," "))+'</h3><div class="meta">Effective '+escapeHtml(row.effective_date)+' · Recorded by '+escapeHtml(row.recorded_by)+'</div></div>'+chip("SYNTHETIC")+'</div><div class="meta">'+escapeHtml(row.note)+'</div></article>').join("")||'<div class="empty">No history annotations found.</div>');}catch(err){toast(err.message,true);}}
  }

  async function staffCorrectionQueue(){
    const rows=await api("/api/v1/centres/family-corrections?status=PENDING");
    const cards=rows.map(r=>'<article class="card"><div class="card-top"><div><h3>'+escapeHtml(r.current_relationship_type)+' → '+escapeHtml(r.proposed_relationship_type)+'</h3><div class="meta">Correction '+escapeHtml(r.correction_id)+' · Relationship '+escapeHtml(r.relationship_id)+'</div><div class="meta">Citizens: '+escapeHtml(r.requester_citizen_id)+' ↔ '+escapeHtml(r.other_citizen_id)+'</div></div>'+chip(r.status)+'</div><div class="meta">Consent: '+escapeHtml(r.other_party_status)+' · Reason: '+escapeHtml(r.requester_reason)+' · Other party note: '+escapeHtml(r.other_party_reason||"—")+'</div><label class="field">Decision reason<input id="correction-reason-'+escapeHtml(r.correction_id)+'" value="Synthetic correction reviewed" maxlength="500"></label><div class="actions"><button class="button button-primary" data-correction-decision="APPROVE" data-id="'+escapeHtml(r.correction_id)+'" '+(r.other_party_status!=="ACCEPTED"?"disabled":"")+'>Approve correction</button><button class="button button-danger" data-correction-decision="REJECT" data-id="'+escapeHtml(r.correction_id)+'">Reject</button><button class="button button-secondary" data-correction-audit="'+escapeHtml(r.correction_id)+'">View audit</button></div><div id="correction-audit-'+escapeHtml(r.correction_id)+'"></div></article>').join("");
    content.innerHTML='<div class="section-head"><div><h2>Family correction review</h2><p>Both citizens must consent before approval. Review remains centre-scoped.</p></div><button class="button button-secondary" id="refresh-corrections">Refresh</button></div>'+(cards||'<div class="empty">No pending family corrections in your review scope.</div>');
    $("#refresh-corrections").onclick=staffCorrectionQueue;
    $$("[data-correction-decision]",content).forEach(b=>b.onclick=async()=>{const reason=$("#correction-reason-"+CSS.escape(b.dataset.id)).value;try{await api("/api/v1/centres/family-corrections/"+encodeURIComponent(b.dataset.id)+"/decision",{method:"POST",body:JSON.stringify({decision:b.dataset.correctionDecision,reason})});toast("Family correction decision recorded.");staffCorrectionQueue();}catch(e){toast(e.message,true);}});
    $$("[data-correction-audit]",content).forEach(b=>b.onclick=async()=>{try{const events=await api("/api/v1/centres/family-corrections/"+encodeURIComponent(b.dataset.correctionAudit)+"/audit");$("#correction-audit-"+CSS.escape(b.dataset.correctionAudit)).innerHTML='<div class="meta"><strong>Audit history</strong><br>'+events.map(ev=>escapeHtml(ev.event_type)+" · "+escapeHtml(ev.actor_id)+" · "+date(ev.occurred_at)).join("<br>")+'</div>';}catch(e){toast(e.message,true);}});
  }

  async function staffServiceQueue(){
    const results=await Promise.all([
      api("/api/v1/centres/service-requests?status=PENDING"),
      api("/api/v1/centres/service-requests?status=APPROVED")
    ]);
    const pending=results[0], approvedCards=results[1].filter(r=>r.request_type==="CARD_REQUEST");
    const reviewHtml=pending.map(r=>'<article class="card"><div class="card-top"><div><h3>'+escapeHtml(r.request_type.replaceAll("_"," "))+'</h3><div class="meta">Request '+escapeHtml(r.request_id)+' · Submitted '+date(r.created_at)+'</div></div>'+chip(r.status)+'</div><div class="meta">Proposed data: '+escapeHtml(JSON.stringify(r.payload))+'<br>Citizen note: '+escapeHtml(r.citizen_note||"—")+'</div><label class="field">Decision reason<input id="service-reason-'+escapeHtml(r.request_id)+'" value="Synthetic request reviewed" maxlength="500"></label><div class="actions"><button class="button button-primary" data-service-decision="APPROVE" data-id="'+escapeHtml(r.request_id)+'">Approve</button><button class="button button-danger" data-service-decision="REJECT" data-id="'+escapeHtml(r.request_id)+'">Reject</button></div></article>').join("");
    const issueHtml=approvedCards.map(r=>'<article class="card"><div class="card-top"><div><h3>Approved card request</h3><div class="meta">Request '+escapeHtml(r.request_id)+' · Submitted '+date(r.created_at)+'</div></div>'+chip(r.status)+'</div><div class="actions"><button class="button button-secondary" data-issue-card="'+escapeHtml(r.request_id)+'">Issue synthetic card reference</button></div></article>').join("");
    content.innerHTML='<div class="section-head"><div><h2>Pending citizen service requests</h2><p>Review profile changes and synthetic card requests in your centre scope.</p></div><button class="button button-secondary" id="refresh-services">Refresh</button></div>'+(reviewHtml||'<div class="empty">No pending service requests.</div>')+'<div class="section-head"><div><h2>Approved card requests</h2><p>Issue a synthetic reference after approval. No physical credential is produced.</p></div></div>'+(issueHtml||'<div class="empty">No approved card requests awaiting issuance.</div>');
    $("#refresh-services").onclick=staffServiceQueue;
    $$("[data-service-decision]",content).forEach(b=>b.onclick=async()=>{const reason=$("#service-reason-"+CSS.escape(b.dataset.id)).value;try{await api("/api/v1/centres/service-requests/"+encodeURIComponent(b.dataset.id)+"/decision",{method:"POST",body:JSON.stringify({decision:b.dataset.serviceDecision,reason})});toast("Service request decision recorded.");staffServiceQueue();}catch(e){toast(e.message,true);}});
    $$("[data-issue-card]",content).forEach(b=>b.onclick=async()=>{try{const result=await api("/api/v1/centres/service-requests/"+encodeURIComponent(b.dataset.issueCard)+"/issue-card",{method:"POST"});toast("Synthetic reference issued: "+result.card_reference);staffServiceQueue();}catch(e){toast(e.message,true);}});
  }
  function navigate(section){state.section=section;loadSection();}
  function logout(callApi=true){
    if(callApi&&state.mode==="citizen"&&state.citizenToken)api("/api/v1/citizen-accounts/logout",{method:"POST"}).catch(()=>{});
    state.mode=null;state.citizenToken=null;state.staffKey=null;state.profile=null;
    $("#app-view").classList.add("hidden");$("#auth-view").classList.remove("hidden");$("#logout").classList.add("hidden");$("#citizen-login").reset();$("#staff-login").reset();content.innerHTML="";
  }
  $$(".tab").forEach(b=>b.onclick=()=>{$$(".tab").forEach(t=>{t.classList.toggle("active",t===b);t.setAttribute("aria-selected",String(t===b));});$("#citizen-login").classList.toggle("hidden",b.dataset.authTab!=="citizen");$("#staff-login").classList.toggle("hidden",b.dataset.authTab!=="staff");$("#activate-form").closest("details").classList.toggle("hidden",b.dataset.authTab!=="citizen");});
  $("#citizen-login").onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.currentTarget));try{const session=await api("/api/v1/citizen-accounts/login",{method:"POST",body:JSON.stringify(data)},null);state.citizenToken=session.access_token;const profile=await api("/api/v1/citizens/me",{}, "citizen");state.profile=profile;showApp("citizen");}catch(err){toast(err.message,true);}};
  $("#activate-form").onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(e.currentTarget));try{const session=await api("/api/v1/citizen-accounts/activate",{method:"POST",body:JSON.stringify(data)},null);state.citizenToken=session.access_token;state.profile=await api("/api/v1/citizens/me",{},"citizen");showApp("citizen");toast("Account activated.");}catch(err){toast(err.message,true);}};
  $("#staff-login").onsubmit=async e=>{e.preventDefault();const key=new FormData(e.currentTarget).get("api_key").trim();try{const previous=state.staffKey;state.staffKey=key;await api("/api/v1/centres/family-relationship-requests?status=PENDING",{},"staff");showApp("staff");}catch(err){state.staffKey=null;toast(err.message,true);}};
  $$(".nav-tab").forEach(b=>b.onclick=()=>navigate(b.dataset.section));
  $("#logout").onclick=()=>logout();
})();