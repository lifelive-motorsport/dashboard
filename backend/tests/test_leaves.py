from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app import leaves, mailer, planning, staff, timesheets, users
from app.auth import require_user
from app.main import app

MEC, MEC2, CHEF, CHEF_XC, MD, OFFICE = ("mec@lifelive-motorsport.com", "mec2@lifelive-motorsport.com", "julien@lifelive-motorsport.com", "morgan@lifelive-motorsport.com",
                                       "md@lifelive-motorsport.com", "office@lifelive-motorsport.com")


@pytest.fixture()
def api(monkeypatch):
    for n in ("_jobs", "_entries", "_blobs", "_templates", "_alert_coll"):
        monkeypatch.setattr(timesheets, n, None)
    monkeypatch.setattr(leaves, "_reqs", None)
    monkeypatch.setattr(leaves, "_proofs", None)
    mailer.OUTBOX.clear()
    monkeypatch.setattr(users, "is_super", lambda e: e == MD)
    monkeypatch.setattr(users, "supers", lambda: [MD])
    cur = staff.store().get()
    y = date.today().year
    people = [{"id": "m1", "name": "Nolan Collinet", "kind": "salarie", "workshop": "mechanic", "google_email": MEC, "alloc": {"HISTORIC_RACING": 100}, "leave_alloc": {str(y): {"paid": 10, "comp": 3}, str(y + 1): {"paid": 10, "comp": 3}}},
              {"id": "m2", "name": "Tom Duckers", "kind": "salarie", "workshop": "mechanic", "google_email": MEC2, "alloc": {"XC": 100}},
              {"id": "c1", "name": "Julien Durbecq", "kind": "salarie", "workshop": "chef_cars", "google_email": CHEF},
              {"id": "c2", "name": "Morgan Duyckaerts", "kind": "salarie", "workshop": "chef_xc", "google_email": CHEF_XC},
              {"id": "o1", "name": "Alain Neuville", "kind": "salarie", "google_email": OFFICE}]
    assert staff.store().put({"params": cur["data"]["params"], "people": people}, "t", cur["updated_at"]) is not None
    who = {"u": MEC}
    app.dependency_overrides[require_user] = lambda: who["u"]
    c = TestClient(app)
    c.who = who
    yield c
    app.dependency_overrides.pop(require_user, None)


def as_(c, e):
    c.who["u"] = e


def nxt(wd, weeks=2):
    """Jour de la semaine `wd` (0 = lundi) d'une semaine à venir SANS jour férié belge : les tests ne dépendent pas de la date du jour."""
    from app import presence
    w = weeks
    while True:
        d = date.today() + timedelta(days=7 * w)
        monday = d - timedelta(days=d.weekday())
        if not any(monday + timedelta(days=i) in presence.holidays_be((monday + timedelta(days=i)).year) for i in range(7)):
            return monday + timedelta(days=wd)
        w += 1


def req(**kw):
    s = nxt(0)
    return {"type": "paid", "start": s.isoformat(), "end": (s + timedelta(days=2)).isoformat(), **kw}


def test_days_halves_and_holidays():
    from app import presence
    assert sum(leaves.day_values(None, date(2026, 10, 12), date(2026, 10, 16), "full", "full").values()) == 5
    assert sum(leaves.day_values(None, date(2026, 10, 12), date(2026, 10, 16), "pm", "am").values()) == 4              # lundi après-midi, vendredi matin
    assert sum(leaves.day_values(None, date(2026, 10, 12), date(2026, 10, 12), "pm", "full").values()) == 0.5          # une demi-journée
    assert sum(leaves.day_values(None, date(2026, 11, 9), date(2026, 11, 13), "full", "full").values()) == 4            # 11 novembre férié


def test_create_balance_approve_flow_with_calendar_and_mails(api):
    as_(api, MEC)
    r = api.post("/api/leaves", json=req()).json()
    assert r["status"] == "pending" and r["days"] == 3 and r["mine"] is True
    assert [m["to"] for m in mailer.OUTBOX] == [CHEF]                                                  # mécanicien CARS : son chef d'atelier CARS (pas Morgan, XC)
    b = {x["type"]: x for x in api.get(f"/api/leaves/me?year={nxt(0).year}").json()["balances"]}
    assert b["paid"]["allocated"] == 10 and b["paid"]["pending"] == 3 and b["paid"]["remaining"] == 10
    as_(api, MEC)
    assert api.post(f"/api/leaves/{r['id']}/approve").status_code == 403                                  # on ne s'approuve pas
    as_(api, CHEF_XC)
    assert api.post(f"/api/leaves/{r['id']}/approve").status_code == 403                                  # chef de l'autre BU
    as_(api, CHEF)
    assert api.get("/api/leaves/me").json()["to_decide"][0]["id"] == r["id"]
    a = api.post(f"/api/leaves/{r['id']}/approve").json()
    assert a["status"] == "approved" and a["event_id"]
    ev = next(iter(planning.backend().events[leaves.calendar_id()].values()))
    assert ev["summary"] == "Nolan Collinet — Congés payés" and ev["start"]["date"] == r["start"] and ev["end"]["date"] == (date.fromisoformat(r["end"]) + timedelta(days=1)).isoformat()
    assert mailer.OUTBOX[-1]["to"] == MEC and "approuvée" in mailer.OUTBOX[-1]["body"]
    as_(api, MEC)
    b = {x["type"]: x for x in api.get(f"/api/leaves/me?year={nxt(0).year}").json()["balances"]}
    assert b["paid"]["used"] == 3 and b["paid"]["remaining"] == 7
    assert api.delete(f"/api/leaves/{r['id']}").json()["status"] == "cancelled"                          # annulée avant le début : événement retiré, solde rendu
    assert not planning.backend().events[leaves.calendar_id()]
    assert {x["type"]: x for x in api.get(f"/api/leaves/me?year={nxt(0).year}").json()["balances"]}["paid"]["remaining"] == 10


def test_who_approves_and_refusal_reason(api):
    as_(api, CHEF)
    r = api.post("/api/leaves", json=req()).json()                                                       # un chef d'atelier : Managing Director
    assert [m["to"] for m in mailer.OUTBOX] == [MD]
    as_(api, CHEF_XC)
    assert api.post(f"/api/leaves/{r['id']}/approve").status_code == 403
    as_(api, OFFICE)
    r2 = api.post("/api/leaves", json=req()).json()                                                      # le reste du personnel : Managing Director
    as_(api, CHEF)
    assert api.post(f"/api/leaves/{r2['id']}/approve").status_code == 403
    as_(api, MD)
    assert api.post(f"/api/leaves/{r2['id']}/refuse", json={"reason": "x"}).status_code == 422
    assert api.post(f"/api/leaves/{r2['id']}/refuse", json={"reason": "Période de rush"}).json()["status"] == "refused"
    assert "Période de rush" in mailer.OUTBOX[-1]["body"]
    assert api.post(f"/api/leaves/{r['id']}/approve").json()["status"] == "approved"
    assert api.post(f"/api/leaves/{r['id']}/approve").status_code == 422                                  # déjà traitée


def test_sick_leave_needs_proof_over_one_day_and_proof_access(api):
    as_(api, MEC)
    assert api.post("/api/leaves", json=req(type="sick")).status_code == 422                              # 3 jours sans certificat
    one = nxt(0)
    assert api.post("/api/leaves", json={"type": "sick", "start": one.isoformat(), "end": one.isoformat()}).status_code == 200      # 1 jour : pas de justificatif
    up = api.post("/api/leaves-proofs?filename=cert.pdf", content=b"%PDF-1.4 x", headers={"Content-Type": "application/pdf"})
    assert up.status_code == 200
    assert api.post("/api/leaves-proofs", content=b"x", headers={"Content-Type": "text/html"}).status_code == 422
    r = api.post("/api/leaves", json=req(type="sick", proofs=[up.json()["id"]]))
    assert r.status_code == 200
    assert api.get(f"/api/leaves-proofs/{up.json()['id']}").content.startswith(b"%PDF")
    as_(api, MEC2)
    assert api.get(f"/api/leaves-proofs/{up.json()['id']}").status_code == 403                            # collègue : non
    as_(api, CHEF)
    assert api.get(f"/api/leaves-proofs/{up.json()['id']}").status_code == 200                            # validateur : oui
    pid = up.json()["id"]
    d = leaves.proofs().get(pid)
    d["created_at"] = (leaves.now() - leaves.timedelta(days=91)).isoformat()
    leaves.proofs().put(pid, d)
    assert api.get(f"/api/leaves-proofs/{pid}").status_code == 410                                         # 90 jours passés : supprimé
    assert leaves.view(leaves.requests().get(r.json()["id"]), CHEF)["proof_files"] == [{"id": pid, "expired": True}]
    as_(api, CHEF)
    assert api.post(f"/api/leaves/{r.json()['id']}/approve").status_code == 422                            # une absence ne s'approuve pas : on en prend acte
    ev = list(planning.backend().events[leaves.calendar_id()].values())[-1]
    assert ev["summary"] == "Nolan Collinet — Absence"                                                     # maladie : jamais le motif dans l'agenda, et déjà là à la déclaration


def test_leave_feeds_planning_presence_and_edit_rules(api):
    as_(api, MEC)
    r = api.post("/api/leaves", json=req()).json()
    assert api.put(f"/api/leaves/{r['id']}", json=req(comment="modifié")).json()["comment"] == "modifié"
    as_(api, CHEF)
    api.post(f"/api/leaves/{r['id']}/approve")
    as_(api, MEC)
    assert api.put(f"/api/leaves/{r['id']}", json=req()).status_code == 403                               # approuvée : plus modifiable
    pl = planning.planning_view(date.fromisoformat(r["start"]), date.fromisoformat(r["end"]))
    assert pl["leaves"] and pl["leaves"][0]["rid"] == "s:m1" and "type" not in pl["leaves"][0]
    from app import presence
    d = date.fromisoformat(r["start"])
    assert leaves.absences({MEC}, d, d)[MEC][d] == "Congé"
    assert presence.excused({MEC}, d, d).get(MEC, {}).get(d) == "Congé"


def test_bu_locked_user_does_not_see_other_bu_events_or_race_cars():
    from app import access, planning
    assert access.bu_lock({"xc/events", "planifier/planning"}) == "XC" and access.bu_lock({"cars/bu", "xc/events"}) is None
    assert access.bu_lock({"overview/ca", "xc/events"}) is None and access.bu_lock(None) is None and access.bu_lock({"planifier/planning"}) is None
    view = {"events": [{"id": "1", "bu": "XC"}, {"id": "2", "bu": "HISTORIC_RACING"}],
            "resources": [{"id": "v:0", "kind": "vehicle", "category": "circuit"}, {"id": "v:1", "kind": "vehicle", "category": "rally"}, {"id": "v:2", "kind": "vehicle", "category": "sv"}, {"id": "s:1", "kind": "staff"}],
            "categories": [{"id": "sv"}, {"id": "rally"}, {"id": "circuit"}]}
    xc = planning.restrict_to_bu(view, "XC")
    assert [e["id"] for e in xc["events"]] == ["1"] and {r["id"] for r in xc["resources"]} == {"v:2", "s:1"} and [c["id"] for c in xc["categories"]] == ["sv"]
    cars = planning.restrict_to_bu(view, "CARS")
    assert [e["id"] for e in cars["events"]] == ["2"] and len(cars["resources"]) == 4
    assert planning.restrict_to_bu(view, None) is view


def test_events_and_resources_pages_are_grantable_with_bu_scope(monkeypatch):
    from app import settings, users as u
    from app.auth import require_user as ru
    cat = {"id": "xcm", "name": "XC", "pages": ["xc/events", "planifier/events", "planifier/res_staff", "planifier/res_ext", "planifier/planning"]}
    monkeypatch.setattr(u, "categories", lambda cats=None: [cat])
    reg = {"xcuser@lifelive-motorsport.com": "cat:xcm", "boss@lifelive-motorsport.com": "admin"}
    monkeypatch.setattr(u, "registry", lambda: reg)
    monkeypatch.setattr(u, "supers", lambda: [MD])
    monkeypatch.setattr(u, "is_super", lambda e: e == MD)
    monkeypatch.setattr(settings, "AUTH_ENABLED", True)
    who = {"u": "xcuser@lifelive-motorsport.com"}
    app.dependency_overrides[ru] = lambda: who["u"]
    cl = TestClient(app)
    ev = lambda bu: {"title": "Test", "bu": bu, "confirmed": True, "start": "2027-05-01", "end": "2027-05-02", "immo_start": "2027-05-01", "immo_end": "2027-05-02",
                     "place": {"id": "demo-spa", "name": "Circuit", "address": "Stavelot", "country": "BE"}, "notes": "", "staff": [], "externals": [], "vehicles": []}
    try:
        assert cl.get("/api/events/config").status_code == 200                                              # page cochée : accès
        ok = cl.post("/api/events", json=ev("XC"))
        assert ok.status_code == 200
        assert cl.post("/api/events", json=ev("HISTORIC_RACING")).status_code == 403                         # limité à la BU XC (page xc/events)
        listed = cl.get("/api/events", params={"from": "2027-05-01", "to": "2027-05-03"}).json()["events"]
        assert [e["id"] for e in listed] == [ok.json()["id"]]
        who["u"] = MD
        other = cl.post("/api/events", json=ev("HISTORIC_RACING")).json()["id"]
        who["u"] = "xcuser@lifelive-motorsport.com"
        assert cl.delete(f"/api/events/{other}").status_code == 403                                          # événement d'une autre BU
        assert cl.delete(f"/api/events/{ok.json()['id']}").status_code == 200
        assert cl.get("/api/resources").status_code == 200
        assert cl.put("/api/resources/staff/m1", json={"workshop": "chef_all"}).status_code == 403           # le rôle Atelier reste au Super User
        who["u"] = "boss@lifelive-motorsport.com"
        assert cl.get("/api/events/config").status_code == 403 and cl.get("/api/resources").status_code == 403   # « Administrateur » : pas d'accès
        who["u"] = MD
        assert cl.get("/api/events/config").status_code == 200
        cl.delete(f"/api/events/{other}")
    finally:
        app.dependency_overrides.pop(ru, None)


def test_absences_are_declared_acknowledged_and_their_reason_stays_private(api):
    from app import presence
    assert {t["id"]: t["kind"] for t in api.get("/api/leaves/me").json()["types"]} == {"paid": "leave", "comp": "leave", "extra": "leave", "recup": "leave", "other": "leave", "sick": "absence", "circ": "absence", "misc": "absence"}
    as_(api, MEC)
    types = {t["id"]: t for t in api.get("/api/leaves/me").json()["types"]}
    assert types["other"]["paid"] is False and types["other"]["balance"] is False and types["circ"]["proof_over_one_day"] is False            # congé sans solde : sans solde, non rémunéré
    d = nxt(1)
    r = api.post("/api/leaves", json={"type": "circ", "start": d.isoformat(), "end": d.isoformat(), "comment": "Décès d'un proche"}).json()
    assert r["status"] == "declared" and r["kind"] == "absence" and r["event_id"]                          # effective tout de suite, déjà dans l'agenda
    assert [x["to"] for x in mailer.OUTBOX if "absence" in x["subject"].lower()] != []                    # le validateur est prévenu
    assert leaves.absences({MEC}, d, d)[MEC][d] == "Absence" and presence.excused({MEC}, d, d).get(MEC, {}).get(d) == "Absence"
    assert planning.planning_view(d, d)["leaves"][0]["rid"] == "s:m1"                                      # visible au Planning, sans type ni motif
    ev = list(planning.backend().events[leaves.calendar_id()].values())[-1]
    assert ev["summary"] == "Nolan Collinet — Absence" and "Décès" not in str(ev)
    # le motif n'est visible que de la personne, de son validateur et du Super User ; pas d'un collègue
    assert leaves.view(leaves.requests().get(r["id"]), MEC2)["type_label"] == "Absence" and leaves.view(leaves.requests().get(r["id"]), MEC2)["comment"] == ""
    assert leaves.view(leaves.requests().get(r["id"]), CHEF)["type_label"] == "Congé de circonstance" and leaves.view(leaves.requests().get(r["id"]), MD)["comment"] == "Décès d'un proche"
    # accusé de réception : le collègue ne peut pas ; le chef de l'équipe oui ; une seule fois
    as_(api, MEC2)
    assert api.post(f"/api/leaves/{r['id']}/acknowledge").status_code == 403
    as_(api, CHEF)
    me = api.get("/api/leaves/me").json()
    assert [x["id"] for x in me["to_decide"]] == [r["id"]] and me["to_decide"][0]["can_ack"] is True
    assert api.post(f"/api/leaves/{r['id']}/acknowledge").json()["status"] == "acknowledged"
    assert api.post(f"/api/leaves/{r['id']}/acknowledge").status_code == 422
    as_(api, MEC)
    assert api.put(f"/api/leaves/{r['id']}", json={"type": "circ", "start": d.isoformat(), "end": d.isoformat()}).status_code == 403            # prise en compte : plus modifiable par l'auteur
    # une absence encore non prise en compte se corrige (agenda reporté) ou se supprime (événement retiré)
    d2 = nxt(2)
    r2 = api.post("/api/leaves", json={"type": "misc", "start": d2.isoformat(), "end": d2.isoformat()}).json()
    d3 = nxt(3)
    moved = api.put(f"/api/leaves/{r2['id']}", json={"type": "misc", "start": d3.isoformat(), "end": d3.isoformat()}).json()
    assert moved["start"] == d3.isoformat() and moved["status"] == "declared"
    assert api.put(f"/api/leaves/{r2['id']}", json=req()).status_code == 422                              # un congé ne devient pas une absence
    assert api.delete(f"/api/leaves/{r2['id']}").json()["status"] == "cancelled"
    assert leaves.absences({MEC}, d3, d3).get(MEC, {}).get(d3) is None
    # le congé sans solde reste un congé : demande, approbation, aucun solde
    as_(api, MEC)
    us = api.post("/api/leaves", json=req(type="other")).json()
    assert us["status"] == "pending" and us["kind"] == "leave" and us["paid"] is False
    as_(api, CHEF)
    assert api.post(f"/api/leaves/{us['id']}/approve").json()["status"] == "approved" and api.post(f"/api/leaves/{us['id']}/acknowledge").status_code == 422
