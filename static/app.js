'use strict';
const data=JSON.parse(document.getElementById('dataset').textContent);
const E=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const slug=s=>s.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'');
const $=id=>document.getElementById(id);
const topics=new Map(data.findings.map(f=>[slug(f[0]),f[0]]));
const recMap=new Map(data.records.map(r=>[r.ID,r]));
const searchMap=new Map(data.findings.map(f=>[slug(f[0]),(f.join(' ')+' '+[...new Set([...f[3].split(' '),...data.records.filter(r=>r.Topic===f[0]).map(r=>r.ID)])].map(id=>Object.values(recMap.get(id)||{}).join(' ')).join(' ')).toLowerCase()]));
const navItems=[...document.querySelectorAll('[data-nav-topic]')];
const tiles=[...document.querySelectorAll('[data-catalog-topic]')];
const views=[...document.querySelectorAll('.view')];
let current='',filtered=[];
const sectionId=hash=>hash.split('--')[0];
function refreshHeader(){document.documentElement.style.setProperty('--top',document.querySelector('.topbar').getBoundingClientRect().height+'px')}
refreshHeader();window.addEventListener('resize',refreshHeader);
function route(){
 let id;
 try{id=decodeURIComponent(location.hash.slice(1))||'topics'}catch{id='topics'}
 if(data.legacy&&data.legacy[id])id=data.legacy[id];
 if(recMap.has(id))id=slug(recMap.get(id).Topic)+'--'+id;
 if(id.startsWith('record-')&&recMap.has(id.slice(7)))id=slug(recMap.get(id.slice(7)).Topic)+'--'+id.slice(7);
 let root=sectionId(id),target=$(id);
 if(!views.some(v=>v.id===root)||!target){root='topics';id=root;target=$(root)}
 if(!location.hash)history.replaceState(null,'','#'+root);
 let changed=current!==root;current=root;
 for(const v of views)v.hidden=v.id!==root;
 for(const a of navItems){if(a.dataset.navTopic===root)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')}
 for(const a of document.querySelectorAll('.topnav a')){if(a.hash==='#'+root||(a.hash==='#topics'&&topics.has(root)))a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')}
 $('topic-select').value=topics.has(root)||root==='hadith-criticism'?root:'topics';
 document.title="Tracing the Sunnah";
 if(root==='index')drawIndex();if(root==='hadith-criticism')drawCrit();
 if(changed){window.scrollTo(0,0);let active=navItems.find(x=>x.dataset.navTopic===root);if(active&&window.innerWidth>850){const side=document.querySelector('.sidebar');let a=active.getBoundingClientRect(),b=side.getBoundingClientRect();if(a.top<b.top||a.bottom>b.bottom)side.scrollTop+=a.top-b.top-100}}
 if(id!==root)requestAnimationFrame(()=>{target.scrollIntoView({block:'start'});if(target.classList.contains('evidence-card'))target.focus({preventScroll:true})});
}
window.addEventListener('hashchange',route);$('topic-select').addEventListener('change',e=>{location.hash=e.target.value});
$('print').addEventListener('click',()=>window.print());
function match(q,text){return q.toLowerCase().trim().split(/\s+/).filter(Boolean).every(term=>text.includes(term))}
function filterNav(){
 const q=$('nav-search').value;let n=0;
 for(const a of navItems){a.hidden=!match(q,a.textContent.toLowerCase());if(!a.hidden)n++}
 document.querySelectorAll('[data-nav-group]').forEach(g=>g.hidden=![...g.querySelectorAll('[data-nav-topic]')].some(a=>!a.hidden));$('nav-empty').hidden=n!==0;
}
function filterCatalog(){
 const q=$('catalog-search').value;let n=0;
 for(const a of tiles){a.hidden=!match(q,a.textContent.toLowerCase()+' '+searchMap.get(a.dataset.catalogTopic));if(!a.hidden)n++}
 document.querySelectorAll('.catalog-group').forEach(g=>g.hidden=![...g.querySelectorAll('[data-catalog-topic]')].some(a=>!a.hidden));
 $('catalog-count').textContent=n+' of '+tiles.length+' topics';$('catalog-empty').hidden=n!==0;
}
$('nav-search').addEventListener('input',filterNav);$('catalog-search').addEventListener('input',filterCatalog);
function choose(id,field){const a=$(id);for(const x of [...new Set(data.records.map(r=>r[field]))].sort()){const o=document.createElement('option');o.value=x;o.textContent=x;a.appendChild(o)}}
choose('index-area','Area');for(const t of [...topics.values()].sort()){const opt=document.createElement('option');opt.value=t;opt.textContent=t;$('index-topic').appendChild(opt)}choose('index-layer','Layer');choose('index-date','Date kind');
function drawIndex(){
 let q=$('index-search').value;
 filtered=data.records.filter(r=>(!$('index-area').value||r.Area===$('index-area').value)&&(!$('index-topic').value||(r.Topic===$('index-topic').value||data.findings.some(f=>f[0]===$('index-topic').value&&f[3].split(' ').includes(r.ID))))&&(!$('index-layer').value||r.Layer===$('index-layer').value)&&(!$('index-date').value||r['Date kind']===$('index-date').value)&&match(q,Object.values(r).join(' ').toLowerCase()));
 if($('index-sort').value==='date')filtered.sort((a,b)=>(a['AH from']??a['AH to']??99999)-(b['AH from']??b['AH to']??99999)||a.ID.localeCompare(b.ID));else filtered.sort((a,b)=>a.Topic.localeCompare(b.Topic)||a.ID.localeCompare(b.ID));
 $('index-count').textContent=filtered.length+' of '+data.records.length+' evidence entries';
 $('index-results').innerHTML=filtered.map(r=>'<article class="index-record"><p class="meta">'+E(r.Topic)+' · '+E(r.Layer)+' · '+E(r.ID)+'</p><h3>'+E(r.Issue)+'</h3><p><b>'+E(r['Narrator or author'])+'</b> — '+E(r.Witness)+'</p><p><a href="'+E(r.URL)+'" target="_blank" rel="noopener noreferrer">'+E(r.Source)+' ↗</a></p><p class="meta">'+E(r['Event period'])+' · '+E(r['Date kind'])+'</p><a class="index-link" href="#'+slug(r.Topic)+'--'+E(r.ID)+'">Read in topic study →</a></article>').join('')||'<p>No matching evidence entries.</p>';
}
for(const id of ['index-area','index-topic','index-layer','index-date','index-sort','index-search'])$(id).addEventListener(id==='index-search'?'input':'change',drawIndex);
$('export-csv').addEventListener('click',()=>{const fields=Object.keys(data.records[0]);let csv=[fields,...filtered.map(r=>fields.map(f=>r[f]))].map(row=>row.map(v=>'"'+String(v??'').replaceAll('"','""')+'"').join(',')).join('\r\n');let blob=new Blob(['\ufeff'+csv],{type:'text/csv;charset=utf-8'});let u=URL.createObjectURL(blob);let a=document.createElement('a');a.href=u;a.download='salah_evidence_filtered.csv';a.click();setTimeout(()=>URL.revokeObjectURL(u),1000)});

function drawCrit(){
 const q=$('crit-search').value,a=$('crit-authority').value,sc=$('crit-scope').value;
 const hits=data.critical_judgments.filter(j=>(!a||j.authority===a)&&(!sc||j.assessment_scope===sc)&&match(q,(Object.values(j).join(' ')+' '+Object.values(recMap.get(j.evidence_id)||{}).join(' ')).toLowerCase()));
 const groups=new Map();for(const j of hits){if(!groups.has(j.evidence_id))groups.set(j.evidence_id,[]);groups.get(j.evidence_id).push(j)}
 $('crit-count').textContent=hits.length+' of '+data.critical_judgments.length+' entries across '+groups.size+' evidence records';
 $('crit-results').innerHTML=[...groups].map(([id,js])=>{const r=recMap.get(id);return '<article class="critical-record"><p class="meta">'+E(r.Topic)+' · '+E(id)+'</p><h3><a href="#'+slug(r.Topic)+'--'+E(id)+'">'+E(r.Issue)+'</a></h3><p class="meta">'+E(r.Source)+'</p>'+js.map(j=>'<div class="judgment-card"><div class="meta">'+E(j.assessment_scope)+' · '+E(j.id)+'</div><h4>'+E(j.authority)+(j.death_ah?' (d. '+E(j.death_ah)+' AH)':'')+' — '+E(j.judgment)+'</h4><p><b>Subject:</b> '+E(j.subject)+'</p>'+(j.reason?'<p>'+E(j.reason)+'</p>':'')+'<p><a href="'+E(j.url)+'" target="_blank" rel="noopener noreferrer">'+E(j.source_ref)+' ↗</a></p>'+(j.provenance&&j.provenance!=='Previously indexed attribution'?'<p class="meta">'+E(j.provenance)+'</p>':'')+'</div>').join('')+'</article>'}).join('')||'<p>No matching judgments.</p>';
}
for(const id of ['crit-search','crit-authority','crit-scope'])$(id).addEventListener(id==='crit-search'?'input':'change',drawCrit);

route();
