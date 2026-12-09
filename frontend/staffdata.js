// Coûts du personnel › Données source (salariés, indépendants) et Imputation du personnel. Données sensibles : visibles et modifiables par les administrateurs seulement.
// Chargé après staffcalc.js et avant app.js ; utilise ses fonctions (esc, eur, num, pct, kpi, table, token…) au moment de l'appel.
const SD_YEAR = new Date().getFullYear();
let sd = {view: (() => { try { return localStorage.getItem('lm_staff_view') === 'real' ? 'real' : 'annual'; } catch { return 'annual'; } })(), loaded: false, restricted: false, error: null, doc: null, base: null, canEdit: false, upload: false, dirty: false, msg: '',
          tab: 'salarie', sel: {salarie: null, independant: null}, acc: null, inv: {}, q: '', results: null};
const SD_SLIP_KINDS = {regular: 'Salaire', vacation: 'Pécule de vacances', bonus: 'Prime de fin d’année'};
const SD_KINDS = {vehicule: 'Véhicule', carte_essence: 'Carte essence', telephone: 'Abonnement téléphone', autre: 'Autre avantage'};
const SD_SHARES = [['XC', 'XC'], ['MODERN_RALLY', 'Modern Rally'], ['HISTORIC_RALLY', 'Historic Rally'], ['HISTORIC_RACING', 'Historic Racing'], ['SHARED', 'Shared Services'], ['MANAGEMENT', 'Management']];
const sdAuth = () => (typeof token !== 'undefined' && token) ? {Authorization: 'Bearer ' + token} : {};
const sdId = () => 'x' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
const sdSurname = surnameOf, sdByName = byName;          // tri sur le nom de famille : voir names.js
const sdPeople = k => (sd.doc ? sd.doc.people.filter(p => p.kind === k).sort(sdByName) : []);
const sdPerson = id => sd.doc && sd.doc.people.find(p => p.id === id);
const sdNum = v => { const n = parseFloat(String(v).replace(',', '.')); return isFinite(n) ? n : 0; };
const sdEur2 = n => new Intl.NumberFormat(LOCALE(), {style: 'currency', currency: 'EUR', minimumFractionDigits: 2, maximumFractionDigits: 2}).format(n || 0);
const sdMonthsElapsed = () => new Date().getMonth() + 1;
const sdPlural = (n, w) => `${n} ${w}${n > 1 ? 's' : ''}`;

async function sdLoad() {
  try {
    const r = await fetch('/api/staff', {headers: sdAuth()});
    if (!r.ok) throw new Error('Erreur ' + r.status);
    const j = await r.json();
    sd.loaded = true; sd.error = null; sd.restricted = !!j.restricted;
    if (!j.restricted && !sd.dirty) { sd.doc = j.data; sd.base = j.updated_at; sd.updatedBy = j.updated_by; sd.canEdit = !!j.can_edit; sd.canSave = j.can_save !== false; sd.upload = !!j.upload && sd.canSave; }
  } catch (e) { sd.loaded = true; sd.error = e.message; }
}

async function sdSave() {
  sd.msg = 'Enregistrement…'; sdDraw();
  try {
    const r = await fetch('/api/staff', {method: 'PUT', headers: {'Content-Type': 'application/json', ...sdAuth()}, body: JSON.stringify({data: sd.doc, base: sd.base})});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Données refusées (vérifiez les champs, ex. imputation ≤ 100 %).');
    sd.base = j.updated_at; sd.updatedBy = j.updated_by; sd.dirty = false; sd.msg = 'Enregistré.';
  } catch (e) { sd.msg = 'Échec de l’enregistrement : ' + e.message; }
  sdDraw();
}

const sdTouch = () => { sd.dirty = true; sd.msg = ''; const b = document.querySelector('[data-sd-save]'); if (b) b.disabled = false; };
window.addEventListener('beforeunload', e => { if (sd.dirty && sd.canSave !== false) { e.preventDefault(); e.returnValue = ''; } });

// ---- Pages -------------------------------------------------------------------------------------------------------
function staffSourceBlocks() {
  return [{static: '<section class="block" data-bid="staff-src"><div class="block-head"><h3>Données source du personnel</h3></div><div class="block-body" id="staff-source"><p class="na loading">Chargement…</p></div></section>'}];
}
function staffPeopleBlocks() {
  return [{static: '<section class="block" data-bid="staff-ppl"><div class="block-head"><h3>Imputation du personnel sur les BU et Shared Services</h3></div><div class="block-body" id="staff-people"><p class="na loading">Chargement…</p></div></section>'}];
}

function sdGate() {
  if (!sd.loaded) return '<p class="na loading">Chargement…</p>';
  if (sd.error) return `<p class="neg">${esc(sd.error)}</p>`;
  if (sd.restricted) return '<p class="na">Ces données (rémunérations, coûts par personne) sont réservées aux administrateurs de Logbook.</p>';
  return '';
}
const sdBar = () => sd.canSave === false ? `<div class="sdbar sim"><span class="chip bad">Simulation</span><span class="na">Vos modifications ne sont pas enregistrées : elles disparaissent à la fermeture de la page. Les valeurs de référence sont celles de leur propriétaire (les fiches de paie et les imports ne sont pas modifiables).</span><button type="button" data-sd-reload>Restaurer les valeurs par défaut</button></div>` : `<div class="sdbar"><button type="button" class="primary" data-sd-save${sd.dirty ? '' : ' disabled'}>Enregistrer</button>
  <button type="button" data-sd-reload>Annuler les modifications</button>${sd.canEdit ? ' <label class="btn" title="Archive ZIP préparée pour le premier remplissage (staff.json + fiches PDF)">Importer (ZIP)<input type="file" accept=".zip,application/zip" data-sd-import hidden></label>' : ''}${sd.canEdit ? ' <label class="btn" title="PDF de paie du secrétariat social (ou le ZIP qui le contient) : lit le brut, les cotisations patronales et le net de chaque personne">Importer la paie (PDF)<input type="file" accept=".pdf,.zip,application/pdf,application/zip" data-sd-payroll hidden></label>' : ''}<span class="na">${esc(sd.msg || (sd.base ? 'Dernier enregistrement : ' + new Date(sd.base).toLocaleString(LOCALE()) + (sd.updatedBy ? ' par ' + sd.updatedBy : '') + '.' : 'Rien d’enregistré pour le moment.'))}</span></div>`;

const sdIn = (field, val, o = {}) => `<input class="sdin" ${o.type === 'text' ? 'type="text"' : 'type="number" step="' + (o.step || '0.01') + '"'} data-f="${field}"${o.pid ? ` data-pid="${o.pid}"` : ''}${o.i != null ? ` data-i="${o.i}"` : ''}${o.sub ? ` data-sub="${o.sub}"` : ''} value="${esc(val ?? '')}"${sd.canEdit ? '' : ' disabled'}${o.ph ? ` placeholder="${esc(o.ph)}"` : ''}>`;
const sdField = (label, html, hint = '') => `<label class="sdfield"><span>${esc(label)}</span>${html}${hint ? `<small class="na">${esc(hint)}</small>` : ''}</label>`;

// Cotisations sociales d'un gérant (hors 620/621) : moyenne mensuelle comptabilisée en 618001 depuis le début de l'année.
function sdSocial(p) {
  const d = sd.acc && sd.acc.director; if (!d || p.in_payroll !== false) return 0;
  return Object.values(d.social_by_month || {}).reduce((t, v) => t + v, 0) / Math.max(1, sdMonthsElapsed());
}
function sdCalcCards(p) {
  const params = sd.doc.params;
  if (p.kind === 'salarie') {
    const c = SC.employeeCosts(p, params, sdSocial(p));
    return `<div class="kpis">${kpi('Coût société annualisé', eur(c.annual), '', `(${sdEur2(c.brut)} + ${sdEur2(c.patronal)}) × ${num(c.factor)}`)}${kpi('Coût société mensuel', eur(c.monthly))}${kpi('Coût société journalier', sdEur2(c.daily), '', `${num(params.days_per_year * p.fte / 100)} jours / an`)}${kpi('Coût société horaire', sdEur2(c.hourly), '', `${num(p.hours_week / 5)} h / jour`)}${kpi('Coût société journalier ajusté', sdEur2(c.dailyAdj), c.adjFactor === 1 ? '' : 'adj', `facturable ${num(p.billable_pct ?? 100)} % · temps presté ${num(p.hours_pct ?? 100)} %`)}${kpi('Coût société horaire ajusté', sdEur2(c.hourlyAdj), c.adjFactor === 1 ? '' : 'adj', `facturable ${num(p.billable_pct ?? 100)} % · temps presté ${num(p.hours_pct ?? 100)} %`)}</div>`
      + `<small class="na">Rémunération annualisée : ${eur(c.remunAnnual)} · autres coûts récurrents (×12) : ${eur(c.recurringAnnual)} · hors salaire (×12) : ${eur(c.extrasAnnual)}.</small>`
      + (!p.active || p.end ? `<p class="na">${p.end ? 'Sortie le ' + esc(fmtDate(p.end)) + '. ' : ''}${!p.active ? 'Personne inactive : ' : ''}ces montants sont des <b>taux</b> (coût d’une année complète à la rémunération moyenne), pas un total : ils ne dépendent pas de la durée de présence. ${!p.active ? 'Elle n’entre pas dans les coûts annualisés ; ' : ''}son coût réel ${SD_YEAR} est la somme de ses fiches : <b>${sdEur2(sdPersonReal(p))}</b>.</p>` : '')
      + (c.provisional ? `<p class="neg">⚠ Aucune fiche de salaire : le calcul repose sur un brut provisoire${c.brut ? '' : ' (non renseigné)'} et des cotisations estimées. Importez ou saisissez la fiche de paie.</p>`
        : `<p class="na">Base : moyenne de ${c.ref.n} fiche${c.ref.n > 1 ? 's' : ''} de salaire (${esc(c.ref.from)}${c.ref.n > 1 ? ' → ' + esc(c.ref.to) : ''}) : brut ${sdEur2(c.brut)} + cotisations patronales ${sdEur2(c.patronal)}${c.ref.estimated ? ` <span class="neg">(dont ${c.ref.estimated} fiche${c.ref.estimated > 1 ? 's' : ''} sans cotisations : estimées au taux de la personne)</span>` : ' (réelles, des fiches)'}${c.ref.excluded.length ? ` <small>· mois incomplet exclu de la moyenne : ${esc(c.ref.excluded.join(', '))}</small>` : ''}.</p>`);
  }
  const inv = sd.inv[p.id], okl = sdInvOk(inv), prior = inv ? inv.list.filter(x => x.prior) : [], tot = okl.reduce((t, x) => t + x.untaxed, 0), fees = sdFees(inv), c = SC.independentCosts(p, params, fees, sdActiveMonths(p, inv));
  return (prior.length ? `<p class="neg">⚠ ${esc(sdPlural(prior.length, 'facture'))} d’une année précédente comptabilisée${prior.length > 1 ? 's' : ''} en ${SD_YEAR} ${prior.length > 1 ? 'ne sont pas reprises' : 'n’est pas reprise'} (${prior.map(x => esc(x.number) + ' du ' + esc(fmtDate(x.date)) + ' : ' + sdEur2(x.untaxed) + ' HT').join(' ; ')}) : ${prior.length > 1 ? 'elles ne comptent ni' : 'elle ne compte ni'} dans les totaux, ni dans les mois d’activité, ni dans le coût.</p>` : '') + `<div class="kpis">${kpi('Facturé ' + SD_YEAR + ' (HT)', eur(tot), '', inv ? sdPlural(okl.length, 'facture') : 'à charger')}${kpi('Honoraires ' + SD_YEAR + ' (comptes 613)', eur(fees), 'adj', inv ? (tot - fees > 0.5 ? `hors ${eur(tot - fees)} de frais avancés` : 'toute la facturation') : 'à charger')}${kpi('Coût réel ' + SD_YEAR + ' (à ce jour)', eur(c.realYtd), '', `honoraires facturés${c.extrasAnnual ? ' + hors facture' : ''}, sans projection`)}${kpi('Coût projeté sur 1 an', eur(c.annual), '', `honoraires ${eur(fees)} ÷ ${num(c.monthsActive)} mois (${p.active_months > 0 ? 'saisis' : sdServiceMonths(inv).length ? sdServiceMonths(inv)[0].slice(2).replace('-', '/') + ' à ' + sdServiceMonths(inv).slice(-1)[0].slice(2).replace('-', '/') : 'mois écoulés'}) = ${eur(c.invoicedMonthlyAvg)} / mois × 12${c.extrasAnnual ? ' + hors facture' : ''}`)}${kpi('Coût mensuel (projeté)', eur(c.monthly))}${kpi('Coût journalier', sdEur2(c.daily))}${kpi('Coût horaire', sdEur2(c.hourly))}${kpi('Coût journalier ajusté', sdEur2(c.dailyAdj), c.adjFactor === 1 ? '' : 'adj', `facturable ${num(p.billable_pct ?? 100)} % · temps presté ${num(p.hours_pct ?? 100)} %`)}${kpi('Coût horaire ajusté', sdEur2(c.hourlyAdj), c.adjFactor === 1 ? '' : 'adj', `facturable ${num(p.billable_pct ?? 100)} % · temps presté ${num(p.hours_pct ?? 100)} %`)}</div>`;
}

function sdExtras(p) {
  const rows = (p.extras || []).map((e, i) => `<tr><td>${sdIn('label', e.label, {type: 'text', pid: p.id, i, sub: 'extra', ph: 'Libellé'})}</td>
    <td><select class="sdin" data-f="kind" data-pid="${p.id}" data-i="${i}" data-sub="extra"${sd.canEdit ? '' : ' disabled'}>${Object.entries(SD_KINDS).map(([k, l]) => `<option value="${k}"${e.kind === k ? ' selected' : ''}>${l}</option>`).join('')}</select></td>
    <td>${sdIn('monthly', e.monthly, {pid: p.id, i, sub: 'extra'})}</td><td>${sdIn('note', e.note, {type: 'text', pid: p.id, i, sub: 'extra', ph: 'Note'})}</td>
    <td>${sd.canEdit ? `<button type="button" class="mini" data-sd-del-extra data-pid="${p.id}" data-i="${i}" title="Supprimer" aria-label="Supprimer">✕</button>` : ''}</td></tr>`);
  return `<h4 class="sub">${p.kind === 'salarie' ? 'Coûts hors salaire' : 'Coûts hors facture'}</h4>`
    + (rows.length ? table(['Libellé', 'Type', '€ / mois', 'Note', ''], rows, 'prodtable sdtable') : '<p class="na">Aucun : véhicule, carte essence, abonnement téléphone ou autre avantage mis à disposition.</p>')
    + (sd.canEdit ? `<button type="button" data-sd-add-extra data-pid="${p.id}">+ Ajouter un coût</button>` : '');
}

function sdPayslips(p) {
  const slips = SC.sortedSlips(p);
  const rows = slips.map(s => { const i = p.payslips.indexOf(s);
    const file = s.file ? `<a href="#" data-sd-open data-pid="${p.id}" data-month="${s.month}" data-kind="${SC.kindOf(s)}">${esc(s.file.name)}</a>` : (sd.canEdit && sd.upload ? `<input type="file" accept="application/pdf" data-sd-upload data-pid="${p.id}" data-month="${s.month}" data-kind="${SC.kindOf(s)}">` : '–');
    return `<tr><td><b>${esc(s.month)}</b>${SC.kindOf(s) === 'regular' ? '' : `<br><small class="na">${esc(tx(SD_SLIP_KINDS[SC.kindOf(s)]))}</small>`}</td><td>${sdIn('brut', s.brut, {pid: p.id, i, sub: 'slip'})}</td><td>${sdIn('patronal', s.patronal, {pid: p.id, i, sub: 'slip', ph: 'estimé'})}</td><td>${sdIn('net', s.net, {pid: p.id, i, sub: 'slip'})}</td>
      <td>${sdIn('other', s.other, {pid: p.id, i, sub: 'slip'})}</td><td>${file}</td><td>${sd.canEdit ? `<button type="button" class="mini" data-sd-del-slip data-pid="${p.id}" data-i="${i}" title="Supprimer" aria-label="Supprimer">✕</button>` : ''}</td></tr>`; });
  const regs = slips.filter(x => SC.kindOf(x) === 'regular'), next = regs.length ? (() => { const [y, m] = regs[regs.length - 1].month.split('-').map(Number); return m === 12 ? `${y + 1}-01` : `${y}-${String(m + 1).padStart(2, '0')}`; })() : `${SD_YEAR}-01`;
  return '<h4 class="sub">Fiches de paie</h4>'
    + (rows.length ? table(['Mois', 'Brut', 'Cotisations patronales', 'Net', 'Autres coûts société', 'Fiche (PDF)', ''], rows, 'prodtable sdtable') : '<p class="na">Aucune fiche saisie.</p>')
    + (sd.canEdit ? `<div class="sdadd"><input type="month" id="sd-newmonth" value="${next}"> <select class="sdin" id="sd-newkind" style="max-width:220px">${Object.entries(SD_SLIP_KINDS).map(([k, l]) => `<option value="${k}">${esc(tx(l))}</option>`).join('')}</select> <button type="button" data-sd-add-slip data-pid="${p.id}">+ Ajouter cette fiche</button>${sd.upload ? '' : ' <small class="na">Dépôt de PDF indisponible : bucket de stockage non configuré (les chiffres se saisissent à la main).</small>'}</div>` : '')
    + '<small class="na">Une fiche par type et par mois : salaire, pécule de vacances, prime de fin d’année. Le pécule et la prime comptent dans le coût réel et dans le contrôle comptable, mais pas dans le brut de référence ni dans les coûts récurrents. Brut de référence = moyenne des salaires de l’année. Cotisations patronales : celles de la fiche si renseignées, sinon estimées au taux ci-dessus.</small>';
}

function sdPersonPanel(p) {
  const emp = p.kind === 'salarie';
  const base = `<div class="sdgrid">${sdField('Nom', sdIn('name', p.name, {type: 'text', pid: p.id}))}${sdField('Fonction', sdIn('function', p.function, {type: 'text', pid: p.id}))}${sdField('Date d’entrée', dpField(`data-f="start" data-pid="${p.id}"`, p.start || '', sd.canEdit ? '' : ' disabled'), emp ? 'un mois d’entrée incomplet (après le 1er) est exclu de la moyenne de référence' : '')}${sdField('Date de sortie', dpField(`data-f="end" data-pid="${p.id}"`, p.end || '', sd.canEdit ? '' : ' disabled'), emp ? 'à renseigner pour une personne sortie (et décocher « Actif ») ; le mois de sortie incomplet est exclu de la moyenne' : '')}
    ${emp ? sdField('Temps de travail (%)', sdIn('fte', p.fte, {pid: p.id, step: '1'}), '100 = temps plein') + sdField('Heures / semaine (temps plein)', sdIn('hours_week', p.hours_week, {pid: p.id, step: '0.5'}))
          + sdField('Cotisations patronales estimées (%)', sdIn('patronal_pct', p.patronal_pct, {pid: p.id}), 'si absentes de la fiche') + sdField('Coefficient d’annualisation', sdIn('factor', p.factor, {pid: p.id, ph: num(sd.doc.params.annual_factor)}), '13,92 employé (13e mois + double pécule) · 12 ouvrier / gérant') + (() => { const ri = SC.refInfo(p); return ri.n ? sdField('Brut mensuel de référence (€)', `<input class="sdin" value="${Math.round(ri.brut * 100) / 100}" disabled>`, `moyenne de ${ri.n} salaire${ri.n > 1 ? 's' : ''} (${esc(ri.from)}${ri.n > 1 ? ' → ' + esc(ri.to) : ''}) : brut et cotisations viennent des fiches de paie`) : sdField('Brut mensuel de référence (€)', sdIn('brut_override', p.brut_override, {pid: p.id, ph: 'aucune fiche'}), 'provisoire : aucune fiche de salaire pour le moment'); })()
          + sdField('Autres coûts société récurrents (€ / mois)', sdIn('monthly_other', p.monthly_other, {pid: p.id}), 'chèques-repas, assurance groupe…')
        : sdField('Mois d’activité pris en compte', sdIn('active_months', p.active_months, {pid: p.id, step: '0.5', ph: 'auto : ' + sdActiveMonths(p, sd.inv[p.id])}), 'pour la projection sur 1 an ; vide = une facture = un mois (se terminant au mois de la dernière facture ; facture du 1er au 5 = mois précédent)') + sdField('Temps (jours facturables) (%)', sdIn('fte', p.fte, {pid: p.id, step: '1'}), '100 = temps plein') + sdField('Heures / semaine', sdIn('hours_week', p.hours_week, {pid: p.id, step: '0.5'}))}
    ${sdField('Taux facturable (%)', sdIn('billable_pct', p.billable_pct ?? 100, {pid: p.id, step: '1'}), 'part des heures facturables à des clients externes (50 = la moitié) : sert au coût ajusté')}${sdField('Temps presté / horaire de base (%)', sdIn('hours_pct', p.hours_pct ?? 100, {pid: p.id, step: '1'}), '120 = preste en moyenne 20 % de plus que l’horaire de base')}
    ${emp ? sdField('Rémunération en 620/621', `<input type="checkbox" class="sdin" data-f="in_payroll" data-pid="${p.id}"${p.in_payroll !== false ? ' checked' : ''}${sd.canEdit ? '' : ' disabled'}>`, 'à décocher pour le gérant (payé via un autre compte)') : ''}${sdField('Actif', `<input type="checkbox" class="sdin" data-f="active" data-pid="${p.id}"${p.active ? ' checked' : ''}${sd.canEdit ? '' : ' disabled'}>`)}${sdField('Note', sdIn('note', p.note, {type: 'text', pid: p.id}))}</div>`;
  let body = base + `<div id="sd-kpi">${sdCalcCards(p)}</div>`;
  if (emp) body += sdPayslips(p);
  else body += sdIndependentCompanies(p);
  if (emp) body += sdLeaveAlloc(p);
  body += sdExtras(p);
  if (sd.canEdit) body += `<p><button type="button" class="danger" data-sd-del-person data-pid="${p.id}">Supprimer ${emp ? 'ce salarié' : 'cet indépendant'}</button></p>`;
  return `<div class="adjcard">${body}</div>`;
}

// Soldes de congés alloués (saisie initiale : Odoo Payroll n'est pas encore utilisé) ; les congés pris se déduisent dans Consigner › Congés
function sdLeaveAlloc(p) {
  const y0 = new Date().getFullYear(), la = p.leave_alloc || {}, types = LV_TYPES.filter(t => t.balance);
  const rows = [y0, y0 + 1].map(y => `<tr><td><b>${y}</b></td>${types.map(t => `<td>${sdIn(`leave:${y}:${t.id}`, (la[y] || {})[t.id], {pid: p.id, sub: 'leave', step: '0.5'})}</td>`).join('')}</tr>`).join('');
  return `<h4 class="sub">Soldes de congés alloués (jours)</h4><div class="tblwrap"><table class="sdtable"><thead><tr><th>Année</th>${types.map(t => `<th>${esc(t.label)}</th>`).join('')}</tr></thead><tbody>${rows}</tbody></table></div><p class="na">Les congés pris et en attente se déduisent automatiquement (Consigner › Congés).</p>`;
}
function sdIndependentCompanies(p) {
  const chips = (p.partners || []).map(x => `<span class="tagchip">${esc(x.name)} ${sd.canEdit ? `<button type="button" class="mini" data-sd-del-partner data-pid="${p.id}" data-id="${x.id}" title="Supprimer" aria-label="Supprimer">✕</button>` : ''}</span>`).join(' ');
  const res = sd.results ? (sd.results.length ? sd.results.map(r => `<div class="sdres"><span>${esc(r.name)} <small class="na">${esc([r.vat, r.city].filter(Boolean).join(' · '))}</small></span> <button type="button" data-sd-add-partner data-pid="${p.id}" data-id="${r.id}" data-name="${esc(r.name)}">Ajouter</button></div>`).join('') : '<small class="na">Aucune société trouvée.</small>') : '';
  const inv = sd.inv[p.id];
  const list = !(p.partners || []).length ? '<p class="na">Rattachez une ou plusieurs sociétés Odoo pour faire remonter les factures de cet indépendant.</p>'
    : !inv ? '<p class="na loading">Chargement des factures…</p>'
    : inv.error ? `<p class="neg">${esc(inv.error)}</p>`
    : inv.list.length ? table(['Date', 'Facture', 'Référence', 'Société', 'HT', 'Honoraires (613)', 'TTC', 'Payée'], inv.list.map(x => `<tr${x.prior ? ' class="na" style="text-decoration:line-through" title="Facture d’une année précédente : non reprise"' : ''}><td>${fmtDate(x.date)}</td><td>${x.prior ? '⚠ ' : ''}${esc(x.number)}${x.refund ? ' <small class="na">(avoir)</small>' : ''}</td><td>${esc(x.ref)}</td><td>${esc(x.partner)}</td><td>${sdEur2(x.untaxed)}</td><td${Math.abs((x.fees || 0) - x.untaxed) > 0.5 ? ' class="adjv" title="Une partie de la facture n’est pas un honoraire (frais avancés…)"' : ''}>${sdEur2(x.fees || 0)}</td><td>${sdEur2(x.total)}</td><td>${x.paid ? '✓' : '–'}</td></tr>`)
        .concat([`<tr class="tot"><td>Total ${SD_YEAR}</td><td></td><td></td><td></td><td>${sdEur2(sdInvOk(inv).reduce((t, x) => t + x.untaxed, 0))}</td><td>${sdEur2(sdFees(inv))}</td><td>${sdEur2(sdInvOk(inv).reduce((t, x) => t + x.total, 0))}</td><td></td></tr>`]), 'prodtable sdtable')
      : `<p class="na">Aucune facture comptabilisée en ${SD_YEAR}.</p>`;
  return `<h4 class="sub">Sociétés et factures</h4><div>${chips || '<small class="na">Aucune société rattachée.</small>'}</div>`
    + (sd.canEdit ? `<div class="sdadd"><input type="text" id="sd-q" placeholder="Rechercher une société Odoo" value="${esc(sd.q)}"> <button type="button" data-sd-search data-pid="${p.id}">Rechercher</button></div>${res}` : '') + list;
}

async function sdLoadInvoices(p) {
  const ids = (p.partners || []).map(x => x.id);
  if (!ids.length) { sd.inv[p.id] = {list: []}; return; }
  try {
    const r = await fetch(`/api/staff/invoices?ids=${ids.join(',')}&year=${SD_YEAR}`, {headers: sdAuth()});
    const j = await r.json();
    sd.inv[p.id] = j.unavailable ? {list: [], error: j.unavailable} : {list: j.invoices || []};
  } catch (e) { sd.inv[p.id] = {list: [], error: 'Factures indisponibles.'}; }
}

// Rapprochement mois par mois fiches de paie / comptabilité. Les écritures de paie sont parfois passées le mois suivant : pour chaque mois on retient,
// parmi le mois et le suivant (non encore utilisé), l'écriture la plus proche de la fiche. Le mois en cours n'est pas comparé.
function sdMatchRows(pay, accM, noShift = false) {
  const cur = new Date().toISOString().slice(0, 7), all = Array.from({length: 12}, (_, i) => `${SD_YEAR}-${String(i + 1).padStart(2, '0')}`), next = m => all[all.indexOf(m) + 1];
  const used = new Set(); let tp = 0, ta = 0;
  const rows = all.filter(m => m < cur).map(m => {
    const mine = pay[m] || 0; let am = m;
    if (mine) { const n = next(m), dn = n && !used.has(n) && accM[n] ? Math.abs(mine - accM[n]) : Infinity, d0 = used.has(m) ? Infinity : Math.abs(mine - (accM[m] || 0));
      if (!noShift && dn <= mine * 0.02 && d0 > mine * 0.02) am = n; }      // décalage seulement si le mois ne colle pas (> 2 %) et que le suivant colle (≤ 2 %)
    else if (used.has(m)) return '';
    const acc = used.has(am) ? 0 : (accM[am] || 0); if (!mine && !acc) return ''; used.add(am); tp += mine; ta += acc;
    const diff = mine - acc;
    return `<tr><td>${m}${am !== m ? ` <small class="na">(écritures de ${am})</small>` : ''}</td><td>${sdEur2(mine)}</td><td>${sdEur2(acc)}</td><td class="${Math.abs(diff) < 1 ? '' : 'neg'}">${sdEur2(diff)}</td></tr>`; }).filter(Boolean);
  return {rows, tp, ta};
}
// Détail des écritures Odoo (comptes de rémunération et gérant) pour les mois qui ne collent pas : pièces, journal, libellé, compte, montant, et ce que les fiches de ce mois contiennent.
function sdEntriesDetail(m, g) {
  const a = sd.acc, ent = (a && a.entries) || [];
  if (!ent.length) return '';
  const cur = new Date().toISOString().slice(0, 7), months = [...new Set(ent.map(e => e.period || e.date.slice(0, 7)))].sort(), byRef = ent.some(e => e.by_ref);
  const badMonths = new Set();
  [m, g].forEach(r => r && r.rows.forEach(row => { const mm = /<td>(\d{4}-\d{2})/.exec(row); const dm = /<td class="neg">/.test(row); if (mm && dm) { badMonths.add(mm[1]); const [y, mo] = mm[1].split('-').map(Number); if (!byRef) badMonths.add(mo === 12 ? `${y + 1}-01` : `${y}-${String(mo + 1).padStart(2, '0')}`); } }));      // le mois et le suivant (les écritures de paie sont souvent passées le mois d'après)
  const slipsOf = (mo, outside) => (sd.doc.people || []).filter(p => p.kind === 'salarie' && (p.in_payroll === false) === outside).flatMap(p => SC.sortedSlips(p).filter(s => s.month === mo).map(s => ({p, s})));
  const block = (mo) => {
    const rows = ent.filter(e => (e.period || e.date.slice(0, 7)) === mo), pay = rows.filter(e => e.kind === 'pay'), dir = rows.filter(e => e.kind === 'director');
    const tbl = list => list.length ? table(['Date comptable', 'Pièce', 'Référence', 'Journal', 'Libellé', 'Compte', 'Montant'], list.map(e => `<tr><td>${esc(e.date)}</td><td>${e.link ? `<a href="${esc(e.link)}" target="_blank" rel="noopener noreferrer">${esc(e.move)}</a>` : esc(e.move)}</td><td>${esc(e.ref || '–')}${e.spread ? ` <small class="na">ventilé sur le trimestre (total ${sdEur2(e.total_amount)})</small>` : ''}</td><td>${esc(e.journal)}</td><td>${esc(e.label)}</td><td>${esc(e.account)}</td><td>${sdEur2(e.amount)}</td></tr>`).concat([`<tr class="tot"><td colspan="6">Total</td><td>${sdEur2(list.reduce((t, e) => t + e.amount, 0))}</td></tr>`]), 'prodtable sdtable') : '<p class="na">Aucune écriture ce mois-là.</p>';
    const sl = slipsOf(mo, false), sd2 = slipsOf(mo, true);
    const slipTbl = l => l.length ? `<p class="na"><b>Fiches saisies pour ${esc(mo)}</b> : ${l.map(({p, s}) => `${esc(p.name)}${SC.kindOf(s) === 'regular' ? '' : ' (' + esc(tx(SD_SLIP_KINDS[SC.kindOf(s)])) + ')'} ${sdEur2((+s.brut || 0) + (s.patronal != null ? +s.patronal : (+s.brut || 0) * (+p.patronal_pct || 0) / 100))}`).join(' · ')}</p>` : `<p class="na">Aucune fiche saisie pour ${esc(mo)}.</p>`;
    return `<details${badMonths.has(mo) ? ' open' : ''}><summary><b>${esc(mo)}</b>${badMonths.has(mo) ? ' <span class="neg">· écart</span>' : ''} <small class="na">${pay.length} écriture(s) de rémunération${dir.length ? ', ' + dir.length + ' du gérant' : ''}</small></summary>
      ${slipTbl(sl.concat(sd2))}${tbl(pay)}${dir.length ? '<p class="na">Gérant (compte 618) :</p>' + tbl(dir) : ''}</details>`;
  };
  return `<details class="sdentries"><summary><b>Détail des écritures Odoo (rémunérations)</b> <small class="na">pour comprendre les écarts : les écritures sont rangées par mois de paie (lu dans la référence de la pièce) et regroupées par pièce et par compte ; les mois en écart s'ouvrent d'eux-mêmes</small></summary>${months.map(block).join('')}</details>`;
}
function sdControl() {
  const a = sd.acc;
  if (!a) return '<p class="na loading">Chargement des données comptables…</p>';
  if (a.unavailable) return `<p class="na">${esc(a.unavailable)}</p>`;
  const byRef = (a.entries || []).some(e => e.by_ref), accPay = byRef ? (a.pay_by_period || {}) : (a.pay_by_month || {});          // mois de paie lu dans la référence des pièces (« Rémunérations 08/26 ») ; à défaut, date comptable + supposition « mois suivant »
  const m = sdMatchRows(SC.payrollByMonth(sd.doc.people), accPay, byRef);
  const tbl = (r, label) => r.rows.length ? table(['Mois', 'Fiches de paie (brut + patronal)', label, 'Écart'], r.rows.concat([`<tr class="tot"><td>Total</td><td>${sdEur2(r.tp)}</td><td>${sdEur2(r.ta)}</td><td>${sdEur2(r.tp - r.ta)}</td></tr>`]), 'prodtable sdtable') : '<p class="na">Aucune donnée à comparer pour ' + SD_YEAR + '.</p>';
  let out = tbl(m, `Comptabilité (comptes ${esc((a.pay_prefixes || []).join(', '))})`);
  const d = a.director, outside = SC.payrollByMonth(sd.doc.people, true);
  let g = null;
  if (d && Object.keys(outside).length) {
    g = sdMatchRows(outside, byRef && d.pay_by_period && Object.keys(d.pay_by_period).length ? d.pay_by_period : (d.pay_by_month || {}), byRef && !!(d.pay_by_period && Object.keys(d.pay_by_period).length)); const soc = Object.values(d.social_by_month || {}).reduce((t, v) => t + v, 0);
    out += `<h4 class="sub">Gérant / administrateur</h4>` + tbl(g, `Comptabilité (comptes ${esc((d.pay_accounts || []).join(', '))})`)
      + `<small class="na">Cotisations sociales de l’administrateur payées par la société (comptes ${esc((d.social_accounts || []).join(', '))}) : ${sdEur2(soc)} depuis le 1er janvier, ajoutées à son coût annualisé (moyenne mensuelle × 12).</small>`;
  }
  return out + sdEntriesDetail(m, g) + `<small class="na">Compare, mois par mois, la rémunération des fiches de paie saisies (salariés) avec les écritures comptables des comptes de rémunération. Le mois en cours n'est pas comparé ; les écritures sont rattachées au mois indiqué par leur référence (« Rémunérations 08/26 »), à défaut au mois de leur date comptable, avec la supposition « mois suivant » (mention « écritures de … »). Les personnes dont la rémunération n'est pas en 620/621 (case décochée dans leur fiche, ex. le gérant) sont comparées à part. Un écart peut venir d'un pécule ou d'une prime comptabilisés autrement, ou d'une fiche manquante. Autres charges de personnel en comptabilité (hors rémunération) : ${sdEur2(Object.values(a.other_by_month || {}).reduce((t, v) => t + v, 0))}.</small>`;
}

function sdDrawSource() {
  const el = document.getElementById('staff-source'); if (!el) return;
  const gate = sdGate(); if (gate) { el.innerHTML = gate; return; }
  const k = sd.tab, list = sdPeople(k);
  if (!list.find(p => p.id === sd.sel[k])) sd.sel[k] = list.length ? list[0].id : null;
  const cur = list.find(p => p.id === sd.sel[k]);
  const params = sd.doc.params;
  el.innerHTML = sdBar() + sdPayPanel()
    + `<div class="tabs"><button type="button" data-sd-tab="salarie" class="${k === 'salarie' ? 'on' : ''}">Salariés</button><button type="button" data-sd-tab="independant" class="${k === 'independant' ? 'on' : ''}">Indépendants</button></div>`
    + (k === 'salarie' ? `<div class="sdparams">${sdField('Facteur d’annualisation', sdIn('annual_factor', params.annual_factor, {pid: '_', sub: 'params', step: '0.01'}), '12 mois + 13e mois + double pécule = 13,92')}${sdField('Jours prestés par an (temps plein)', sdIn('days_per_year', params.days_per_year, {pid: '_', sub: 'params', step: '1'}), 'pour le coût journalier')}</div>` : '')
    + `<div class="tabs sdpeople">${list.map(p => `<button type="button" data-sd-sel="${p.id}" class="${p.id === sd.sel[k] ? 'on' : ''}">${esc(p.name || '(sans nom)')}</button>`).join('')}${sd.canEdit ? `<button type="button" data-sd-add-person="${k}">+ ${k === 'salarie' ? 'Salarié' : 'Indépendant'}</button>` : ''}</div>`
    + (cur ? sdPersonPanel(cur) : `<p class="na">Aucun ${k === 'salarie' ? 'salarié' : 'indépendant'} pour le moment.</p>`)
    + (k === 'salarie' ? `<h4 class="sub">Contrôle avec la comptabilité (${SD_YEAR})</h4><div id="sd-control">${sdControl()}</div>` : '');
  if (k === 'independant' && cur && !sd.inv[cur.id]) sdLoadInvoices(cur).then(sdDrawSource);
  if (k === 'salarie' && !sd.acc) sdLoadAcc();
}

async function sdLoadAcc() {
  if (sd.accLoading) return sd.accLoading;
  sd.accLoading = (async () => {
    try { sd.acc = await (await fetch(`/api/staff/accounting?year=${SD_YEAR}`, {headers: sdAuth()})).json(); } catch { sd.acc = {unavailable: 'Données comptables indisponibles.'}; }
    sd.accLoading = null; sdDraw();                       // coûts du gérant (cotisations en 618001) et tableau de contrôle
  })();
  return sd.accLoading;
}

// Mois de prestation d'une facture : une facture datée des premiers jours du mois (1er au 5) concerne le mois précédent (facture du 01/10 = septembre).
const sdServiceMonth = date => { const d = String(date).slice(0, 10), y = +d.slice(0, 4), m = +d.slice(5, 7), day = +d.slice(8, 10);
  if (day > 5) return d.slice(0, 7); const pm = m === 1 ? 12 : m - 1; return `${m === 1 ? y - 1 : y}-${String(pm).padStart(2, '0')}`; };
// Mois d'activité d'un indépendant (pour la projection sur 1 an) : une facture = un mois de prestation, quelle que soit sa date d'encodage
// (9 factures de même montant au 07/10 = les 9 premiers mois, pas 5 ; 3 factures encodées le même jour = 3 mois de rattrapage).
// Une facture sans honoraires (pas en 613 ou compte « old ») ne couvre aucun mois. Les mois couverts se terminent au mois de prestation de la dernière facture et ne peuvent pas remonter avant janvier. Un avoir ne compte pas.
function sdServiceMonths(inv) {
  const list = sdInvOk(inv).filter(x => !x.refund && (+x.fees || 0) > 0.5);      // seules les factures avec honoraires (613, hors « old ») couvrent un mois
  if (!list.length) return [];
  const last = list.map(x => sdServiceMonth(x.date)).sort().pop(), y = +last.slice(0, 4), m = +last.slice(5, 7);
  const n = Math.min(list.length, y === SD_YEAR ? m : 12);
  return Array.from({length: n}, (_, i) => { const k = m - (n - 1) + i; return `${y}-${String(k).padStart(2, '0')}`; });
}
const sdActiveMonths = (p, inv) => p.active_months > 0 ? +p.active_months : (sdServiceMonths(inv).length || sdMonthsElapsed());
const sdMonthName = m => { try { return new Date(m + '-15').toLocaleDateString(LOCALE(), {month: 'long', year: 'numeric'}); } catch { return m; } };
// Période d'occupation : salarié = du … au … (ou en cours) ; travail ponctuel d'une personne sortie = nombre de jours prestés ; indépendant = mois de prestation.
function sdOccupation(p) {
  if (p.kind === 'independant') {
    const ms = sdServiceMonths(sd.inv[p.id]);
    return ms.length ? `${sdMonthName(ms[0])} → ${sdMonthName(ms[ms.length - 1])} (${ms.length} mois)` : (p.start ? `depuis le ${fmtDate(p.start)}` : '');
  }
  const slips = SC.sortedSlips(p).filter(x => String(x.month).startsWith(String(SD_YEAR))), days = slips.reduce((t, x) => t + (+x.days || 0), 0);
  if (!p.active && days > 0 && days <= 20 && slips.every(x => x.days != null))
    return `${num(days)} jour${days > 1 ? 's' : ''} prestés (${slips.filter(x => x.days > 0).map(x => `${num(x.days)} en ${sdMonthName(x.month).split(' ')[0]}`).join(', ')} ${SD_YEAR})`;
  const to = p.end ? fmtDate(p.end) : p.active ? 'en cours' : slips.length ? 'dernière fiche : ' + sdMonthName(slips[slips.length - 1].month) : '';
  return p.start ? `du ${fmtDate(p.start)} → ${to || '?'}` : to;
}
const sdInvOk = inv => inv ? inv.list.filter(x => !x.prior) : [];      // factures reprises dans l'année (hors facture d'une année précédente encodée tardivement)
const sdFees = inv => sdInvOk(inv).reduce((t, x) => t + (+x.fees || 0), 0);      // honoraires : lignes des comptes 613 (hors frais avancés)
function sdPersonCosts(p) {
  if (p.kind === 'salarie') return SC.employeeCosts(p, sd.doc.params, sdSocial(p));
  return SC.independentCosts(p, sd.doc.params, sdFees(sd.inv[p.id]), sdActiveMonths(p, sd.inv[p.id]));
}
const sdPersonAnnual = p => sdPersonCosts(p).annual;

function sdDrawPeople() {
  const el = document.getElementById('staff-people'); if (!el) return;
  const gate = sdGate(); if (gate) { el.innerHTML = gate; return; }
  if (!sd.acc) sdLoadAcc();
  const people = sd.doc.people.slice().sort((x, y) => (y.active - x.active) || sdByName(x, y));      // actifs d'abord, puis ordre alphabétique du nom ; les personnes sorties ou ponctuelles restent imputables (coût réel)
  people.filter(p => p.kind === 'independant' && !sd.inv[p.id]).forEach(p => sdLoadInvoices(p).then(() => { const t = document.getElementById('sd-alloc-tot'); if (t) t.innerHTML = sdAllocTotals(); }));
  const rows = people.map(p => { const a = p.alloc || {}, used = SD_SHARES.reduce((t, [k]) => t + (+a[k] || 0), 0);
    return `<tr data-row="${p.id}"><td class="prod">${esc(p.name)}<br><small class="na">${p.kind === 'salarie' ? 'Salarié' : 'Indépendant'}${p.function ? ' · ' + esc(p.function) : ''}${p.active ? '' : ' · <b>inactif</b>'}</small><br><small class="na">${esc(sdOccupation(p))}</small></td><td data-annual="${p.id}">${p.active ? eur(sdPersonAnnual(p)) : eur(sdPersonReal(p)) + '<br><small class="na">réel à ce jour</small>'}</td>`
      + SD_SHARES.map(([k]) => `<td>${sdIn('alloc:' + k, a[k], {pid: p.id, sub: 'alloc', step: '1'})}</td>`).join('') + `<td data-pct="${p.id}" class="${used > 100.0001 ? 'neg' : used < 99.9999 ? 'na' : ''}">${num(used)} %</td></tr>`; });
  el.innerHTML = sdBar()
    + (rows.length ? table(['Personne', 'Coût annualisé'].concat(SD_SHARES.map(s => s[1] + ' (%)'), ['Total']), rows, 'prodtable sdtable sdalloc') : '<p class="na">Aucune personne : créez d’abord les salariés et indépendants dans « Données source ».</p>')
    + '<h4 class="sub">Répartition de Shared Services et de Management sur les 4 BU</h4><div id="sd-common">' + sdCommonHtml() + '</div>'
    + '<small class="na">Pour chaque personne de Shared Services ou de Management, indiquez ici comment sa part se répartit sur XC et les 3 BU de CARS (Modern Rally, Historic Rally, Historic Racing). Le total doit faire 100 % ; le solde est « non imputé ». Case vide sur toute la ligne : la part suit la clé générale des frais communs (XC / CARS selon la clé des frais généraux, puis les BU de CARS au prorata du chiffre d’affaires).</small>'
    + '<h4 class="sub">Coût imputé (personnes actives, annualisé)</h4><div id="sd-alloc-tot">' + sdAllocTotals() + '</div>'
    + '<small class="na">Pour chaque personne, indiquez le pourcentage de son coût imputé sur chacune des 4 BU et sur Shared Services (fonctions de support et de management). Le total ne doit pas dépasser 100 % ; ce qui n’est pas imputé apparaît en « non imputé ». Les personnes inactives (sorties, missions ponctuelles) sont listées en dessous des actifs : leur imputation sert au mode « Coût réel à ce jour » des pages XC, CARS, Shared Services et Général.</small>';
}

// Répartition, pour chaque personne de Shared Services ou de Management, de cette part de son coût sur les 4 BU (vide = clé générale des frais communs).
const SD_BU4 = SD_SHARES.slice(0, 4);
function sdCommonHtml() {
  const list = sd.doc.people.filter(p => ((+(p.alloc || {}).SHARED || 0) + (+(p.alloc || {}).MANAGEMENT || 0)) > 0).sort((x, y) => (y.active - x.active) || sdByName(x, y));
  if (!list.length) return '<p class="na">Aucune personne n’est imputée à Shared Services ou à Management.</p>';
  const rows = list.map(p => { const cs = p.common_split || {}, used = SD_BU4.reduce((t, [k]) => t + (+cs[k] || 0), 0), part = (+p.alloc.SHARED || 0) + (+p.alloc.MANAGEMENT || 0), annual = p.active ? sdPersonAnnual(p) : sdPersonReal(p);
    return `<tr><td class="prod">${esc(p.name)}<br><small class="na">${esc(p.function || '')}${p.alloc.MANAGEMENT ? ' · Management ' + num(p.alloc.MANAGEMENT) + ' %' : ''}${p.alloc.SHARED ? ' · Shared Services ' + num(p.alloc.SHARED) + ' %' : ''}</small></td><td>${eur(annual * part / 100)}</td>`
      + SD_BU4.map(([k]) => `<td>${sdIn('split:' + k, cs[k], {pid: p.id, sub: 'split', step: '1'})}</td>`).join('') + `<td data-spct="${p.id}" class="${used > 100.0001 ? 'neg' : used > 0 && used < 99.9999 ? 'neg' : 'na'}">${used ? num(used) + ' %' : 'clé générale'}</td></tr>`; });
  return table(['Personne', 'Part Shared Services + Management'].concat(SD_BU4.map(s => s[1] + ' (%)'), ['Total']), rows, 'prodtable sdtable sdalloc');
}
function sdAllocTotals() {
  const tot = {XC: 0, MODERN_RALLY: 0, HISTORIC_RALLY: 0, HISTORIC_RACING: 0, SHARED: 0, MANAGEMENT: 0, UNALLOCATED: 0}; let all = 0;
  sd.doc.people.filter(p => p.active).forEach(p => { const annual = sdPersonAnnual(p), a = SC.allocate(annual, p.alloc); all += annual; Object.keys(tot).forEach(k => { tot[k] += a[k] || 0; }); });
  return `<div class="kpis">${SD_SHARES.map(([k, l]) => kpi(l, eur(tot[k]), '', all ? pct(tot[k] / all) + ' du coût du personnel' : '')).join('')}${tot.UNALLOCATED > 1 ? kpi('Non imputé', eur(tot.UNALLOCATED), 'neg', 'à répartir') : ''}</div>`;
}

function sdDraw() { sdDrawSource(); sdDrawPeople(); sdDrawView(); }

// ---- Événements ----------------------------------------------------------------------------------------------------
function sdParse(el) {
  if (el.type === 'checkbox') return el.checked;
  if (el.type === 'text' || el.tagName === 'SELECT' || el.type === 'month') return el.value;
  return el.value === '' ? null : sdNum(el.value);
}
document.addEventListener('change', e => {
  const el = e.target;
  if (el.dataset && el.dataset.sdUpload !== undefined && el.files && el.files[0]) { sdUpload(el); return; }
  if (el.dataset && el.dataset.sdImport !== undefined && el.files && el.files[0]) { sdImport(el); return; }
  if (el.dataset && el.dataset.sdPayroll !== undefined && el.files && el.files[0]) { sdPayParse(el); return; }
  if (el.dataset && el.dataset.sdPay !== undefined && sd.pay) { const r = sd.pay.rows[+el.dataset.i], f = el.dataset.sdPay; if (!r) return; if (f === 'inc') r.include = el.checked; else if (f === 'pid') { r.pid = el.value; r.include = !!(r.pid && r.kind); } else if (f === 'kind') { r.kind = el.value; r.include = !!(r.pid && r.kind); } else if (f === 'month') r.month = el.value; sdDrawSource(); return; }
  if (!el.dataset || !el.dataset.f || !sd.doc || !sd.canEdit) return;
  const f = el.dataset.f, pid = el.dataset.pid, sub = el.dataset.sub, v = sdParse(el), i = el.dataset.i != null ? +el.dataset.i : null;
  if (sub === 'params') sd.doc.params[f] = v == null ? sd.doc.params[f] : v;
  else {
    const p = sdPerson(pid); if (!p) return;
    if (sub === 'leave') { const [, y, t] = f.split(':'); p.leave_alloc = p.leave_alloc || {}; p.leave_alloc[y] = p.leave_alloc[y] || {}; if (v == null || v === 0) delete p.leave_alloc[y][t]; else p.leave_alloc[y][t] = Math.max(0, v); if (!Object.keys(p.leave_alloc[y]).length) delete p.leave_alloc[y]; }
    else if (sub === 'alloc') { const k = f.split(':')[1]; if (v == null || v === 0) delete p.alloc[k]; else p.alloc[k] = v; }
    else if (sub === 'split') { const k = f.split(':')[1]; p.common_split = p.common_split || {}; if (v == null || v === 0) delete p.common_split[k]; else p.common_split[k] = Math.min(100, Math.max(0, v)); }
    else if (sub === 'extra') p.extras[i][f] = (f === 'monthly') ? (v || 0) : v;
    else if (sub === 'slip') p.payslips[i][f] = (f === 'brut' || f === 'other') ? (v || 0) : v;
    else if (f === 'start' || f === 'end') { p[f] = el.value || null; sdTouch(); sdDraw(); return; }          // dates (sélecteur maison : le champ caché porte l'ISO)
    else if (f === 'fte' || f === 'hours_week' || f === 'patronal_pct' || f === 'monthly_other') p[f] = v == null ? 0 : v;
    else if (f === 'billable_pct' || f === 'hours_pct') p[f] = v > 0 ? v : 100;
    else if (f === 'factor' || f === 'active_months') p[f] = v > 0 ? v : null;
    else p[f] = (f === 'brut_override') ? v : v;
  }
  sdTouch();
  const k = document.getElementById('sd-kpi'), cur = pid && pid !== '_' ? sdPerson(pid) : null;
  if (k && cur) k.innerHTML = sdCalcCards(cur);
  const ctl = document.getElementById('sd-control'); if (ctl && sd.acc) ctl.innerHTML = sdControl();
  if (sub === 'alloc' && cur) {                       // total des pourcentages, coût imputé
    const used = SD_SHARES.reduce((t, [kk]) => t + (+cur.alloc[kk] || 0), 0), c = document.querySelector(`[data-pct="${pid}"]`);
    if (c) { c.textContent = num(used) + ' %'; c.className = used > 100.0001 ? 'neg' : used < 99.9999 ? 'na' : ''; }
    const t = document.getElementById('sd-alloc-tot'); if (t) t.innerHTML = sdAllocTotals();
    const cm = document.getElementById('sd-common'); if (cm) cm.innerHTML = sdCommonHtml();
  }
  if (sub === 'split' && cur) { const used = SD_BU4.reduce((t, [kk]) => t + (+(cur.common_split || {})[kk] || 0), 0), c = document.querySelector(`[data-spct="${pid}"]`); if (c) { c.textContent = used ? num(used) + ' %' : 'clé générale'; c.className = used > 100.0001 || (used > 0 && used < 99.9999) ? 'neg' : 'na'; } }
  if (f === 'name' || sub === 'params' || f === 'kind') { if (f === 'name') document.querySelectorAll('[data-sd-sel="' + pid + '"]').forEach(b => { b.textContent = v || '(sans nom)'; }); }
});

document.addEventListener('click', async e => {
  const t = e.target.closest('button, a'); if (!t || !sd.doc) return;
  const d = t.dataset, redraw = () => { sdTouch(); sdDraw(); };
  if (d.sdPayApply !== undefined) { sdPayApply(); return; }
  if (d.sdPayCancel !== undefined) { sd.pay = null; sdDrawSource(); return; }
  if (d.sdPayDates !== undefined) { let n = 0; (sd.pay ? sd.pay.rows : []).forEach(r => { const p = r.pid && r.start && sdPerson(r.pid); if (p) { p.start = r.start; n++; } }); sd.pay = null; sdTouch(); sd.msg = `${n} date${n > 1 ? 's' : ''} d’entrée reprise${n > 1 ? 's' : ''} : cliquez sur « Enregistrer » pour les conserver.`; sdDraw(); return; }
  if (d.sdSave !== undefined) { sdSave(); return; }
  if (d.sdReload !== undefined) { sd.dirty = false; sd.msg = ''; await sdLoad(); sd.inv = {}; sd.results = null; sdDraw(); return; }
  if (d.sdView) { sd.view = d.sdView; try { localStorage.setItem('lm_staff_view', sd.view); } catch {} sdDrawView(); return; }
  if (d.sdTab) { sd.tab = d.sdTab; sd.results = null; sdDraw(); return; }
  if (d.sdSel) { sd.sel[sd.tab] = d.sdSel; sd.results = null; sdDraw(); return; }
  if (!sd.canEdit && d.sdOpen === undefined) return;
  if (d.sdAddPerson) { const p = {id: sdId(), name: '', kind: d.sdAddPerson, function: '', active: true, start: null, end: null, fte: 100, hours_week: 38, patronal_pct: 25, brut_override: null, monthly_other: 0, payslips: [], extras: [], partners: [], alloc: {}, note: ''};
    sd.doc.people.push(p); sd.sel[p.kind] = p.id; redraw(); return; }
  if (d.sdDelPerson !== undefined) { const p = sdPerson(d.pid); if (p && confirm(`Supprimer ${p.name || 'cette personne'} et toutes ses données ?`)) { sd.doc.people = sd.doc.people.filter(x => x.id !== d.pid); redraw(); } return; }
  if (d.sdAddSlip !== undefined) { const m = (document.getElementById('sd-newmonth') || {}).value, k = (document.getElementById('sd-newkind') || {}).value || 'regular', p = sdPerson(d.pid);
    if (m && p && !p.payslips.find(s => s.month === m && SC.kindOf(s) === k)) { p.payslips.push({month: m, kind: k, brut: 0, patronal: null, net: null, other: 0, note: '', file: null}); redraw(); } return; }
  if (d.sdDelSlip !== undefined) { sdPerson(d.pid).payslips.splice(+d.i, 1); redraw(); return; }
  if (d.sdAddExtra !== undefined) { sdPerson(d.pid).extras.push({id: sdId(), label: '', kind: 'autre', monthly: 0, note: ''}); redraw(); return; }
  if (d.sdDelExtra !== undefined) { sdPerson(d.pid).extras.splice(+d.i, 1); redraw(); return; }
  if (d.sdSearch !== undefined) { const q = (document.getElementById('sd-q') || {}).value || ''; sd.q = q; if (q.trim().length < 2) return;
    try { const j = await (await fetch('/api/staff/partners?q=' + encodeURIComponent(q.trim()), {headers: sdAuth()})).json(); sd.results = j.partners || []; } catch { sd.results = []; } sdDraw(); return; }
  if (d.sdAddPartner !== undefined) { const p = sdPerson(d.pid); if (!p.partners.find(x => x.id === +d.id)) p.partners.push({id: +d.id, name: d.name}); delete sd.inv[p.id]; sd.results = null; redraw(); return; }
  if (d.sdDelPartner !== undefined) { const p = sdPerson(d.pid); p.partners = p.partners.filter(x => x.id !== +d.id); delete sd.inv[p.id]; redraw(); return; }
  if (d.sdOpen !== undefined) { e.preventDefault();
    try { const r = await fetch(`/api/staff/payslip?person=${encodeURIComponent(d.pid)}&month=${encodeURIComponent(d.month)}&kind=${encodeURIComponent(d.kind || 'regular')}`, {headers: sdAuth()}); if (!r.ok) throw new Error(r.status);
      window.open(URL.createObjectURL(await r.blob()), '_blank', 'noopener'); } catch { alert('Fiche introuvable ou inaccessible.'); } }
});

async function sdUpload(el) {
  const f = el.files[0], p = sdPerson(el.dataset.pid), m = el.dataset.month, kd = el.dataset.kind || 'regular'; if (!p) return;
  if (f.size > 8 * 1024 * 1024) { alert('Fichier trop volumineux (8 Mo maximum).'); return; }
  try {
    const r = await fetch(`/api/staff/payslip?person=${encodeURIComponent(p.id)}&month=${encodeURIComponent(m)}&kind=${encodeURIComponent(kd)}`, {method: 'PUT', headers: {'Content-Type': 'application/pdf', ...sdAuth()}, body: f});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Erreur ' + r.status);
    const slip = p.payslips.find(s => s.month === m && SC.kindOf(s) === kd);
    slip.file = {name: f.name.slice(0, 200), size: j.size, uploaded_at: j.uploaded_at};
    const msg = await sdFillFromPdf(p, slip, f);
    sdTouch(); sd.msg = msg; sdDraw();                  // sdTouch efface le message : on le pose après
  } catch (err) { alert('Échec du dépôt : ' + err.message); }
}
// Le PDF déposé sur une ligne est AUSSI lu (paie du secrétariat) : brut, cotisations et net remplissent la fiche si elle est vide ; une fiche déjà remplie n'est jamais écrasée.
async function sdFillFromPdf(p, slip, f) {
  let j;
  try {
    const r = await fetch('/api/staff/payroll/parse', {method: 'POST', headers: {'Content-Type': 'application/pdf', ...sdAuth()}, body: f});
    if (!r.ok) return 'PDF joint (les montants n’ont pas pu être lus dans ce fichier : saisissez-les).';
    j = await r.json();
  } catch { return 'PDF joint.'; }
  const row = (j.rows || []).find(x => SC.matchPerson([p], x.name) === p);
  if (!row) return 'PDF joint, mais aucune page à ce nom n’a été trouvée : montants non lus.';
  const kd = SC.kindOf(slip);
  if (row.month !== slip.month || (row.kind && row.kind !== kd)) return `PDF joint, mais il est de type « ${tx(SD_SLIP_KINDS[row.kind] || '?')} » pour ${row.month} (la fiche est « ${tx(SD_SLIP_KINDS[kd])} » ${slip.month}) : montants non repris.`;
  const empty = !(+slip.brut) && slip.patronal == null && slip.net == null;
  if (!empty) {
    const same = Math.abs((+slip.brut || 0) - row.brut) < 0.01 && Math.abs((slip.patronal == null ? 0 : +slip.patronal) - row.patronal) < 0.01 && Math.abs((+slip.net || 0) - (row.net || 0)) < 0.01;
    return same ? 'PDF joint : les montants de la fiche concordent avec le PDF.' : `PDF joint, mais la fiche contient déjà d’autres montants : PDF brut ${sdEur2(row.brut)}, cotisations ${sdEur2(row.patronal)}, net ${row.net == null ? '–' : sdEur2(row.net)}. Rien n’a été écrasé.`;
  }
  slip.brut = row.brut; slip.patronal = row.patronal; slip.net = row.net;
  let startMsg = '';
  if (row.start && p.start !== row.start) { startMsg = p.start ? ` Date d’entrée remplacée : ${fmtDate(row.start)} (était ${fmtDate(p.start)}).` : ` Date d’entrée reprise : ${fmtDate(row.start)}.`; p.start = row.start; }
  if (row.non_lss && p.in_payroll !== false) slip.note = `Dont ${sdEur2(row.non_lss)} non soumis à l’ONSS (paie du secrétariat)`;
  return `PDF lu : brut ${sdEur2(row.brut)}, cotisations patronales ${sdEur2(row.patronal)}, net ${row.net == null ? '–' : sdEur2(row.net)} : cliquez sur « Enregistrer » pour les conserver.${startMsg}`;
}

async function sdImport(el) {
  const f = el.files[0]; el.value = '';
  if (sd.dirty && !confirm('Des modifications non enregistrées seront perdues. Continuer ?')) return;
  if (!confirm(`Importer « ${f.name} » ? Les nouvelles personnes sont ajoutées ; pour les personnes déjà présentes, seules les fiches sont fusionnées.`)) return;
  sd.msg = 'Import en cours…'; sdDraw();
  try {
    const r = await fetch('/api/staff/import', {method: 'POST', headers: {'Content-Type': 'application/zip', ...sdAuth()}, body: f});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Erreur ' + r.status);
    sd.dirty = false; await sdLoad(); sd.inv = {};
    sd.msg = `Import terminé : ${sdPlural(j.added.length, 'personne')} ajoutée${j.added.length > 1 ? 's' : ''}, ${sdPlural(j.merged.length, 'personne')} fusionnée${j.merged.length > 1 ? 's' : ''}, ${sdPlural(j.pdfs, 'PDF')} déposé${j.pdfs > 1 ? 's' : ''}.`;
  } catch (err) { sd.msg = 'Échec de l’import : ' + err.message; }
  sdDraw();
}

// ---- Affichage des coûts du personnel (Général, XC, CARS, Shared Services) -------------------------------------------
const SD_VIEWS = {
  general: {title: 'Coûts du personnel : vue générale', scope: null},
  xc: {title: 'Coûts du personnel imputés à XC', scope: ['XC']},
  cars: {title: 'Coûts du personnel imputés à CARS', scope: ['MODERN_RALLY', 'HISTORIC_RALLY', 'HISTORIC_RACING']},
  shared: {title: 'Coûts du personnel des Shared Services', scope: ['SHARED']},
  management: {title: 'Coûts du personnel du Management', scope: ['MANAGEMENT']},
};
function staffViewBlocks(view) {
  return [{static: `<section class="block" data-bid="staff-view-${view}"><div class="block-head"><h3>${esc(SD_VIEWS[view].title)}</h3></div><div class="block-body" id="staff-view" data-view="${view}"><p class="na loading">Chargement…</p></div></section>`}];
}
const sdLabel = k => (SD_SHARES.find(x => x[0] === k) || [k, k])[1];
// Coût réel d'une personne depuis le 1er janvier (sans projection) : fiches saisies ou factures d'honoraires.
function sdPersonReal(p) {
  if (p.kind === 'salarie') { const soc = sd.acc && sd.acc.director && p.in_payroll === false ? Object.values(sd.acc.director.social_by_month || {}).reduce((t, v) => t + v, 0) : 0;
    return SC.employeeRealYtd(p, SD_YEAR, soc).real; }
  return sdPersonCosts(p).realYtd;
}
function sdViewRows(real) {
  // Vue annualisée : coût annuel de la personne (taux) × prorata de présence en SD_YEAR d'après ses dates d'entrée et de sortie ; les personnes sorties y figurent pour leur période.
  return sd.doc.people.map(p => { const c = sdPersonCosts(p), frac = real ? 1 : SC.presence(p, SD_YEAR), annual = real ? sdPersonReal(p) : c.annual * frac; return {p, c, frac, annual, a: SC.allocate(annual, p.alloc)}; }).filter(r => real ? r.annual > 0 : r.frac > 0);
}
function sdDrawView() {
  const el = document.getElementById('staff-view'); if (!el) return;
  const gate = sdGate(); if (gate) { el.innerHTML = gate; return; }
  if (!sd.acc) sdLoadAcc();
  sd.doc.people.filter(p => p.kind === 'independant' && !sd.inv[p.id]).forEach(p => { sd.inv[p.id] = {list: []}; sdLoadInvoices(p).then(sdDrawView); });      // coûts et périodes des indépendants
  const real = sd.view === 'real', L = real ? 'Coût réel à ce jour' : 'Coût annualisé', v = SD_VIEWS[el.dataset.view], rows = sdViewRows(real), total = rows.reduce((t, r) => t + r.annual, 0), sum = (r, ks) => ks.reduce((t, k) => t + (r.a[k] || 0), 0);
  const people = (list, n = rows.length) => `${sdPlural(list.filter(r => r.p.kind === 'salarie').length, 'salarié')} · ${sdPlural(list.filter(r => r.p.kind === 'independant').length, 'indépendant')}`;
  if (!rows.length) { el.innerHTML = '<p class="na">Aucune personne active : renseignez d’abord « Données source » puis « Imputation du personnel ».</p>'; return; }
  const toggle = `<div class="sdbar sdview"><button type="button" data-sd-view="annual" class="${real ? '' : 'primary'}">Coût annualisé (prorata de présence en ${SD_YEAR})</button><button type="button" data-sd-view="real" class="${real ? 'primary' : ''}">Coût réel à ce jour (depuis le 1er janvier)</button></div>`;
  const note = (v.scope ? '<small class="na">Les coûts journalier et horaire sont ceux de la personne entière (base annualisée, hors imputation) ; « ajusté » tient compte du taux facturable et du temps presté.</small> ' : '') + (real ? '<small class="na">Coût réel à ce jour : somme des fiches de paie saisies (primes et pécule compris) et des honoraires facturés depuis le 1er janvier ' + SD_YEAR + ', plus les coûts récurrents et hors salaire des mois travaillés ; sans 13e mois ni pécule provisionnés. Les personnes sorties en cours d’année sont incluses. </small>' : '') + (!real && rows.some(r => r.frac < 0.9999) ? `<small class="na">Prorata de présence en ${SD_YEAR} (dates d’entrée et de sortie de « Données source ») : ${rows.filter(r => r.frac < 0.9999).map(r => `${esc(r.p.name)} ${Math.round(r.frac * 100)} %`).join(' · ')}.</small> ` : '') + '<small class="na">Coût annualisé : voir « Données source » (rémunération × coefficient d’annualisation + coûts récurrents et hors salaire ; indépendants : facturé depuis le 1er janvier ramené sur 12 mois). L’imputation provient de « Imputation du personnel ». Attention : les avantages hors salaire (véhicule, carte essence) peuvent aussi figurer dans les pages Service Vehicles ; ne pas les compter deux fois en cumulant les vues.</small>';
  if (!v.scope) {
    const groups = [['XC', ['XC']], ['CARS', ['MODERN_RALLY', 'HISTORIC_RALLY', 'HISTORIC_RACING']], ['Shared Services', ['SHARED']], ['Management', ['MANAGEMENT']], ['Non imputé', ['UNALLOCATED']]];
    const gt = groups.map(([l, ks]) => [l, rows.reduce((t, r) => t + sum(r, ks), 0)]);
    const acc = sd.acc && !sd.acc.unavailable ? Object.values(sd.acc.pay_by_month || {}).concat(Object.values((sd.acc.director || {}).pay_by_month || {}), Object.values((sd.acc.director || {}).social_by_month || {})).reduce((t, x) => t + x, 0) : null;
    const bu = SD_SHARES.map(([k, l]) => { const amt = rows.reduce((t, r) => t + (r.a[k] || 0), 0), who = rows.filter(r => (r.a[k] || 0) > 0);
      return `<tr><td>${esc(l)}</td><td>${eur(amt)}</td><td>${total ? pct(amt / total) : '–'}</td><td><small class="na">${who.length ? people(who) : '–'}</small></td></tr>`; });
    const un = rows.reduce((t, r) => t + r.a.UNALLOCATED, 0);
    el.innerHTML = toggle + `<div class="kpis">${kpi(L + ' du personnel', eur(total), '', people(rows))}${gt.filter(([l, x]) => l !== 'Non imputé' || x > 1).map(([l, x]) => kpi(l, eur(x), l === 'Non imputé' ? 'neg' : '', total ? pct(x / total) : '')).join('')}${acc != null ? kpi('Réalisé en comptabilité ' + SD_YEAR, eur(acc), '', 'comptes 620/621 + 618000/618001, depuis le 1er janvier') : ''}</div>`
      + '<h4 class="sub">Répartition par BU</h4>' + table(['Entité', L + ' imputé', 'Part', 'Personnes concernées'], bu.concat(un > 1 ? [`<tr><td>Non imputé</td><td class="neg">${eur(un)}</td><td>${pct(un / total)}</td><td><small class="na">à répartir dans « Imputation du personnel »</small></td></tr>`] : []), 'prodtable')
      + '<h4 class="sub">Par personne</h4>' + table(['Personne', 'Type', L, 'XC', 'CARS', 'Shared Services', 'Management', 'Non imputé'], rows.sort((x, y) => sdByName(x.p, y.p)).map(r =>
          `<tr><td class="prod">${esc(r.p.name)}<br><small class="na">${esc(r.p.function || '')}</small><br><small class="na">${esc(sdOccupation(r.p))}</small></td><td>${r.p.kind === 'salarie' ? 'Salarié' : 'Indépendant'}</td><td>${eur(r.annual)}</td><td>${eur(r.a.XC)}</td><td>${eur(sum(r, ['MODERN_RALLY', 'HISTORIC_RALLY', 'HISTORIC_RACING']))}</td><td>${eur(r.a.SHARED)}</td><td>${eur(r.a.MANAGEMENT || 0)}</td><td class="${r.a.UNALLOCATED > 1 ? 'neg' : ''}">${eur(r.a.UNALLOCATED)}</td></tr>`).concat([`<tr class="tot"><td>Total</td><td></td><td>${eur(total)}</td><td>${eur(gt[0][1])}</td><td>${eur(gt[1][1])}</td><td>${eur(gt[2][1])}</td><td>${eur(gt[3][1])}</td><td>${eur(gt[4][1])}</td></tr>`]), 'prodtable') + note;
    return;
  }
  const mine = rows.filter(r => sum(r, v.scope) > 0).sort((x, y) => sdByName(x.p, y.p)), amt = mine.reduce((t, r) => t + sum(r, v.scope), 0);
  const fte = mine.reduce((t, r) => t + v.scope.reduce((u, k) => u + (+r.p.alloc[k] || 0), 0) / 100, 0);
  const multi = v.scope.length > 1, head = ['Personne', 'Type'].concat(multi ? v.scope.map(k => sdLabel(k) + ' (%)') : [], ['Imputé (%)', L + ' imputé', 'Coût journalier', 'Journalier ajusté', 'Coût horaire', 'Horaire ajusté']);
  const body = mine.map(r => { const pc = v.scope.reduce((u, k) => u + (+r.p.alloc[k] || 0), 0);
    return `<tr><td class="prod">${esc(r.p.name)}<br><small class="na">${esc(r.p.function || '')}</small><br><small class="na">${esc(sdOccupation(r.p))}</small></td><td>${r.p.kind === 'salarie' ? 'Salarié' : 'Indépendant'}</td>${multi ? v.scope.map(k => `<td>${num(+r.p.alloc[k] || 0)} %</td>`).join('') : ''}<td>${num(pc)} %</td><td>${eur(sum(r, v.scope))}</td><td>${sdEur2(r.c.daily)}</td><td title="facturable ${num(r.p.billable_pct ?? 100)} % · temps presté ${num(r.p.hours_pct ?? 100)} %">${sdEur2(r.c.dailyAdj)}</td><td>${sdEur2(r.c.hourly)}</td><td title="facturable ${num(r.p.billable_pct ?? 100)} % · temps presté ${num(r.p.hours_pct ?? 100)} %">${sdEur2(r.c.hourlyAdj)}</td></tr>`; });
  const tail = `<tr class="tot"><td>Total</td><td></td>${multi ? v.scope.map(k => `<td>${num(mine.reduce((t, r) => t + (+r.p.alloc[k] || 0) / 100, 0))} ETP</td>`).join('') : ''}<td>${num(fte)} ETP</td><td>${eur(amt)}</td><td></td><td></td><td></td><td></td></tr>`;
  const split = multi ? '<h4 class="sub">Par BU</h4><div class="kpis">' + v.scope.map(k => { const x = rows.reduce((t, r) => t + (r.a[k] || 0), 0); return kpi(sdLabel(k), eur(x), '', amt ? pct(x / amt) + ' de CARS' : ''); }).join('') + '</div>' : '';
  el.innerHTML = toggle + `<div class="kpis">${kpi(L + ' imputé', eur(amt), '', total ? pct(amt / total) + ' du coût du personnel' : '')}${kpi('Équivalents temps plein imputés', num(fte), '', sdPlural(mine.length, 'personne'))}${kpi('Coût moyen par ETP', fte ? eur(amt / fte) : '–')}</div>`
    + split + (mine.length ? table(head, body.concat([tail]), 'prodtable') : '<p class="na">Personne n’est imputé ici pour le moment : voir « Imputation du personnel ».</p>') + note;
}


// ---- Import de la paie du secrétariat social (PDF « LOHNABRECHNUNG », une page par personne) ------------------------------------------------------
// Le serveur lit le PDF (POST /api/staff/payroll/parse) ; l'écran rapproche les noms des fiches, montre un aperçu avec le contrôle de la feuille comptable, puis, à la confirmation,
// remplit brut / cotisations patronales / net des fiches et dépose la page de chaque personne comme PDF de la fiche. Rien n'est enregistré avant « Enregistrer ».
const sdPayB64 = b => Uint8Array.from(atob(b), c => c.charCodeAt(0));
async function sdPayParse(el) {
  const f = el.files[0]; el.value = '';
  sd.msg = 'Lecture de la paie…'; sdDrawSource();
  try {
    const r = await fetch('/api/staff/payroll/parse', {method: 'POST', headers: {'Content-Type': /\.zip$/i.test(f.name) ? 'application/zip' : 'application/pdf', ...sdAuth()}, body: f});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'Erreur ' + r.status);
    const people = (sd.doc.people || []).filter(p => p.kind === 'salarie');
    sd.pay = {...j, rows: j.rows.map(x => { const p = SC.matchPerson(people, x.name); return {...x, pid: p ? p.id : '', kind: x.kind || '', include: !!(p && x.kind && x.month)}; })};
    sd.msg = '';
  } catch (err) { sd.msg = 'Échec de la lecture : ' + err.message; }
  sdDrawSource();
}
function sdPayStatus(r) {
  const p = r.pid && sdPerson(r.pid); if (!p) return ['bad', 'Personne à choisir'];
  if (!r.kind) return ['bad', 'Type à choisir'];
  const s = p.payslips.find(x => x.month === r.month && SC.kindOf(x) === r.kind);
  if (!s) return ['', 'Nouvelle fiche'];
  return Math.abs((+s.brut || 0) - r.brut) < 0.01 && Math.abs(((s.patronal == null ? 0 : +s.patronal)) - r.patronal) < 0.01 && Math.abs((+s.net || 0) - (r.net || 0)) < 0.01 ? ['', 'Déjà saisie, identique'] : ['adj', 'Remplace la fiche existante'];
}
// Date d'entrée imprimée sur la fiche de paie : reprise dans la fiche de la personne si elle est vide ou différente (remplacement signalé).
function sdPayStart(r) {
  if (!r.start) return '';
  const p = r.pid && sdPerson(r.pid);
  if (!p) return ` <small class="na">· entrée ${esc(fmtDate(r.start))}</small>`;
  if (!p.start) return ` <small class="na">· entrée ${esc(fmtDate(r.start))} : sera reprise dans la fiche</small>`;
  if (p.start === r.start) return ` <small class="na">· entrée ${esc(fmtDate(r.start))} ✓</small>`;
  return ` <small class="neg">· entrée ${esc(fmtDate(r.start))} sur la fiche de paie, ${esc(fmtDate(p.start))} dans la fiche : sera remplacée</small>`;
}
function sdPayPanel() {
  const pay = sd.pay; if (!pay) return '';
  const people = sdPeople('salarie');
  const rows = pay.rows.map((r, i) => { const [cls, st] = sdPayStatus(r);
    return `<tr><td><input type="checkbox" data-sd-pay="inc" data-i="${i}"${r.include ? ' checked' : ''}${r.pid && r.kind ? '' : ' disabled'}></td>
      <td><b>${esc(r.name)}</b>${sdPayStart(r)}<br><select class="sdin" data-sd-pay="pid" data-i="${i}"><option value="">— Choisir la personne —</option>${people.map(p => `<option value="${esc(p.id)}"${p.id === r.pid ? ' selected' : ''}>${esc(p.name)}</option>`).join('')}</select></td>
      <td><select class="sdin" data-sd-pay="kind" data-i="${i}"><option value="">— Choisir —</option>${Object.entries(SD_SLIP_KINDS).map(([k, l]) => `<option value="${k}"${k === r.kind ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select><br><input type="month" class="sdin" data-sd-pay="month" data-i="${i}" value="${esc(r.month || '')}"></td>
      <td>${sdEur2(r.brut)}${r.non_lss ? `<br><small class="na">dont ${sdEur2(r.non_lss)} hors ONSS</small>` : ''}</td><td>${sdEur2(r.patronal)}</td><td>${r.net == null ? '–' : sdEur2(r.net)}</td><td><span class="${cls === 'bad' ? 'neg' : cls === 'adj' ? 'na' : ''}">${esc(st)}</span></td></tr>`; });
  // Contrôle : brut + patronal des salariés (hors gérant) face aux comptes 620 / 621 de la feuille comptable du secrétariat ; gérant face au compte 618
  let chk = '';
  if (pay.ledger) {
    const isDir = r => { const p = r.pid && sdPerson(r.pid); return p ? p.in_payroll === false : (!r.patronal && !r.brut_lss && r.non_lss > 0); };
    const sal = pay.rows.filter(r => !isDir(r)).reduce((t, r) => t + r.brut + r.patronal, 0), dir = pay.rows.filter(isDir).reduce((t, r) => t + r.brut + r.patronal, 0);
    const ok = (a, b) => `<span class="${Math.abs(a - b) < 1 ? 'pos' : 'neg'}">${Math.abs(a - b) < 1 ? '✔' : '⚠'}</span>`;
    chk = `<p class="na">Contrôle avec la feuille comptable du secrétariat : salariés (comptes 620 + 621) ${sdEur2(sal)} pour ${sdEur2(pay.ledger['620_621'])} ${ok(sal, pay.ledger['620_621'])}` + (pay.ledger['618'] || dir ? ` · gérant (compte 618) ${sdEur2(dir)} pour ${sdEur2(pay.ledger['618'])} ${ok(dir, pay.ledger['618'])}` : '') + '.</p>';
  }
  const n = pay.rows.filter(r => r.include && r.pid && r.kind && r.month).length;
  return `<section class="block sdpay"><h4 class="sub">Paie du secrétariat : ${esc(pay.file)}</h4>
    <p class="na">Vérifiez les personnes, le type de fiche (salaire, pécule, prime) et le mois, puis appliquez : les montants sont reportés dans les fiches et la page de chaque personne est jointe comme PDF. Brut = brut + part non soumise à l’ONSS ; cotisations patronales = « LSS Arbeitgeber » ; rien n’est enregistré avant « Enregistrer ».</p>
    ${(pay.warnings || []).map(w => `<p class="neg">${esc(w)}</p>`).join('')}
    ${table(['', 'Personne', 'Type et mois', 'Brut', 'Cotisations patronales', 'Net', 'État'], rows, 'prodtable sdtable')}${chk}
    <div class="sdbar"><button type="button" class="primary" data-sd-pay-apply${n ? '' : ' disabled'}>Appliquer (${n})</button>${pay.rows.some(r => r.start && r.pid) ? '<button type="button" data-sd-pay-dates title="Ne reprend que les dates d’entrée imprimées sur les fiches : aucun montant ni PDF n’est touché">Reprendre seulement les dates d’entrée</button>' : ''}<button type="button" data-sd-pay-cancel>Annuler</button>${sd.upload ? '' : '<small class="na">Dépôt de PDF indisponible : bucket de stockage non configuré, seuls les montants sont reportés.</small>'}</div></section>`;
}
async function sdPayApply() {
  const pay = sd.pay; if (!pay) return;
  let n = 0, files = 0, fails = 0;
  for (const r of pay.rows.filter(x => x.include && x.pid && x.kind && x.month)) {
    const p = sdPerson(r.pid); if (!p) continue;
    let s = p.payslips.find(x => x.month === r.month && SC.kindOf(x) === r.kind);
    if (!s) { s = {month: r.month, kind: r.kind, brut: 0, patronal: null, net: null, other: 0, note: '', file: null}; p.payslips.push(s); }
    s.brut = r.brut; s.patronal = r.patronal; s.net = r.net;
    if (r.start) p.start = r.start;
    if (r.non_lss && p.in_payroll !== false) s.note = `Dont ${sdEur2(r.non_lss)} non soumis à l’ONSS (paie du secrétariat)`;
    n++;
    if (sd.upload && r.pdf) {
      try {
        const u = await fetch(`/api/staff/payslip?person=${encodeURIComponent(p.id)}&month=${encodeURIComponent(r.month)}&kind=${encodeURIComponent(r.kind)}`, {method: 'PUT', headers: {'Content-Type': 'application/pdf', ...sdAuth()}, body: new Blob([sdPayB64(r.pdf)], {type: 'application/pdf'})});
        const j = await u.json().catch(() => ({}));
        if (!u.ok) throw new Error(j.detail || u.status);
        s.file = {name: `${r.name} ${r.month}${r.kind === 'regular' ? '' : '-' + r.kind}.pdf`.slice(0, 200), size: j.size, uploaded_at: j.uploaded_at}; files++;
      } catch { fails++; }
    }
  }
  sd.pay = null; sdTouch();
  sd.msg = `${n} fiche(s) remplie(s)${files ? ', ' + files + ' PDF joint(s)' : ''}${fails ? ', ' + fails + ' PDF en échec' : ''} : cliquez sur « Enregistrer » pour les conserver.`;
  sdDraw();
}
