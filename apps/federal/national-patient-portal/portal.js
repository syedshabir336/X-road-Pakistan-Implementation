const $=id=>document.getElementById(id);let cfg={identityToken:"",exchangeToken:""},profile=null,lastActivity=Date.now(),refreshToken="",accessExpiresAt=0;
const IDENTITY_API="/identity", EXCHANGE_API="/exchange", SESSION_IDLE_MS=15*60*1000;
function touch(){lastActivity=Date.now()}
["pointerdown","keydown","touchstart"].forEach(name=>document.addEventListener(name,touch,{passive:true}));
setInterval(()=>{if(cfg.identityToken && Date.now()-lastActivity>SESSION_IDLE_MS){alert("Your patient portal session expired after 15 minutes of inactivity.");disconnect()}},30000);
const esc=s=>String(s??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const url=(base,path)=>base+path;
const OIDC="/oidc", OIDC_CLIENT="sehat-portal", OIDC_REDIRECT=location.origin+"/callback";
const b64u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\\+/g,"-").replace(/\\//g,"_").replace(/=+$/,"");
const decodePart=s=>JSON.parse(atob(s.replace(/-/g,"+").replace(/_/g,"/")+"===".slice((s.length+3)%4)));
async function randomVerifier(){const b=crypto.getRandomValues(new Uint8Array(32));return b64u(b)}
async function startLogin(){
 const verifier=await randomVerifier(),state=crypto.randomUUID(),nonce=crypto.randomUUID();
 const challenge=b64u(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(verifier)));
 sessionStorage.setItem("oidc_verifier",verifier);sessionStorage.setItem("oidc_state",state);sessionStorage.setItem("oidc_nonce",nonce);
 const d=await fetch(OIDC+"/.well-known/openid-configuration",{cache:"no-store"}).then(r=>{if(!r.ok)throw new Error("Identity service discovery failed.");return r.json()});
 const u=new URL(d.authorization_endpoint);Object.entries({response_type:"code",client_id:OIDC_CLIENT,redirect_uri:OIDC_REDIRECT,scope:"openid profile",state,nonce,code_challenge:challenge,code_challenge_method:"S256"}).forEach(([k,v])=>u.searchParams.set(k,v));
 location.assign(u.toString());
}
async function verifyIdToken(token,nonce){
 const parts=token.split(".");if(parts.length!==3)throw new Error("Invalid identity token.");
 const head=decodePart(parts[0]),claims=decodePart(parts[1]);
 if(head.alg!=="RS256"||!head.kid)throw new Error("Unsupported identity-token signature.");
 const d=await fetch(OIDC+"/.well-known/openid-configuration",{cache:"no-store"}).then(r=>r.json());
 const jwks=await fetch(d.jwks_uri,{cache:"no-store"}).then(r=>r.json());const key=jwks.keys.find(k=>k.kid===head.kid);
 if(!key)throw new Error("Identity signing key not found.");
 const cryptoKey=await crypto.subtle.importKey("jwk",key,{name:"RSASSA-PKCS1-v1_5",hash:"SHA-256"},false,["verify"]);
 const signature=Uint8Array.from(atob(parts[2].replace(/-/g,"+").replace(/_/g,"/")+"===".slice((parts[2].length+3)%4)),c=>c.charCodeAt(0));
 const valid=await crypto.subtle.verify("RSASSA-PKCS1-v1_5",cryptoKey,signature,new TextEncoder().encode(parts[0]+"."+parts[1]));
 if(!valid||claims.iss!==d.issuer||claims.aud!==OIDC_CLIENT||claims.nonce!==nonce||claims.exp<=Math.floor(Date.now()/1000)||!claims.sub)throw new Error("Identity token validation failed.");
 return claims;
}
async function exchangeCode(code){
 const verifier=sessionStorage.getItem("oidc_verifier"),state=sessionStorage.getItem("oidc_state"),nonce=sessionStorage.getItem("oidc_nonce");
 const params=new URLSearchParams(location.search);
 if(!code||!verifier||params.get("state")!==state||!nonce)throw new Error("OIDC state validation failed. Restart sign-in.");
 const body=new URLSearchParams({grant_type:"authorization_code",client_id:OIDC_CLIENT,redirect_uri:OIDC_REDIRECT,code,code_verifier:verifier});
 const response=await fetch(OIDC+"/token",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body,cache:"no-store",credentials:"omit",redirect:"error"});
 const data=await response.json();if(!response.ok)throw new Error(data.detail||"OIDC token exchange failed.");
 await verifyIdToken(data.id_token,nonce);
 sessionStorage.removeItem("oidc_verifier");sessionStorage.removeItem("oidc_state");sessionStorage.removeItem("oidc_nonce");
 refreshToken=data.refresh_token;accessExpiresAt=Date.now()+data.expires_in*1000;cfg={identityToken:data.access_token,exchangeToken:data.access_token};
 history.replaceState({},document.title,"/");
}
async function refreshAccessToken(){
 if(!refreshToken)throw new Error("Your sign-in has expired. Sign in again.");
 const body=new URLSearchParams({grant_type:"refresh_token",client_id:OIDC_CLIENT,refresh_token:refreshToken});
 const response=await fetch(OIDC+"/token",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body,cache:"no-store",credentials:"omit",redirect:"error"});
 const data=await response.json();if(!response.ok){disconnect();throw new Error("Your sign-in expired. Please sign in again.");}
 refreshToken=data.refresh_token;accessExpiresAt=Date.now()+data.expires_in*1000;cfg={identityToken:data.access_token,exchangeToken:data.access_token};
}
async function finishLogin(){
 const params=new URLSearchParams(location.search);if(params.has("code"))await exchangeCode(params.get("code"));
 if(cfg.identityToken){await refreshAll();$("login").classList.add("hidden");$("app").classList.remove("hidden");$("connectionInfo").textContent="Identity: first-party OIDC · APIs: same-origin, token-validated";touch();}
}
async function api(base,path,token,options={}){if(refreshToken&&Date.now()>=accessExpiresAt-30000)await refreshAccessToken();const bearer=cfg.identityToken||token;const r=await fetch(url(base,path),{...options,mode:"same-origin",credentials:"omit",cache:"no-store",redirect:"error",headers:{"Authorization":"Bearer "+bearer,"Accept":"application/json","Content-Type":"application/json",...(options.headers||{})}});let data;try{data=await r.json()}catch{data={detail:r.statusText}}if(!r.ok)throw new Error(data.detail||("Request failed ("+r.status+")"));return data}
function showError(el,e){el.classList.remove("hidden");el.textContent=e.message||String(e)}
function field(k,v){return '<div class="card"><div class="k">'+esc(k)+'</div><div class="v">'+esc(v)+'</div></div>'}
function rows(items){return items.length?items.join(""):'<div class="empty">Nothing to display yet.</div>'}
function switchTab(name){document.querySelectorAll(".tab").forEach(x=>x.classList.add("hidden"));$("tab-"+name).classList.remove("hidden");document.querySelectorAll("[data-tab]").forEach(x=>x.classList.toggle("active",x.dataset.tab===name));}
function statusTag(s){const v=String(s||"unknown").toLowerCase();return '<span class="tag '+(v==="active"?"active":v)+'">'+esc(s||"Unknown")+'</span>'}
function resourceLabel(v){if(Array.isArray(v))return v.join(", ");if(typeof v==="string"){try{const parsed=JSON.parse(v);if(Array.isArray(parsed))return parsed.join(", ")}catch{return v}}return "Not specified"}
async function loadProfile(){profile=await api(IDENTITY_API,"/api/v1/me",cfg.identityToken);const p=profile.identity||{};$("welcome").textContent="Welcome, "+(p.display_name||"patient");$("patientName").textContent=p.display_name||"Patient";$("npiBadge").textContent=p.npi||"NPI";$("summary").innerHTML=[field("Identity status",p.identity_status),field("Patient type",p.person_type),field("Date of birth",p.date_of_birth),field("Provincial registrations",(profile.provincial_registrations||[]).length)].join("");const docs=(profile.documents||[]).map(d=>'<div class="row"><div><b>'+esc(d.document_type)+'</b><div class="muted small">'+esc(d.issuing_country)+' · ending '+esc(d.last_four||"••••")+'</div></div><div>'+statusTag(d.verification_status)+'</div></div>');const links=(profile.linked_health_systems||[]).map(x=>'<div class="row"><div><b>'+esc(x.system)+'</b><div class="muted small">Linked '+esc(x.created_at)+'</div></div>'+statusTag("Linked")+'</div>');$("profileDetails").innerHTML='<div class="grid">'+field("NPI",p.npi)+field("Identity status",p.identity_status)+field("Visa status",profile.foreign_status?.visa_status||"Not applicable")+field("Temporary identity",p.temporary?"Yes":"No")+'</div><h3>Document metadata</h3>'+rows(docs)+'<h3>Linked health systems</h3>'+rows(links);}
async function loadRecordsData(){const npi=profile?.identity?.npi;if(!npi)throw new Error("Patient identity profile is not loaded.");const d=await api(EXCHANGE_API,"/api/v1/patients/"+encodeURIComponent(npi)+"/records",cfg.exchangeToken);const items=Array.isArray(d)?d:(d.records||d.items||[]);const html=items.map(r=>'<div class="event"><b>'+esc(r.resource_type||r.type||r.title||"Clinical record")+'</b><div class="muted small">'+esc(r.provider_id||r.source_provider||"Provider")+" · "+esc(r.recorded_at||r.created_at||r.effective_date||"Date unavailable")+'</div><pre>'+esc(JSON.stringify(r.resource||r.payload||r,null,2))+'</pre></div>');$("recordsList").innerHTML=items.length?'<div class="timeline">'+html.join("")+'</div>':'<div class="empty">No clinical records have been shared with this patient yet.</div>';$("recentRecords").innerHTML=items.length?html.slice(0,2).join(""):'<div class="empty">No records available yet.</div>';}
async function loadConsentsData(){const npi=profile.identity.npi;const d=await api(EXCHANGE_API,"/api/v1/patients/"+encodeURIComponent(npi)+"/consents",cfg.exchangeToken);const items=Array.isArray(d)?d:(d.consents||d.grants||d.items||[]);$("consentList").innerHTML=rows(items.map(c=>{const active=String(c.status||"").toLowerCase()==="active"||c.active===true;return '<div class="row"><div><b>'+esc(c.organization_name||c.organization_id||c.grantee||"Organization")+'</b><div class="muted small">Resources: '+esc(resourceLabel(c.resource_types||c.permitted_resource_types))+'<br>Expires: '+esc(c.expires_at||c.expiry||"No expiry")+'</div></div><div class="actions">'+statusTag(c.status|| (active?"active":"unknown"))+(active?'<button class="btn danger" data-revoke="'+esc(c.consent_id||c.id)+'">Revoke</button>':"")+'</div></div>'}));}
async function revoke(id){if(!id||!confirm("Revoke this organization's consent? This will block future access covered by the grant."))return;await api(EXCHANGE_API,"/api/v1/patients/"+encodeURIComponent(profile.identity.npi)+"/consents/"+encodeURIComponent(id)+"/revoke",cfg.exchangeToken,{method:"POST",body:"{}"});await loadConsents();}
async function loadHistoryData(){const d=await api(EXCHANGE_API,"/api/v1/patients/"+encodeURIComponent(profile.identity.npi)+"/access-history",cfg.exchangeToken);const items=Array.isArray(d)?d:(d.events||d.history||d.items||[]);$("historyList").innerHTML=rows(items.map(x=>'<div class="row"><div><b>'+esc(x.action||x.event_type||"Access event")+'</b><div class="muted small">'+esc(x.organization_id||x.actor_id||"Actor unavailable")+'</div></div><div class="small">'+esc(x.occurred_at||x.created_at||"")+'</div></div>'));}
async function loadRecords(){try{await loadRecordsData()}catch(e){const msg='<div class="notice error">'+esc(e.message||e)+'</div>';$("recordsList").innerHTML=msg;$("recentRecords").innerHTML=msg;throw e}}
async function loadConsents(){try{await loadConsentsData()}catch(e){$("consentList").innerHTML='<div class="notice error">'+esc(e.message||e)+'</div>';throw e}}
async function loadHistory(){try{await loadHistoryData()}catch(e){$("historyList").innerHTML='<div class="notice error">'+esc(e.message||e)+'</div>';throw e}}
async function refreshAll(){await loadProfile();await Promise.allSettled([loadRecords(),loadConsents(),loadHistory()]);}
$("connect").onclick=()=>startLogin().catch(e=>showError($("loginError"),e));
document.querySelectorAll("[data-tab]").forEach(b=>b.onclick=()=>switchTab(b.dataset.tab));document.querySelectorAll("[data-go]").forEach(b=>b.onclick=()=>switchTab(b.dataset.go));
$("refreshProfile").onclick=loadProfile;$("refreshRecords").onclick=loadRecords;$("refreshConsents").onclick=loadConsents;$("refreshHistory").onclick=loadHistory;
$("consentList").onclick=e=>{const b=e.target.closest("[data-revoke]");if(b)revoke(b.dataset.revoke).catch(err=>alert(err.message));};
function disconnect(){if(refreshToken){const body=new URLSearchParams({token:refreshToken});fetch(OIDC+"/revoke",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body,keepalive:true}).catch(()=>{});}refreshToken="";accessExpiresAt=0;cfg={identityToken:"",exchangeToken:""};profile=null;$("app").classList.add("hidden");$("login").classList.remove("hidden");}
$("signout").onclick=disconnect;$("disconnect").onclick=disconnect;

finishLogin().catch(e=>showError($("loginError"),e));
