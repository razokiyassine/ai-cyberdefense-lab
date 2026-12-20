'use strict';
const $ = id => document.getElementById(id);
const esc = x => String(x ?? '—').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const pct = x => x === null || x === undefined || x === '' || !Number.isFinite(Number(x)) ? '—' : (Number(x)*100).toFixed(2).replace('.',',')+' %';
const num = x => Number.isFinite(Number(x)) ? Number(x).toLocaleString('fr-FR') : '—';
const labels = {high:'Haute',medium:'Moyenne',normal:'Normale',pending:'À traiter',approved:'Approuvée',rejected:'Rejetée',authentication:'Authentification',network:'Réseau',random_forest:'Random Forest',logistic_regression:'Régression logistique',isolation_forest:'Isolation Forest',mlp_pytorch:'MLP PyTorch',majority_baseline:'Baseline',ignore:'Ignorer',analyze:'Analyser',escalate:'Escalader'};
const label = x => labels[x] ?? x ?? '—';
const badge = x => `<span class="badge ${['high','medium','normal','pending','approved','rejected'].includes(x)?x:''}">${esc(label(x))}</span>`;
let state, tab='overview', run='', page=0, filterStatus='pending', filterPriority='all', filterScenario='all', filterQuery='', refreshing=false, busy=false;
const perPage=15;

function table(headers, rows, className='') {
  if (!rows.length) return '<p class="empty">Aucune donnée disponible.</p>';
  return `<div class="table-wrap"><table class="${className}"><thead><tr>${headers.map(h=>`<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.map(row=>`<tr>${row.map(cell=>`<td>${cell}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
const card = (title, body) => `<section class="card"><h3>${esc(title)}</h3>${body}</section>`;
const unavailable = '<p class="empty">Fichier de résultats non disponible sur SOC-01.</p>';
const metric = (name,value,kind='') => `<article class="metric ${kind}"><span>${esc(name)}</span><strong>${esc(num(value))}</strong></article>`;

function modelTable(rows, name='model') {
  return table(['Modèle','Accuracy','Précision','Rappel','F1','FP','FN'], (rows??[]).map(r=>[esc(label(r[name])),pct(r.accuracy),pct(r.precision),pct(r.recall),pct(r.f1),esc(r.fp),esc(r.fn)]),'metric-table');
}

function overview() {
  const s=state.stats, e=state.experiments;
  const scenarios = Object.entries(state.scenarios).map(([key,value])=>`<div class="scenario-row"><div class="row-between"><strong>${esc(key)} · ${key==='S01'?'Authentification':'Trafic atypique'}</strong><span>${num(value.alerts)} alertes / ${num(value.total)} observations</span></div><progress value="${Number(value.alerts)}" max="${Number(value.total)||1}" aria-label="Alertes ${esc(key)}"></progress></div>`).join('');
  const replay = (e.replay??[]).find(r=>r.scenario==='TOTAL');
  return `<h2>Centre des opérations de sécurité</h2><p class="intro muted">Rejeu de télémétrie synthétique et triage sur SOC-01.</p><div class="metrics">${metric('Événements reçus',s.total)}${metric('Alertes IA',s.alerts,'alert')}${metric('À traiter',s.pending)}${metric('Tickets simulés',s.tickets)}</div>`+
    `<div class="grid">${card('Scénarios Red Team',scenarios||unavailable)}${card('Priorités et décisions',table(['Indicateur','Total'],[['Priorité haute',num(s.high)],['Priorité moyenne',num(s.medium)],['Approuvées',num(s.approved)],['Rejetées',num(s.rejected)],['Sans recommandation SOAR',num(s.unproposed)]]))}</div>`+
    card('Détecteur opérationnel',`<div class="row-between"><div><strong>${esc(label(e.selection?.model??'random_forest'))}</strong><p class="muted">Critère de sélection : F1 sur validation (${pct(e.selection?.validation_f1)})</p></div><button id="goto-alerts">Traiter les alertes</button></div>`+(replay?`<div class="note">Évaluation indépendante S01/S02 : précision ${pct(replay.precision)} · rappel ${pct(replay.recall)} · F1 ${pct(replay.f1)}.</div>`:'<p class="muted">Les métriques de rejeu seront affichées après import des résultats d’évaluation depuis Kali.</p>'));
}

function alertView() {
  const option=(v,t,selected)=>`<option value="${esc(v)}" ${selected===v?'selected':''}>${esc(t)}</option>`;
  const selected = state.events.filter(e=>(filterStatus==='all'||(filterStatus==='alerts'?e.prediction===1:e.status===filterStatus))&&(filterPriority==='all'||e.priority===filterPriority)&&(filterScenario==='all'||e.scenario===filterScenario)&&(!filterQuery||e.event_id.toLowerCase().includes(filterQuery.toLowerCase()))).sort((a,b)=>({high:0,medium:1,normal:2}[a.priority]??3)-({high:0,medium:1,normal:2}[b.priority]??3)||a.event_id.localeCompare(b.event_id));
  const pages=Math.max(1,Math.ceil(selected.length/perPage)); page=Math.min(page,pages-1);
  return `<div class="row-between"><div><h2>Alertes &amp; SOAR</h2><p class="intro muted">Inspecter les observations et autoriser les réponses simulées.</p></div><button id="propose" ${state.stats.unproposed===0||!state.run_id?'disabled':''}>Générer les recommandations (${state.stats.unproposed})</button></div>`+
    `<div class="filters"><label>État <select id="status-filter">${['pending','alerts','approved','rejected','normal','all'].map(v=>option(v,({alerts:'Toutes les alertes',all:'Tous les événements'}[v]??label(v)),filterStatus)).join('')}</select></label><label>Priorité <select id="priority-filter">${['all','high','medium','normal'].map(v=>option(v,v==='all'?'Toutes':label(v),filterPriority)).join('')}</select></label><label>Scénario <select id="scenario-filter">${['all','S01','S02'].map(v=>option(v,v==='all'?'Tous':v,filterScenario)).join('')}</select></label><label>Événement <input id="query-filter" value="${esc(filterQuery)}" placeholder="Identifiant" autocomplete="off"></label></div>`+
    `<div class="card"><div class="row-between"><h3>${num(selected.length)} résultats</h3><span class="muted">Page ${page+1} / ${pages}</span></div>${table(['Événement','Scénario','Score IA','Priorité','Playbook','État','Ticket','Détail'],selected.slice(page*perPage,(page+1)*perPage).map(e=>[esc(e.event_id),esc(e.scenario),pct(e.score),badge(e.priority),esc(label(e.playbook)),badge(e.status),esc(e.ticket_id),`<button class="secondary details-button" data-event="${esc(e.event_id)}">Voir</button>`]))}<div class="pagination"><button class="secondary" id="prev" ${page===0?'disabled':''}>Précédent</button><button class="secondary" id="next" ${page+1>=pages?'disabled':''}>Suivant</button></div></div>`;
}

function models() {
  const e=state.experiments, rows=e.models??[], benchmark=e.benchmark??[], quality=e.quality;
  let body=`<h2>Modèles &amp; données</h2><p class="intro muted">Comparaisons réalisées sur des partitions distinctes.</p>`;
  if (quality) body+=`<div class="metrics">${metric('Données brutes',quality.rows_raw)}${metric('Doublons supprimés',quality.duplicates_removed)}${metric('Entraînement',quality.splits?.train?.total??0)}${metric('Test',quality.splits?.test?.total??0)}</div>`;
  body+=card('Machine Learning · Validation',modelTable(rows.filter(r=>r.dataset==='validation')));
  body+=card('Machine Learning · Test',modelTable(rows.filter(r=>r.dataset==='test')));
  body+=card('TensorFlow / Keras',e.tensorflow?modelTable([{model:'MLP TensorFlow',...e.tensorflow}]):unavailable);
  body+=card('NSL-KDD · Test officiel',modelTable(benchmark.filter(r=>r.split==='official_test')));
  body+=card('NSL-KDD · Test strict',modelTable(benchmark.filter(r=>r.split==='strict_test')));
  body+=card('Assistant IA Red Team',e.assistant?table(['Dataset','Méthode','Observations','Accuracy','F1 macro'],e.assistant.map(r=>[esc(r.dataset),esc(r.method),esc(r.observations),pct(r.accuracy),pct(r.macro_f1)])):unavailable);
  body+=card('Évaluation des scénarios S01/S02',e.replay?table(['Scénario','Observations','Précision','Rappel','F1','VP','FP','FN'],e.replay.map(r=>[esc(r.scenario),esc(r.observations),pct(r.precision),pct(r.recall),pct(r.f1),esc(r.tp),esc(r.fp),esc(r.fn)])):unavailable);
  return body;
}

function robustness() {
  const e=state.experiments, rows=e.robustness??[];
  return `<h2>Robustesse du détecteur</h2><p class="intro muted">Variations de télémétrie prédéfinies, indépendantes des prédictions. Aucune optimisation de contournement.</p>`+
    card('Validation · Avant / après',modelTable(rows.filter(r=>r.dataset==='validation'),'condition'))+
    card('Test · Avant / après',modelTable(rows.filter(r=>r.dataset==='test'),'condition'))+
    card('Rejeu Red Team · Évaluation indépendante',e.robust_replay?table(['Scénario','Condition','Précision','Rappel','F1','VP','FP','FN'],e.robust_replay.map(r=>[esc(r.scenario),esc(r.condition),pct(r.precision),pct(r.recall),pct(r.f1),esc(r.tp),esc(r.fp),esc(r.fn)])):unavailable);
}

function learning() {
  const q=state.experiments.qlearning;
  if(!q) return '<h2>Q-Learning</h2>'+unavailable;
  return `<h2>Reinforcement Learning</h2><p class="intro muted">Expérience pédagogique de décision simulée, sans action sur les infrastructures.</p><div class="metrics">${metric('Épisodes train',q.episodes_train)}${metric('Épisodes test',q.episodes_test)}${metric('États',q.policy?.length??0)}${metric('Actions',3)}</div>`+
    card('Comparaison des politiques',table(['Politique','Récompense moyenne','Suspects ignorés','Fausses escalades','Investigations'],Object.entries(q.comparison??{}).map(([k,v])=>[esc(k==='baseline'?'Règles':'Q-Learning'),esc(v.average_reward),num(v.missed_suspicious),num(v.false_escalations),num(v.investigations)])))+
    card('Politique initiale apprise',table(['Gravité','Confiance','Coût','Recommandation'],(q.policy??[]).filter(r=>Number(r.evidence)===0).map(r=>[esc(r.gravity),esc(r.confidence),esc(r.cost),esc(label(r.recommended_action))])));
}

function audit() {
  return `<h2>Journal d’audit</h2><p class="intro muted">200 dernières opérations, toutes exécutions confondues.</p>`+card('Historique',table(['ID','Horodatage UTC','Source','Action','Détails'],state.audit.map(r=>[esc(r.id),esc(r.timestamp),esc(r.source_ip),esc(r.action),`<div class="audit-text">${esc(r.details)}</div>`])));
}

function render() {
  if(!state) return;
  $('view').innerHTML=({overview,alerts:alertView,models,robustness,learning,audit}[tab])();
  document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('active',b.dataset.tab===tab));
  $('goto-alerts')?.addEventListener('click',()=>switchTab('alerts'));
  if(tab==='alerts') {
    for(const [id,callback] of [['status-filter',v=>filterStatus=v],['priority-filter',v=>filterPriority=v],['scenario-filter',v=>filterScenario=v]]) $(id).addEventListener('change',ev=>{callback(ev.target.value);page=0;render();});
    $('query-filter').addEventListener('change',ev=>{filterQuery=ev.target.value;page=0;render();});
    $('prev').addEventListener('click',()=>{page--;render();});
    $('next').addEventListener('click',()=>{page++;render();});
    document.querySelectorAll('.details-button').forEach(b=>b.addEventListener('click',()=>showDetail(b.dataset.event)));
    $('propose').addEventListener('click',()=>post('/api/propose',{run_id:state.run_id}));
  }
}

function switchTab(value) {tab=value;page=0;render();}
function showDetail(eventId) {
  const e=state.events.find(x=>x.event_id===eventId);if(!e)return;
  const payload=e.payload_json??{};
  const fields=[['Événement',e.event_id],['Exécution',e.run_id],['Scénario',e.scenario],['Score IA',pct(e.score)],['Priorité',label(e.priority)],['État',label(e.status)],['Playbook',label(e.playbook)],['Horodatage observé',e.observed_at],['Reçu par SOC',e.received_at],['Échecs auth.',payload.failed_logins],['Connexions',payload.connections],['Octets source',payload.src_bytes],['Octets destination',payload.dst_bytes],['Protocole',payload.protocol],['Réponse proposée',e.proposed_action],['Ticket',e.ticket_id],['Analyste',e.decided_by],['Justification',e.reason],['Résultat',e.result]];
  $('detail-body').innerHTML=`<dl>${fields.map(([key,val])=>`<dt>${esc(key)}</dt><dd>${esc(val)}</dd>`).join('')}</dl>`+(e.action_id&&e.status==='pending'?`<label for="reason">Justification de l’analyste (obligatoire)</label><textarea id="reason" maxlength="300" placeholder="Motif de la décision…"></textarea><p class="muted">La validation crée uniquement un ticket simulé. Aucun changement système.</p><div class="action-buttons"><button id="approve">Approuver</button><button id="reject" class="danger">Rejeter</button></div><p id="detail-error" role="alert" class="error"></p>`:'');
  for(const [id,decision] of [['approve','approved'],['reject','rejected']]) $(id)?.addEventListener('click',()=>{const reason=$('reason').value.trim();if(!reason){$('detail-error').textContent='Une justification est obligatoire.';return;}post('/api/decide',{action_id:e.action_id,decision,reason},true);});
  $('detail').showModal();
}

async function refresh() {
  if(refreshing||busy)return;refreshing=true;
  try {
    const response=await fetch('/api/state'+(run?'?run='+encodeURIComponent(run):''),{cache:'no-store'});
    const data=await response.json();if(!response.ok)throw Error(data.error??'Lecture impossible');
    state=data;run=data.run_id??'';
    $('run').innerHTML=data.runs.length?data.runs.map(r=>`<option value="${esc(r.run_id)}">${esc(r.run_id)} · ${num(r.total)}</option>`).join(''):'<option value="">Aucune exécution</option>';
    $('run').value=run;
    $('connection').textContent='● SOC connecté';$('connection').classList.remove('offline');
    render();
  } catch(error) {$('connection').textContent='SOC indisponible';$('connection').classList.add('offline');$('notice').textContent=error.message;}
  finally{refreshing=false;}
}

async function post(path,payload,dialog=false) {
  if(busy)return;busy=true;
  try{
    const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':state.csrf},body:JSON.stringify(payload)});
    const result=await response.json();if(!response.ok)throw Error(result.error??'Opération impossible');
    if(dialog)$('detail').close();$('notice').textContent='Opération enregistrée dans le journal SOC.';
  }catch(error){if(dialog&&$('detail-error'))$('detail-error').textContent=error.message;else $('notice').textContent=error.message;}
  finally{busy=false;if(!$('detail').open)await refresh();}
}

document.querySelectorAll('.tab').forEach(b=>b.addEventListener('click',()=>switchTab(b.dataset.tab)));
$('run').addEventListener('change',event=>{run=event.target.value;page=0;refresh();});
$('refresh').addEventListener('click',()=>refresh());
refresh();
setInterval(()=>{if(!$('detail').open&&!['INPUT','SELECT','TEXTAREA'].includes(document.activeElement?.tagName))refresh();},10000);
