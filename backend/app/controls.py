"""Contrôle de la saisie comptable dans Odoo : cohérence compte comptable / axe BU / véhicule des lignes analytiques.

Lecture seule dans Odoo. Un passage quotidien (minuit) relève les anomalies des CONTROL_DAYS derniers jours dans la collection `control_findings` (première vue, dernière vue,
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
}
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


def check_line(l: dict) -> list[dict]:
    """Anomalies d'une ligne analytique normalisée {code, account_name, bu_axis, vehicle…} : [{rule, detail}]."""
    c = bumod.classify(l.get("code") or "", l.get("account_name") or "")
    if not c:
        return []                                             # hors marge brute (602 / 603 / 604 / 700) ou ancien compte « old »
    acct = c.bu if c.bu in REAL_BU else None                  # « CARS Others » : charges communes, réparties sur plusieurs BU
    axis = axis_bu(l.get("bu_axis")) if l.get("bu_axis") else None
    if axis == "OLD":
        return []
    out = []
    if not l.get("bu_axis"):
        out.append({"rule": "missing_bu", "detail": f"Compte {l['code']} {l.get('account_name', '')} sans compte sur l'axe BU"})
    elif axis in REAL_BU and acct and axis != acct:
        out.append({"rule": "account_bu", "detail": f"Compte {l['code']} = {bumod.BU_LABELS[acct]} mais axe BU = {bumod.BU_LABELS[axis]}"})
    veh = vehicle_bu(l.get("vehicle"))
    if veh:
        bad = [(src, k) for src, k in (("l'axe BU", axis), ("le compte comptable", acct)) if k in REAL_BU and k != veh]
        if bad:
            out.append({"rule": "vehicle_bu", "detail": f"Véhicule « {l['vehicle']} » ({bumod.BU_LABELS[veh]}) mais " + " et ".join(f"{s} = {bumod.BU_LABELS[k]}" for s, k in bad)})
    return out


def find_issues(lines: list[dict]) -> list[dict]:
    out = []
    for l in lines:
        for i in check_line(l):
            out.append({"id": f"{l['id']}:{i['rule']}", "rule": i["rule"], "detail": i["detail"], "line_id": l["id"], "move_id": l.get("move_id"), "move": l.get("move", ""),
                        "move_type": l.get("move_type", ""), "partner": l.get("partner", ""), "date": l["date"], "amount": round(float(l.get("amount") or 0.0), 2),
                        "account": f"{l.get('code', '')} {l.get('account_name', '')}".strip(), "bu_axis": l.get("bu_axis") or "", "vehicle": l.get("vehicle") or ""})
    return out


# ---- Suivi dans le temps ----------------------------------------------------------------------------------------------------------------------

_coll = None


def coll():
    global _coll
    from . import timesheets
    _coll = _coll or timesheets.Coll("control_findings")
    return _coll


def _now() -> datetime:
    return datetime.now(timezone.utc)


def run(provider, today: date | None = None) -> dict:
    """Relit les lignes analytiques des CONTROL_DAYS derniers jours et met à jour les anomalies : nouvelles, toujours ouvertes, corrigées (disparues d'Odoo)."""
    today = today or date.today()
    d_from = today - timedelta(days=settings.CONTROL_DAYS)
    found = {f["id"]: f for f in find_issues(provider.analytic_lines(d_from, today))}
    ts = _now().isoformat()
    new = resolved = reopened = 0
    for old in coll().all():
        if old["id"] in found or old.get("status") != "open" or old["date"] < d_from.isoformat():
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
    return {"scanned_from": d_from.isoformat(), "open": len(found), "new": new, "resolved": resolved, "reopened": reopened}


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


def report_text(now: datetime | None = None) -> tuple[str, str]:
    now = now or _now()
    week = (now - timedelta(days=7)).isoformat()
    rows = coll().all()
    open_ = sorted((r for r in rows if r.get("status") == "open"), key=lambda r: (r["date"], r["move"]), reverse=True)
    new = [r for r in open_ if r.get("first_seen", "") >= week]
    done = [r for r in rows if r.get("status") == "resolved" and (r.get("resolved_at") or "") >= week]
    moves: dict[str, list[dict]] = {}
    for r in open_:
        moves.setdefault(r.get("move") or f"ligne {r['line_id']}", []).append(r)
    subject = f"Logbook — contrôle comptable : {len(open_)} anomalie(s) ouverte(s), {len(new)} nouvelle(s) cette semaine"
    L = ["Bonjour,", "", "Récapitulatif hebdomadaire du contrôle de saisie Odoo (cohérence compte comptable / axe BU / véhicule, lignes des "
         f"{settings.CONTROL_DAYS} derniers jours).", "",
         f"• Anomalies ouvertes : {len(open_)} (sur {len(moves)} pièce(s))", f"• Nouvelles depuis 7 jours : {len(new)}", f"• Corrigées depuis 7 jours : {len(done)}", ""]
    by_rule = {k: sum(1 for r in open_ if r["rule"] == k) for k in RULES}
    L += [f"  - {RULES[k]} : {n}" for k, n in by_rule.items() if n]
    if moves:
        L += ["", "À corriger dans Odoo :", ""]
        for i, (name, rs) in enumerate(moves.items()):
            if i >= 60:
                L.append(f"… et {len(moves) - 60} autre(s) pièce(s) : voir Logbook › Administrer › Contrôles Odoo.")
                break
            r0 = rs[0]
            L.append(f"{r0['date']}  {name}  {r0.get('partner', '')}" + ("  [nouveau]" if any(x in new for x in rs) else ""))
            L += [f"    - {r['detail']} ({r['amount']:.2f} €)" for r in rs]
            if move_link(r0):
                L.append(f"    {move_link(r0)}")
    else:
        L += ["Aucune anomalie ouverte. Bravo !"]
    if settings.PUBLIC_URL:
        L += ["", f"Détail et relance du contrôle : {settings.PUBLIC_URL}/#/others/controls"]
    L += ["", "Ce message est généré automatiquement par Logbook (lecture seule : rien n'est modifié dans Odoo)."]
    return subject, "\n".join(L)


def recipients() -> list[str]:
    from . import users
    return [e.lower() for e in (settings.CONTROL_RECIPIENTS or users.supers())]


def send_report(now: datetime | None = None) -> dict:
    from . import mailer
    subject, body = report_text(now)
    to = recipients()
    for e in to:
        mailer.send(e, subject, body)
    return {"sent": to, "subject": subject}
