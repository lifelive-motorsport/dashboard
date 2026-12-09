// Gérer › Contrôles Odoo (Super User ou catégorie autorisée) : anomalies de saisie relevées chaque nuit dans Odoo (compte comptable, axe BU et véhicule qui ne désignent pas la même BU).
// Données : /api/admin/controls ; « Relancer le contrôle » = /api/admin/controls/run. Un récapitulatif part chaque semaine par e-mail.
const ct = {rows: null, day: '', hour: null, rules: {}, since: '', recipients: [], rule: '', msg: null, ok: false, loading: false};
function controlsBlocks() { return [{static: '<section class="block" data-bid="ct"><div id="ct-view"><p class="na loading">Chargement…</p></div></section>'}]; }

async function ctLoad() {
  const q = new URLSearchParams((location.hash.split('?')[1] || '')).get('rule'); if (q) ct.rule = q;          // lien du récapitulatif hebdomadaire : ouvre la catégorie
  ct.loading = true; ctDraw();
  try { const j = await rsCall('/api/admin/controls'); ct.rows = j.findings; ct.rules = j.rules; ct.since = j.since; ct.recipients = j.recipients; ct.day = j.report_day; ct.hour = j.report_hour; }
  catch (e) { ct.msg = e.message; ct.ok = false; ct.rows = ct.rows || []; }
  ct.loading = false; ctDraw();
}
async function ctRun() {
  ct.loading = true; ct.msg = null; ctDraw();
  try { const r = await rsCall('/api/admin/controls/run', {method: 'POST', body: '{}'}); ct.msg = `${tx('Contrôle terminé')} : ${r.open} ${tx('anomalie(s) ouverte(s)')}, ${r.new} ${tx('nouvelle(s)')}, ${r.resolved} ${tx('corrigée(s)')}.` + ((r.errors || []).length ? ` ⚠ ${tx('Contrôle en échec')} : ${r.errors.join(' | ')}` : ''); ct.ok = !(r.errors || []).length; await ctLoad(); return; }
  catch (e) { ct.msg = e.message; ct.ok = false; }
  ct.loading = false; ctDraw();
}
function ctDraw() {
  const el = document.getElementById('ct-view'); if (!el) return;
  if (ct.rows == null) { el.innerHTML = '<p class="na loading">Chargement…</p>'; return; }
  const rows = ct.rows.filter(r => !ct.rule || r.rule === ct.rule);
  const bar = `<div class="sdbar"><select class="sdin" id="ct-rule"><option value="">${esc(tx('Toutes les anomalies'))}</option>${Object.entries(ct.rules).map(([k, l]) => `<option value="${esc(k)}"${ct.rule === k ? ' selected' : ''}>${esc(tx(l))}</option>`).join('')}</select>
    <button type="button" class="primary" data-ct="run"${ct.loading ? ' disabled' : ''}>${esc(tx('Relancer le contrôle'))}</button>${ct.loading ? '<small class="na loading">Chargement…</small>' : ''}</div>`;
  const msg = ct.msg ? `<p class="${ct.ok ? 'na' : 'neg'}">${esc(ct.msg)}</p>` : '';
  const cell = r => `<tr><td>${esc(fmtDate(r.date))}</td><td>${r.link ? `<a href="${esc(r.link)}" target="_blank" rel="noopener noreferrer">${esc(r.move)}</a>` : esc(r.move)}</td><td>${esc(r.partner)}</td>
    <td>${esc(tx(ct.rules[r.rule] || r.rule))}<br><small class="na">${esc(r.detail)}</small></td><td>${eur(r.amount)}</td><td><small class="na">${esc(tx('Vu depuis le'))} ${esc(fmtDate((r.first_seen || '').slice(0, 10)))}</small></td></tr>`;
  const body = rows.length ? table(['Date', 'Pièce', 'Tiers', 'Anomalie', 'Montant', ''], rows.map(cell)) : `<p class="na">${esc(tx('Aucune anomalie ouverte.'))}</p>`;
  el.innerHTML = `<p class="na">${esc(tx('Contrôle de la saisie dans Odoo (lecture seule) : chaque nuit, les factures (clients et fournisseurs) et les lignes analytiques depuis le'))} ${esc(fmtDate(ct.since))} ${esc(tx('sont contrôlées : cohérence compte comptable / axe BU / véhicule, comptes OLD ou inhabituels, TVA, totaux. Une anomalie corrigée dans Odoo disparaît seule. Récapitulatif hebdomadaire par e-mail à :'))} ${esc(ct.recipients.join(', ') || '—')}. ${esc(tx('Envoi :'))} ${esc(tx(ct.day || 'jeudi'))} ${esc(tx('à'))} ${String(ct.hour == null ? 8 : ct.hour).padStart(2, '0')} h.</p>${bar}${msg}${body}`;
  if (typeof i18nNode === 'function' && LANG === 'en') i18nNode(el);
}
document.addEventListener('change', e => { if (e.target.id === 'ct-rule') { ct.rule = e.target.value; ctDraw(); } });
document.addEventListener('click', e => { const b = e.target.closest && e.target.closest('[data-ct="run"]'); if (b) ctRun(); });
