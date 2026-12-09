"""Contrôle de la saisie comptable dans Odoo : cohérence compte comptable / axe BU / véhicule des lignes analytiques.

Lecture seule dans Odoo. Un passage quotidien (minuit) relève les anomalies depuis le 1er janvier dans la collection `control_findings` (première vue, dernière vue,
statut ouvert / corrigé : une anomalie corrigée dans Odoo passe seule à « corrigée »), un récapitulatif hebdomadaire part par e-mail aux Super Users (ou CONTROL_RECIPIENTS)."""
from __future__ import annotations

import logging
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone

from . import bu as bumod
from . import settings

log = logging.getLogger("logbook")

RULES = {
    "account_bu": "Le compte comptable et l'axe BU ne désignent pas la même BU",
    "vehicle_bu": "Le véhicule est d'une autre BU que la ligne (compte ou axe BU)",
    "missing_bu": "Aucune BU analytique sur la ligne",
    "missing_analytic": "Ligne de facture sans aucune imputation analytique",
    "old_account": "Compte comptable « OLD » utilisé",
    "unusual_class": "Compte d'une classe inhabituelle pour ce type de facture",
    "unusual_partner": "Compte inhabituel pour ce tiers",
    "vat_mixed": "Taux de TVA positifs différents sur le même compte de la même facture",
    "vat_scope": "TVA « services » sur une marchandise (ou l'inverse)",
    "vat_country": "TVA d'un pays qui ne correspond ni à l'émetteur ni au destinataire",
    "total_mismatch": "Totaux de la facture qui ne correspondent pas",
}
ANALYTIC_RULES = {"account_bu", "vehicle_bu", "missing_bu"}
_VAT_FREE_PARTNER = re.compile(settings.CONTROL_VAT_FREE_PARTNERS, re.I) if settings.CONTROL_VAT_FREE_PARTNERS else re.compile(r"(?!x)x")
_FREE_JOURNAL = re.compile(settings.CONTROL_FREE_JOURNALS, re.I) if settings.CONTROL_FREE_JOURNALS else re.compile(r"(?!x)x")
_SERVICEISH = re.compile(settings.CONTROL_SERVICE_WORDS, re.I) if settings.CONTROL_SERVICE_WORDS else re.compile(r"(?!x)x")      # produits de service même s'ils sont typés « marchandise » dans Odoo
EU = {"AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE"}
REAL_BU = {"XC", "MODERN_RALLY", "HISTORIC_RALLY", "HISTORIC_RACING"}
_AXIS = {"xc": "XC", "modern rally": "MODERN_RALLY", "historic rally": "HISTORIC_RALLY", "historic racing": "HISTORIC_RACING"}


def _plain(s: str) -> str:
    return re.sub(r"\s+", " ", "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn")).strip().lower()


def axis_bu(name: str | None) -> str | None:
    """BU d'un compte de l'axe BU (« XC », « Modern Rally »…) ; « OLD … » = 'OLD', « Others » = 'OTHERS', inconnu = None."""
    n = _plain(name or "")
    if re.match(r"^old\b", n):
        return "OLD"
    if n == "xc" or n.startswith("xc "):
        return "XC"
    if n in ("others", "other", "autres"):
        return "OTHERS"
    return _AXIS.get(n)


def vehicle_bu(name: str | None) -> str | None:
    """BU d'un véhicule d'après le préfixe de son compte analytique : « [Modern Rally] Porsche 992 Rally GT3 »."""
    m = re.match(r"^\s*\[([^\]]+)\]", name or "")
    b = axis_bu(m.group(1)) if m else None
    return b if b in REAL_BU else None


def _names(l: dict, many: str, one: str) -> list[str]:
    return list(l.get(many) or ([l[one]] if l.get(one) else []))


def check_line(l: dict) -> list[dict]:
    """Anomalies d'une ligne de pièce normalisée {code, account_name, bu_axes: [noms], vehicles: [noms], cols…} : [{rule, detail}].
    `bu_axes` / `vehicles` regroupent TOUTES les lignes analytiques de la ligne de pièce (Odoo en crée plusieurs quand la répartition l'exige)."""
    c = bumod.classify(l.get("code") or "", l.get("account_name") or "")
    if not c:
        return []                                             # hors marge brute (602 / 603 / 604 / 700) ou ancien compte « old »
    acct = c.bu if c.bu in REAL_BU else None                  # « CARS Others » : charges communes, réparties sur plusieurs BU
    names = _names(l, "bu_axes", "bu_axis")
    axes = {axis_bu(n) for n in names} - {None}
    if "OLD" in axes:
        return []
    axis_real = axes & REAL_BU
    lab = lambda ks: " / ".join(bumod.BU_LABELS[k] for k in sorted(ks))
    out = []
    if not names:
        cols = l.get("cols") or ""
        out.append({"rule": "missing_bu", "detail": f"Compte {l['code']} {l.get('account_name', '')} sans compte sur l'axe BU" + (f" (axes renseignés : {cols})" if cols else " (aucun axe analytique renseigné)")})
    elif acct and axis_real and acct not in axis_real:
        out.append({"rule": "account_bu", "detail": f"Compte {l['code']} = {bumod.BU_LABELS[acct]} mais axe BU = {lab(axis_real)}"})
    for v in _names(l, "vehicles", "vehicle"):
        veh = vehicle_bu(v)
        if not veh:
            continue
        bad = []
        if axis_real and veh not in axis_real:
            bad.append(f"l'axe BU = {lab(axis_real)}")
        if acct and acct != veh:
            bad.append(f"le compte comptable = {bumod.BU_LABELS[acct]}")
        if bad:
            out.append({"rule": "vehicle_bu", "detail": f"Véhicule « {v} » ({bumod.BU_LABELS[veh]}) mais " + " et ".join(bad)})
            break
    return out


def group_lines(lines: list[dict]) -> list[dict]:
    """Regroupe les lignes analytiques d'une même ligne de pièce (`ml`) : montant cumulé, BU et véhicules de toutes les lignes."""
    out: dict = {}
    for l in lines:
        k = l.get("ml") or f"a{l['id']}"
        g = out.get(k)
        if g is None:
            g = out[k] = {**l, "id": k, "bu_axes": [], "vehicles": [], "amount": 0.0, "cols": ""}
        g["amount"] += float(l.get("amount") or 0.0)
        for n in _names(l, "bu_axes", "bu_axis"):
            if n not in g["bu_axes"]:
                g["bu_axes"].append(n)
        for n in _names(l, "vehicles", "vehicle"):
            if n not in g["vehicles"]:
                g["vehicles"].append(n)
        for c in (l.get("cols") or "").split("; "):
            if c and c not in g["cols"]:
                g["cols"] = f"{g['cols']}; {c}" if g["cols"] else c
    return list(out.values())


def find_issues(lines: list[dict]) -> list[dict]:
    out = []
    for l in group_lines(lines):
        for i in check_line(l):
            out.append({"id": f"{l['id']}:{i['rule']}", "rule": i["rule"], "detail": i["detail"], "line_id": l["id"], "move_id": l.get("move_id"), "move": l.get("move", ""),
                        "move_type": l.get("move_type", ""), "partner": l.get("partner", ""), "date": l["date"], "amount": round(abs(l["amount"]), 2),
                        "account": f"{l.get('code', '')} {l.get('account_name', '')}".strip(), "bu_axis": " / ".join(l["bu_axes"]), "vehicle": " / ".join(l["vehicles"])})
    return out


# ---- Contrôles des factures (fournisseurs et clients, notes de crédit comprises) ---------------------------------------------------------------

def _issue(m: dict, rule: str, detail: str, line: dict | None = None) -> dict:
    lid = line["id"] if line else 0
    return {"id": f"m{m['id']}:{rule}:{lid}", "rule": rule, "detail": detail, "line_id": lid, "move_id": m["id"], "move": m.get("name", ""), "move_type": m.get("type", ""),
            "partner": m.get("partner", ""), "date": m["date"], "amount": round(abs(float(m.get("total") or 0.0)), 2),
            "account": f"{line['code']} {line['account']}".strip() if line else "", "bu_axis": "", "vehicle": ""}


def _rate(tax_ids: list[int], taxes: dict) -> float | None:
    """Taux total (en %) des taxes en pourcentage d'une ligne ; None s'il n'y a aucune taxe."""
    ts = [taxes[t] for t in tax_ids if t in taxes]
    return sum(t["rate"] for t in ts if t.get("pct", True)) if ts else None


def _family(code: str) -> tuple[str, str]:
    """(classe, suffixe BU / ligne d'activité) d'un compte à 6 chiffres : 602040 et 603040 sont de la même famille (frais et sous-traitance de la même BU) ; sinon le code entier."""
    return (code[:1], code[-3:]) if len(code) == 6 else (code, "")


def check_invoice(m: dict, taxes: dict, history: dict, company_country: str | None) -> list[dict]:
    """Anomalies d'une facture normalisée {id, name, type, date, partner, partner_id, partner_country, partner_vat, untaxed, tax, total, typed_total, lines: [...]}."""
    out = []
    out_inv = m["type"].startswith("out_")
    lines = [l for l in m["lines"]]
    # 1. comptes « OLD », classe de compte, compte inhabituel pour le tiers
    hist = history.get(m.get("partner_id"), {})
    htot = sum(hist.values())
    top = max(hist, key=hist.get) if hist else None
    for l in lines:
        if bumod.is_old(l["account"]):
            out.append(_issue(m, "old_account", f"Compte {l['code']} {l['account']} : ancien compte, à ne plus utiliser", l))
            continue
        if l.get("analytic") is False and abs(l.get("subtotal") or 0.0) > 0.004:
            out.append(_issue(m, "missing_analytic", f"Compte {l['code']} {l['account']} ({l.get('subtotal', 0.0):.2f} €) sans aucune imputation analytique (BU, centre de coût…)", l))
        allowed = {"7"} if out_inv else {"2", "3", "6"}
        if _FREE_JOURNAL.search(m.get("journal") or ""):
            pass                                                     # journaux de frais généraux, d'investissements… : toutes les classes de compte sont normales
        elif l["code"][:1] and l["code"][:1] not in allowed:
            out.append(_issue(m, "unusual_class", f"Compte {l['code']} {l['account']} sur une facture {'client' if out_inv else 'fournisseur'} (classes attendues : {', '.join(sorted(allowed))})", l))
        elif not out_inv and top and htot >= 5 and hist[top] / htot >= 0.8 and _family(l["code"]) != _family(top) and len(l["code"]) == len(top) and hist.get(l["code"], 0) <= 1:
            # factures FOURNISSEURS seulement (un client achète des produits de plusieurs lignes d'activité) et codes de même longueur (plan comptable actuel)
            out.append(_issue(m, "unusual_partner", f"Compte {l['code']} {l['account']} ; ce tiers est habituellement sur {top} ({hist[top]} fois sur {htot})", l))
    # 2. TVA : taux différents, nature du produit, pays
    billed = [l for l in lines if abs(l.get("subtotal") or 0.0) > 0.004]
    by_scope: dict = {}
    for l in billed:
        if (l.get("subtotal") or 0.0) < 0:
            continue                    # réduction, remise, acompte déduit : ligne négative, suit son propre taux (hors contrôle « taux différents »)
        sc = next((taxes[t].get("scope") for t in l["tax_ids"] if t in taxes and taxes[t].get("scope")), None)
        r = _rate(l["tax_ids"], taxes)
        if not r:
            continue                    # 0 % ou sans TVA : exonération (art. 28 du code TVA…), autoliquidation, frais : ne se compare pas aux taux positifs
        by_scope.setdefault((sc, l.get("code")), {}).setdefault(r, []).append(l)
    multi_country = _VAT_FREE_PARTNER.search(m.get("partner") or "")      # émetteurs de cartes carburant (DKV…) : la TVA suit le pays du plein, donc taux et pays de taxe multiples sont normaux
    for (sc, _code), rates in by_scope.items():
        if multi_country:
            break
        tc = {taxes[t].get("country") for ls in rates.values() for l in ls for t in l["tax_ids"] if t in taxes} - {None}
        if len(tc) > 1:
            continue                      # taxes de plusieurs pays sur le même compte : TVA du pays de la dépense, normal      # les taux ne se comparent qu'entre lignes de même nature ET de même compte : eau à 6 % et papier à 21 % (comptes différents), marchandises M et services S sont normaux
        if len(rates) > 1:
            txt = " · ".join(f"{'sans TVA' if r is None else f'{r:g} %'} ({len(ls)} ligne{'s' if len(ls) > 1 else ''})" for r, ls in sorted(rates.items(), key=lambda kv: (kv[0] is None, kv[0] or 0)))
            out.append(_issue(m, "vat_mixed", f"Taux différents sur des lignes du même compte {_code}{'' if sc is None else ' (' + ('services' if sc == 'service' else 'marchandises') + ')'} : {txt}"))
            break
    for l in billed:
        for tid in l["tax_ids"]:
            t = taxes.get(tid)
            # seul sens contrôlé : une marchandise STOCKÉE facturée avec une taxe « services » ; l'inverse (produit typé « service », comme « Various (XC Parts) », avec une taxe marchandises) est trop souvent une fiche produit générique
            if t and t.get("scope") == "goods" and _SERVICEISH.search(l.get("pname") or ""):
                # produit de transport, fret, livraison… (d'après le NOM DU PRODUIT, pas la description libre) : prestation de service, TVA « S » attendue
                out.append(_issue(m, "vat_scope", f"Produit « {l.get('pname')} » (transport / prestation de service) avec la taxe « {t['name']} » (marchandises) : TVA « S » attendue", l))
                break
            if t and t.get("scope") == "service" and l.get("kind") == "goods" and not _SERVICEISH.search(f"{l.get('pname', '')} {l.get('name', '')}"):
                out.append(_issue(m, "vat_scope", f"Ligne « {l.get('pname') or l.get('name', '')[:40]} » (marchandise en stock) avec la taxe « {t['name']} » (services)", l))
                break
    pc = (m.get("partner_country") or "").upper()
    cc = (company_country or "").upper()
    used = {tid for l in billed for tid in l["tax_ids"]}
    for tid in sorted(used):
        t = taxes.get(tid)
        if not t or not t.get("country") or not t.get("rate") or multi_country:
            continue
        tc = t["country"].upper()
        if pc and cc and tc not in {pc, cc}:
            out.append(_issue(m, "vat_country", f"Taxe « {t['name']} » ({tc}) alors que {'le client' if out_inv else 'le fournisseur'} est en {pc} et la société en {cc}"))
        elif out_inv and cc and pc and pc != cc and pc in EU and m.get("partner_vat") and tc == cc:
            out.append(_issue(m, "vat_country", f"TVA {cc} ({t['name']}) facturée à un client assujetti d'un autre pays de l'UE ({pc}, n° de TVA {m['partner_vat']}) : autoliquidation attendue"))
    # 3. totaux
    gap = abs(float(m["untaxed"]) + float(m["tax"]) - float(m["total"]))
    if gap > 0.02:
        out.append(_issue(m, "total_mismatch", f"HT {m['untaxed']:.2f} + TVA {m['tax']:.2f} ≠ total {m['total']:.2f} (écart {gap:.2f})"))
    sub = abs(sum(l.get("subtotal") or 0.0 for l in lines))                 # montants SIGNÉS : un acompte déduit est une ligne négative
    if abs(sub - abs(float(m["untaxed"]))) > 0.05 + 0.01 * len(lines):
        out.append(_issue(m, "total_mismatch", f"Somme des lignes {sub:.2f} ≠ total hors TVA {abs(float(m['untaxed'])):.2f}"))
    if m.get("typed_total") and abs(abs(float(m["typed_total"])) - abs(float(m["total"]))) > 0.02:
        out.append(_issue(m, "total_mismatch", f"Total saisi à la main {abs(float(m['typed_total'])):.2f} ≠ total de la facture {abs(float(m['total'])):.2f}"))
    if all(t in taxes and taxes[t].get("pct", True) and not taxes[t].get("incl") and taxes[t].get("net", 1.0) is not None for l in billed for t in l["tax_ids"]) and billed:
        # taux EFFECTIF : une taxe d'autoliquidation (« 21% EU M ») ajoute puis retire la TVA, son effet net est nul
        calc = abs(sum(l["subtotal"] * sum(taxes[t]["rate"] * taxes[t].get("net", 1.0) for t in l["tax_ids"]) / 100 for l in billed))
        if abs(calc - abs(float(m["tax"]))) > 0.02 * len(billed) + 0.02:
            out.append(_issue(m, "total_mismatch", f"TVA recalculée d'après les taux {calc:.2f} ≠ TVA de la facture {abs(float(m['tax'])):.2f}"))
    return out


def find_invoice_issues(data: dict) -> list[dict]:
    out = []
    for m in data.get("moves", []):
        out += check_invoice(m, data.get("taxes", {}), data.get("history", {}), data.get("company_country"))
    off = set(settings.CONTROL_DISABLED_RULES) - {"none"}
    return [i for i in out if i["rule"] not in off]


# ---- Suivi dans le temps ----------------------------------------------------------------------------------------------------------------------

_coll = None


def coll():
    global _coll
    from . import timesheets
    _coll = _coll or timesheets.Coll("control_findings")
    return _coll


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _invoices(provider, d_from: date, today: date, notes: list) -> list[dict]:
    data = provider.invoice_audit(d_from, today)
    notes += data.get("notes", [])                      # avertissements (ex. historique par tiers indisponible) : le contrôle continue
    return find_invoice_issues(data)


def since(today: date) -> date:
    """Début de la période relue : CONTROL_DAYS jours s'il est réglé, sinon le 1er janvier de l'année (au moins 30 jours en début d'année)."""
    return today - timedelta(days=settings.CONTROL_DAYS) if settings.CONTROL_DAYS > 0 else min(date(today.year, 1, 1), today - timedelta(days=30))


def run(provider, today: date | None = None) -> dict:
    """Relit les lignes analytiques depuis le 1er janvier (voir `since`) et met à jour les anomalies : nouvelles, toujours ouvertes, corrigées (disparues d'Odoo)."""
    today = today or date.today()
    d_from = since(today)
    found, errors, failed = {}, [], set()
    for name, rules, fn in (("analytique", ANALYTIC_RULES, lambda: find_issues(provider.analytic_lines(d_from, today))),
                            ("factures", set(RULES) - ANALYTIC_RULES, lambda: _invoices(provider, d_from, today, errors))):
        try:
            found.update({f["id"]: f for f in fn()})
        except Exception as e:                                       # un contrôle en échec ne doit ni bloquer l'autre ni « corriger » ses anomalies
            log.exception("Contrôle %s impossible", name)
            errors.append(f"{name} : {e}")
            failed |= rules
    ts = _now().isoformat()
    new = resolved = reopened = 0
    for old in coll().all():
        if old["id"] in found or old.get("status") != "open" or old["date"] < d_from.isoformat() or old.get("rule") in failed:
            continue
        coll().put(old["id"], {**old, "status": "resolved", "resolved_at": ts})
        resolved += 1
    for fid, f in found.items():
        cur = coll().get(fid)
        if cur is None:
            coll().put(fid, {**f, "status": "open", "first_seen": ts, "last_seen": ts}); new += 1
        else:
            if cur.get("status") != "open":
                reopened += 1
            coll().put(fid, {**cur, **f, "status": "open", "last_seen": ts, "resolved_at": None})
    return {"scanned_from": d_from.isoformat(), "open": len(found), "new": new, "resolved": resolved, "reopened": reopened, "errors": errors}


def findings(status: str = "open") -> list[dict]:
    rows = [r for r in coll().all() if status == "all" or r.get("status") == status]
    return sorted(rows, key=lambda r: (r["date"], r["move"]), reverse=True)


# ---- Récapitulatif hebdomadaire ---------------------------------------------------------------------------------------------------------------

def move_link(f: dict) -> str:
    base = settings.ODOO_PUBLIC_URL.rstrip("/")
    if not base or not f.get("move_id"):
        return ""
    act = {"in_invoice": "account.action_move_in_invoice_type", "in_refund": "account.action_move_in_refund_type", "out_invoice": "account.action_move_out_invoice_type",
           "out_refund": "account.action_move_out_refund_type"}.get(f.get("move_type"), "account.action_move_journal_line")
    return f"{base}/odoo/action-{act}/{f['move_id']}"


DAYS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
DEFAULT_DAY, DEFAULT_HOUR, SEND_WINDOW_H = 3, 8, 12          # jeudi 08 h (heure de Bruxelles) ; l'envoi reste possible 12 h après l'heure choisie si un passage du planificateur est manqué
_scoll = None


def scoll():
    global _scoll
    from . import timesheets
    _scoll = _scoll or timesheets.Coll("control_settings")
    return _scoll


def report_settings() -> dict:
    """Abonnés, jour (0 = lundi) et heure du récapitulatif hebdomadaire ; à défaut de réglage : CONTROL_RECIPIENTS ou les Super Users, jeudi 08 h."""
    from . import users
    d = scoll().get("report") or {}
    rec = d.get("recipients")
    if rec is None:
        rec = settings.CONTROL_RECIPIENTS or users.supers()
    day = d.get("day", DEFAULT_DAY)
    hour = d.get("hour", DEFAULT_HOUR)
    return {"recipients": sorted({e.lower() for e in rec}), "day": day if isinstance(day, int) and 0 <= day <= 6 else DEFAULT_DAY,
            "hour": hour if isinstance(hour, int) and 0 <= hour <= 23 else DEFAULT_HOUR, "last_slot": d.get("last_slot", ""), "configured": "recipients" in d}


def save_report_settings(recipients: list[str], day: int, hour: int, user: str = "") -> dict:
    cur = scoll().get("report") or {}
    scoll().put("report", {**cur, "recipients": sorted({e.strip().lower() for e in recipients if e and "@" in e}), "day": int(day), "hour": int(hour), "updated_by": user, "updated_at": _now().isoformat()})
    return report_settings()


def eligible_recipients() -> list[dict]:
    """Personnes qui peuvent s'abonner : Super Users et membres d'une catégorie qui a coché Gérer › Contrôles Odoo."""
    from . import users
    users.registry()
    out = {e.lower() for e in users.supers()}
    for e in users.registry():
        p = users.pages_of(e)
        if p is not None and "gerer/controls" in p:
            out.add(e.lower())
    return [{"email": e, "name": users.identity(e).get("name", e)} for e in sorted(out)]


def _rule_stats(rows: list[dict], rule: str, start: str, end: str) -> dict:
    """Une catégorie sur [start, end[ : ouvertes au début, nouvelles, corrigées (parmi celles du début), ouvertes à la fin, taux de correction."""
    mine = [r for r in rows if r.get("rule") == rule]
    def open_at(r, t):
        return (r.get("first_seen") or "") < t and (r.get("status") == "open" or (r.get("resolved_at") or "") >= t)
    begin = [r for r in mine if open_at(r, start)]
    fixed = [r for r in begin if r.get("status") == "resolved" and start <= (r.get("resolved_at") or "") < end]
    return {"start": len(begin), "new": sum(1 for r in mine if start <= (r.get("first_seen") or "") < end), "fixed": len(fixed), "end": sum(1 for r in mine if open_at(r, end)),
            "rate": round(100 * len(fixed) / len(begin)) if begin else None}


def weekly_stats(now: datetime | None = None) -> dict:
    """Par catégorie d'anomalie : la semaine écoulée et la précédente (taux de correction = corrigées ÷ ouvertes en début de semaine)."""
    now = now or _now()
    t0, t1, t2 = now.isoformat(), (now - timedelta(days=7)).isoformat(), (now - timedelta(days=14)).isoformat()
    rows = coll().all()
    cats = {k: {"label": RULES[k], "week": _rule_stats(rows, k, t1, t0), "prev": _rule_stats(rows, k, t2, t1)} for k in RULES}
    cats = {k: v for k, v in cats.items() if v["week"]["end"] or v["week"]["start"] or v["week"]["new"] or v["prev"]["start"]}
    def tot(key):
        w = {f: sum(v[key][f] for v in cats.values()) for f in ("start", "new", "fixed", "end")}
        w["rate"] = round(100 * w["fixed"] / w["start"]) if w["start"] else None
        return w
    return {"cats": cats, "week": tot("week"), "prev": tot("prev")}


def _pct(r) -> str:
    return "—" if r is None else f"{r} %"


def report_text(now: datetime | None = None) -> tuple[str, str]:
    """Synthèse (pas de liste de pièces) : totaux, évolution et taux de correction par catégorie, avec le lien vers chaque catégorie dans Logbook."""
    now = now or _now()
    st = weekly_stats(now)
    w, pw = st["week"], st["prev"]
    base = settings.PUBLIC_URL.rstrip("/")
    diff = w["end"] - w["start"]
    subject = f"Logbook — contrôle Odoo : {w['end']} anomalie(s) ouverte(s) ({'+' if diff > 0 else ''}{diff} sur 7 jours), taux de correction {_pct(w['rate'])}"
    L = ["Bonjour,", "", f"Synthèse du contrôle de saisie Odoo, semaine du {(now - timedelta(days=7)).astimezone(_tz()).strftime('%d/%m')} au {now.astimezone(_tz()).strftime('%d/%m/%Y')} "
         f"(factures et lignes analytiques depuis le {since(now.date()).strftime('%d/%m/%Y')}).", "",
         f"• Anomalies ouvertes : {w['end']} (il y a 7 jours : {w['start']})", f"• Corrigées cette semaine : {w['fixed']}   ·   Nouvelles : {w['new']}",
         f"• Taux de correction : {_pct(w['rate'])} (semaine précédente : {_pct(pw['rate'])})", ""]
    if st["cats"]:
        L.append("Par catégorie (taux de correction = corrigées ÷ ouvertes il y a 7 jours) :")
        for k, c in sorted(st["cats"].items(), key=lambda kv: -kv[1]["week"]["end"]):
            x, y = c["week"], c["prev"]
            L += ["", f"{c['label']}", f"   {x['end']} ouverte(s) (il y a 7 jours : {x['start']}) · {x['fixed']} corrigée(s) · {x['new']} nouvelle(s)",
                  f"   Taux de correction : {_pct(x['rate'])} (semaine précédente : {_pct(y['rate'])})"]
            if base and x["end"]:
                L.append(f"   → {base}/#/gerer/controls?rule={k}")
    else:
        L += ["Aucune anomalie ouverte. Bravo !"]
    if base:
        L += ["", f"Toutes les anomalies, avec le lien vers chaque pièce d'Odoo : {base}/#/gerer/controls"]
    L += ["", "Ce message est généré automatiquement par Logbook (lecture seule : rien n'est modifié dans Odoo)."]
    return subject, "\n".join(L)


def _tz():
    from zoneinfo import ZoneInfo
    return ZoneInfo("Europe/Brussels")


def recipients() -> list[str]:
    return report_settings()["recipients"]


def send_report(now: datetime | None = None) -> dict:
    from . import mailer
    subject, body = report_text(now)
    to = recipients()
    for e in to:
        mailer.send(e, subject, body)
    return {"sent": to, "subject": subject}


def send_report_if_due(now: datetime | None = None) -> dict:
    """Appelé chaque heure par Cloud Scheduler : n'envoie que si le jour et l'heure choisis sont passés (depuis moins de 12 h) et que ce créneau n'a pas déjà été servi."""
    now = now or _now()
    cfg = report_settings()
    local = now.astimezone(_tz())
    slot = datetime.combine(local.date() - timedelta(days=local.weekday()) + timedelta(days=cfg["day"]), datetime.min.time(), tzinfo=_tz()) + timedelta(hours=cfg["hour"])
    late = (local - slot).total_seconds() / 3600
    if not 0 <= late < SEND_WINDOW_H:
        return {"sent": [], "due": False}
    if cfg["last_slot"] == slot.isoformat():
        return {"sent": [], "due": False, "already": True}
    out = send_report(now)
    cur = scoll().get("report") or {}
    scoll().put("report", {**cur, "last_slot": slot.isoformat(), "last_sent_at": now.isoformat()})
    return {**out, "due": True}
