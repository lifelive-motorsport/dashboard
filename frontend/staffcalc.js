// Calculs des coûts du personnel (fonctions pures, testées avec node). Montants en euros.
// Coût société annualisé d'un salarié = (brut mensuel + cotisations patronales) × facteur d'annualisation (13,92 : 12 mois + 13e mois + double pécule)
//   + autres coûts société récurrents × 12 (+ cotisations sociales d'un gérant payées via la comptabilité, `socialMonthly`) + coûts « hors salaire » (véhicule, carte essence, téléphone…) × 12.
const SC = (() => {
  // Types de fiche : salaire du mois (`regular`, par défaut), pécule de vacances (`vacation`), prime de fin d'année (`bonus`) ; plusieurs fiches possibles dans un même mois (une par type).
  const KIND_ORDER = {regular: 0, vacation: 1, bonus: 2}, kindOf = s => s.kind || 'regular';
  const sortedSlips = p => (p.payslips || []).slice().sort((a, b) => (a.month < b.month ? -1 : a.month > b.month ? 1 : (KIND_ORDER[kindOf(a)] || 0) - (KIND_ORDER[kindOf(b)] || 0)));
  const lastSlip = p => { const s = sortedSlips(p).filter(x => kindOf(x) === 'regular'); return s.length ? s[s.length - 1] : null; };      // le brut de référence vient du dernier SALAIRE : un pécule ou une prime ne le gonfle pas
  const extrasMonthly = p => (p.extras || []).reduce((t, e) => t + (+e.monthly || 0), 0);
  const slipPatronal = (p, s) => (s.patronal != null ? +s.patronal : (+s.brut || 0) * (+p.patronal_pct || 0) / 100);

  function finish(annual, p, params) {
    const days = (+params.days_per_year || 220) * (+p.fte || 100) / 100, hoursDay = (+p.hours_week || 38) / 5;
    const daily = days ? annual / days : 0, hourly = days && hoursDay ? annual / days / hoursDay : 0;
    // Coût ajusté : le coût de base divisé par (taux facturable × temps presté / horaire de base). Ex. 50 % facturable et 120 % de temps presté : × 1 / (0,5 × 1,2).
    const adj = ((+p.billable_pct || 100) / 100) * ((+p.hours_pct || 100) / 100);
    return {annual, monthly: annual / 12, daily, hourly, adjFactor: adj, dailyAdj: daily / adj, hourlyAdj: hourly / adj};
  }

  // Référence d'un salarié = MOYENNE des fiches de SALAIRE de l'année en cours (brut, et cotisations patronales de chaque fiche : réelles, à défaut estimées au taux de la personne) ;
  // en début d'année, tant qu'aucune fiche de l'année n'existe : la dernière fiche de salaire. Jamais de saisie à la main (sauf brut provisoire d'un nouvel engagé sans aucune fiche).
  function refInfo(p, year) {
    const regs = sortedSlips(p).filter(s => kindOf(s) === 'regular'), yr = String(year == null ? new Date().getFullYear() : year);
    const inYear = regs.filter(s => String(s.month).startsWith(yr)), pool = inYear.length ? inYear : (regs.length ? [regs[regs.length - 1]] : []);
    // Mois d'entrée et de sortie INCOMPLETS (entrée après le 1er, sortie avant le dernier jour du mois) : exclus de la moyenne, sauf s'il n'y a rien d'autre.
    const monthOf = d => String(d).slice(0, 7), dayOf = d => +String(d).slice(8, 10), lastDay = d => new Date(+String(d).slice(0, 4), +String(d).slice(5, 7), 0).getDate();
    const partial = new Set();
    if (p.start && dayOf(p.start) > 1) partial.add(monthOf(p.start));
    if (p.end && dayOf(p.end) < lastDay(p.end)) partial.add(monthOf(p.end));
    const full = pool.filter(s => !partial.has(s.month)), slips = full.length ? full : pool, excluded = full.length ? pool.filter(s => partial.has(s.month)).map(s => s.month) : [];
    const avg = f => slips.reduce((t, s) => t + f(s), 0) / slips.length;
    return {slips, excluded, n: slips.length, from: slips.length ? slips[0].month : null, to: slips.length ? slips[slips.length - 1].month : null, estimated: slips.filter(s => s.patronal == null).length,
      brut: slips.length ? avg(s => +s.brut || 0) : null, patronal: slips.length ? avg(s => slipPatronal(p, s)) : null};
  }

  function employeeCosts(p, params, socialMonthly = 0, year) {
    const ref = refInfo(p, year), brut = ref.n ? ref.brut : (p.brut_override != null ? +p.brut_override : 0);
    const patronal = ref.n ? ref.patronal : brut * (+p.patronal_pct || 0) / 100, last = ref.n ? ref.slips[ref.slips.length - 1] : null;
    const remunMonthly = brut + patronal, factor = (p.factor != null ? +p.factor : +params.annual_factor) || 13.92, remunAnnual = remunMonthly * factor;
    const recurringAnnual = ((+p.monthly_other || 0) + (+socialMonthly || 0)) * 12, extrasAnnual = extrasMonthly(p) * 12;
    return {brut, patronal, refMonth: last ? last.month : null, ref, provisional: !ref.n, factor, remunMonthly, remunAnnual, recurringAnnual, extrasAnnual, ...finish(remunAnnual + recurringAnnual + extrasAnnual, p, params)};
  }

  // Coût réel d'un salarié depuis le 1er janvier de `year` : somme des fiches (brut + patronal réel ou estimé, primes et pécule compris)
  // + autres coûts récurrents et hors salaire pour chaque mois ayant une fiche + cotisations sociales déjà payées (gérant, `socialYtd`). Aucune projection.
  function employeeRealYtd(p, year, socialYtd = 0) {
    const slips = (p.payslips || []).filter(s => String(s.month).startsWith(String(year)));
    const pay = slips.reduce((t, s) => t + (+s.brut || 0) + slipPatronal(p, s), 0), months = new Set(slips.filter(s => kindOf(s) === 'regular').map(s => s.month)).size;      // les coûts récurrents se comptent par mois de salaire, pas par fiche
    return {real: pay + ((+p.monthly_other || 0) + extrasMonthly(p)) * months + (+socialYtd || 0), months};
  }

  // Indépendant : honoraires facturés depuis le début de l'année ÷ mois d'activité = moyenne mensuelle ; projeté sur 1 an × 12 ; + coûts « hors facture » × 12.
  // « Réel » = ce qui a été réellement facturé à ce jour (+ hors facture × mois d'activité), sans projection.
  function independentCosts(p, params, invoicedYtd, monthsActive) {
    const avg = monthsActive > 0 ? invoicedYtd / monthsActive : 0, invoicedAnnual = avg * 12, extrasAnnual = extrasMonthly(p) * 12;
    return {invoicedYtd, monthsActive, invoicedMonthlyAvg: avg, invoicedAnnual, extrasAnnual, realYtd: invoicedYtd + extrasMonthly(p) * (monthsActive || 0), ...finish(invoicedAnnual + extrasAnnual, p, params)};
  }

  // Imputation : coût annuel × % par entité ; le reste (jusqu'à 100 %) est « non imputé ».
  function allocate(annual, alloc) {
    const keys = ['XC', 'MODERN_RALLY', 'HISTORIC_RALLY', 'HISTORIC_RACING', 'SHARED', 'MANAGEMENT'], out = {};
    let used = 0;
    keys.forEach(k => { const v = +((alloc || {})[k]) || 0; out[k] = annual * v / 100; used += v; });
    out.UNALLOCATED = annual * Math.max(0, 100 - used) / 100; out.pct = used;
    return out;
  }

  // Contrôle comptable : par mois, coût « rémunération » des fiches de paie (brut + patronal) face aux comptes 620/621 ; seuls les salariés comptent, hors ceux dont la rémunération n'est pas en 620/621 (gérant).
  function payrollByMonth(people, outside = false) {
    const m = {};
    people.filter(p => p.kind === 'salarie' && (p.in_payroll === false) === !!outside).forEach(p => (p.payslips || []).forEach(s => { m[s.month] = (m[s.month] || 0) + (+s.brut || 0) + slipPatronal(p, s); }));
    return m;
  }

  // Rapprochement d'un nom du PDF de paie (« DUPONT MARIE ANNE », nom puis prénoms, majuscules) avec les fiches (« Marie Dupont ») : tous les mots du nom de la fiche figurent dans le nom du PDF.
  const nameTokens = n => String(n || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
  function matchPerson(people, pdfName) {
    const t = new Set(nameTokens(pdfName)); let best = null, bestN = 0;
    (people || []).forEach(p => { const pt = nameTokens(p.name); if (pt.length && pt.every(x => t.has(x)) && pt.length > bestN) { best = p; bestN = pt.length; } });
    return best;
  }

  // Fraction de l'année `year` pendant laquelle la personne est (ou était) présente, d'après ses dates d'entrée / de sortie (jours calendaires) : 1 = année complète.
  // Inactive sans date de sortie : jusqu'à la fin du mois de sa dernière fiche de salaire de l'année (aucune fiche : 0). Sert à la vue « Coût annualisé » (prorata de présence).
  function presence(p, year) {
    const y = +year, ys = Date.UTC(y, 0, 1), ye = Date.UTC(y, 11, 31), t = d => { const [a, b, c] = String(d).slice(0, 10).split('-').map(Number); return Date.UTC(a, b - 1, c); };
    let a = ys, b = ye;
    if (p.start) a = Math.max(a, t(p.start));
    if (p.end) b = Math.min(b, t(p.end));
    else if (p.active === false) {
      const regs = sortedSlips(p).filter(x => kindOf(x) === 'regular' && String(x.month).startsWith(String(y)));
      if (!regs.length) return 0;
      const [yy, mm] = regs[regs.length - 1].month.split('-').map(Number); b = Math.min(b, Date.UTC(yy, mm, 0));
    }
    if (b < a) return 0;
    return Math.min(1, ((b - a) / 864e5 + 1) / ((ye - ys) / 864e5 + 1));
  }

  return {presence, refInfo, matchPerson, kindOf, employeeCosts, employeeRealYtd, independentCosts, allocate, payrollByMonth, lastSlip, sortedSlips, extrasMonthly};
})();
if (typeof module !== 'undefined') module.exports = SC;
