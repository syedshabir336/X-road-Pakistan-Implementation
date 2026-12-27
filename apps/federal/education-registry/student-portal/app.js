const API="/api/v1/education",OIDC="/oidc",OIDC_CLIENT="sehat-portal",REDIRECT_URI=location.origin+"/student/";let accessToken="",refreshToken="",accessExpiresAt=0;const $=id=>document.getElementById(id);
const b64u=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replaceAll("+","-").replaceAll("/","_").replace(/=+$/,"");
const decodePart=s=>JSON.parse(atob(s.replace(/-/g,"+").replace(/_/g,"/")+"===".slice((s.length+3)%4)));
async function discovery(){const r=await fetch(OIDC+"/.well-known/openid-configuration",{cache:"no-store",credentials:"same-origin"});if(!r.ok)throw new Error("Identity service discovery failed.");return r.json()}
async function startLogin(){
 const verifier=b64u(crypto.getRandomValues(new Uint8Array(32))),state=crypto.randomUUID(),nonce=crypto.randomUUID();
 const challenge=b64u(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(verifier)));
 sessionStorage.setItem("education_oidc_verifier",verifier);sessionStorage.setItem("education_oidc_state",state);sessionStorage.setItem("education_oidc_nonce",nonce);
 await discovery();
 const u=new URL(OIDC+"/authorize",location.origin);
 Object.entries({response_type:"code",client_id:OIDC_CLIENT,redirect_uri:REDIRECT_URI,scope:"openid profile",state,nonce,code_challenge:challenge,code_challenge_method:"S256"}).forEach(([k,v])=>u.searchParams.set(k,v));
 location.assign(u.toString());
}
async function verifyIdToken(token,nonce){
 const parts=token.split(".");if(parts.length!==3)throw new Error("Invalid identity token.");
 const head=decodePart(parts[0]),claims=decodePart(parts[1]),d=await discovery();
 if(head.alg!=="RS256"||!head.kid)throw new Error("Unsupported identity-token signature.");
 const jwks=await fetch(OIDC+"/.well-known/jwks.json",{cache:"no-store"}).then(r=>{if(!r.ok)throw new Error("Identity signing keys unavailable.");return r.json()});
 const jwk=jwks.keys.find(k=>k.kid===head.kid);if(!jwk)throw new Error("Identity signing key not found.");
 const key=await crypto.subtle.importKey("jwk",jwk,{name:"RSASSA-PKCS1-v1_5",hash:"SHA-256"},false,["verify"]);
 const signature=Uint8Array.from(atob(parts[2].replace(/-/g,"+").replace(/_/g,"/")+"===".slice((parts[2].length+3)%4)),c=>c.charCodeAt(0));
 const valid=await crypto.subtle.verify("RSASSA-PKCS1-v1_5",key,signature,new TextEncoder().encode(parts[0]+"."+parts[1]));
 const audience=Array.isArray(claims.aud)?claims.aud.includes(OIDC_CLIENT)&&(!claims.azp||claims.azp===OIDC_CLIENT):claims.aud===OIDC_CLIENT;
 if(!valid||claims.iss!==d.issuer||!audience||claims.nonce!==nonce||claims.exp<=Math.floor(Date.now()/1000)||!claims.sub)throw new Error("Identity token validation failed.");
 return claims;
}
async function exchangeCode(){
 const params=new URLSearchParams(location.search),code=params.get("code"),verifier=sessionStorage.getItem("education_oidc_verifier"),state=sessionStorage.getItem("education_oidc_state"),nonce=sessionStorage.getItem("education_oidc_nonce");
 if(params.has("error"))throw new Error(params.get("error_description")||params.get("error"));
 if(!code||!verifier||params.get("state")!==state||!nonce)throw new Error("OIDC state validation failed. Restart sign-in.");
 const body=new URLSearchParams({grant_type:"authorization_code",client_id:OIDC_CLIENT,redirect_uri:REDIRECT_URI,code,code_verifier:verifier});
 const response=await fetch(OIDC+"/token",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body,cache:"no-store",credentials:"same-origin",redirect:"error"});
 const data=await response.json();if(!response.ok)throw new Error(data.detail||"Sign-in token exchange failed.");
 await verifyIdToken(data.id_token,nonce);
 accessToken=data.access_token;refreshToken=data.refresh_token||"";accessExpiresAt=Date.now()+data.expires_in*1000;
 ["education_oidc_verifier","education_oidc_state","education_oidc_nonce"].forEach(k=>sessionStorage.removeItem(k));
 history.replaceState({},document.title,REDIRECT);
}
async function refreshAccess(){
 if(!refreshToken)throw new Error("Your sign-in has expired. Sign in again.");
 const body=new URLSearchParams({grant_type:"refresh_token",client_id:OIDC_CLIENT,refresh_token:refreshToken});
 const response=await fetch(OIDC+"/token",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body,cache:"no-store",credentials:"same-origin",redirect:"error"});
 const data=await response.json();if(!response.ok){signOut(false);throw new Error("Your sign-in expired. Please sign in again.");}
 accessToken=data.access_token;refreshToken=data.refresh_token||"";accessExpiresAt=Date.now()+data.expires_in*1000;
}
async function request(path,options={},retried=false){if(!accessToken)throw new Error("Please sign in.");if(refreshToken&&Date.now()>=accessExpiresAt-30000)await refreshAccess();const r=await fetch(API+path,{...options,cache:"no-store",credentials:"same-origin",redirect:"error",headers:{Authorization:"Bearer "+accessToken,Accept:"application/json","Content-Type":"application/json",...(options.headers||{})}});const data=await r.json().catch(()=>({}));if(r.status===401&&refreshToken&&!retried){await refreshAccess();return request(path,options,true)}if(!r.ok)throw new Error(data.detail||"Request failed ("+r.status+")");return data}
function esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}function date(v){return v?new Date(v).toLocaleDateString():"—"}function render(data){const enrolments=data.enrolments||[],credentials=enrolments.flatMap(e=>e.credentials||[]),eligible=credentials.filter(c=>["MATRIC_CERTIFICATE","INTERMEDIATE_CERTIFICATE"].includes(c.credential_type)&&c.verification_status==="VERIFIED"),apps=data.ibcc_applications||[];$("credentialChoice").innerHTML=eligible.length?'<option value="">Select verified board credential</option>'+eligible.map(c=>'<option value="'+esc(c.credential_id)+'">'+esc(c.title)+' · '+esc(c.award_date)+'</option>').join(""):'<option value="">No eligible verified board credentials</option>';$("applyButton").disabled=!eligible.length;$("studentName").textContent=data.display_name;$("studentRef").textContent=data.student_ref+" · SYNTHETIC RECORD";$("enrolmentCount").textContent=enrolments.length;$("activeCount").textContent=enrolments.filter(e=>e.status==="ACTIVE").length;$("credentialCount").textContent=credentials.length;$("applicationCount").textContent=apps.length;$("history").innerHTML=enrolments.length?enrolments.map(e=>'<article class="record"><h3>'+esc(e.program)+' · '+esc(e.level)+'</h3><div class="meta"><span>'+esc(e.institution)+'</span><span>·</span><span>'+esc(e.start_date)+' to '+esc(e.end_date||"Present")+'</span><span class="pill">'+esc(e.status)+'</span></div><div class="subgrid"><section><h4>Academic events</h4>'+(e.events.length?e.events.map(x=>'<p><strong>'+esc(x.event_type)+'</strong> · '+esc(x.academic_period)+' · '+esc(x.payload?.note||"Record on file")+'</p>').join(""):'<p>No progress events recorded.</p>')+'</section><section><h4>Semester results</h4>'+(e.semesters.length?e.semesters.map(x=>'<p>'+esc(x.academic_period)+' · GPA '+esc(x.gpa)+' · '+esc(x.credits_earned)+' credits earned · '+esc(x.standing)+'</p>').join(""):'<p>No semester results recorded.</p>')+'</section><section><h4>Graduation assessment</h4>'+(e.graduation_assessment?'<p><span class="pill">'+esc(e.graduation_assessment.status)+'</span> · CGPA '+esc(e.graduation_assessment.cumulative_gpa)+' · '+esc(e.graduation_assessment.total_credits_earned)+' credits</p>':'<p>No assessment on file.</p>')+'</section><section><h4>Issued credentials</h4>'+(e.credentials.length?e.credentials.map(x=>'<p>'+esc(x.title)+' · '+esc(x.credential_type)+' · '+esc(x.award_date)+' · <span class="pill">'+esc(x.verification_status)+'</span></p>').join(""):'<p>No credentials issued.</p>')+'</section></div></article>').join(""):'<p class="muted">No enrolments are currently linked to this student reference.</p>';$("applications").innerHTML=apps.length?'<table><thead><tr><th>Requested equivalence</th><th>Purpose</th><th>Status</th><th>Submitted</th><th>Decision note</th></tr></thead><tbody>'+apps.map(a=>'<tr><td>'+esc(a.requested_equivalence)+'</td><td>'+esc(a.purpose||"—")+'</td><td><span class="pill">'+esc(a.status)+'</span></td><td>'+date(a.created_at)+'</td><td>'+esc(a.decision_reason||"—")+'</td></tr>').join("")+'</tbody></table>':'<p class="muted">No IBCC equivalence applications found.</p>'}async function load(){const data=await request("/student/me");render(data)}
function showError(id,error){$(id).textContent=error.message;$(id).style.color="#a33"}
function showWorkspace(){ $("login").hidden=true;$("workspace").hidden=false; }
async function signOut(showLogin=true){const token=refreshToken;accessToken="";refreshToken="";accessExpiresAt=0;if(token){const body=new URLSearchParams({client_id:OIDC_CLIENT,token});try{await fetch(OIDC+"/revoke",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body,cache:"no-store",credentials:"same-origin",redirect:"error"})}catch{}}$("workspace").hidden=true;$("login").hidden=false;if(showLogin){$("loginMessage").textContent="You have signed out of this student portal.";$("loginMessage").style.color="";}}
$("loginForm").addEventListener("submit",async e=>{e.preventDefault();$("loginMessage").textContent="Redirecting to secure sign in…";try{await startLogin()}catch(err){showError("loginMessage",err)}});
$("applicationForm").addEventListener("submit",async e=>{e.preventDefault();const body=Object.fromEntries(new FormData(e.currentTarget));try{const result=await request("/ibcc/applications",{method:"POST",body:JSON.stringify(body)});$("applicationMessage").textContent="Application submitted: "+result.application_id+" · "+result.status;$("applicationMessage").style.color="#087b82";e.currentTarget.reset();await load()}catch(err){showError("applicationMessage",err)}});
$("refresh").onclick=async()=>{try{await load()}catch(err){showError("loginMessage",err)}};
$("logout").onclick=()=>signOut(true);
(async()=>{try{const params=new URLSearchParams(location.search);if(params.has("code")||params.has("error"))await exchangeCode();if(accessToken){await load();showWorkspace()}}catch(err){signOut(false);showError("loginMessage",err)}})();
