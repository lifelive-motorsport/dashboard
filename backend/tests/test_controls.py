from datetime import date, datetime, timezone

from app import controls, mailer, settings


def L(**k):
    base = {"id": 1, "date": "2026-11-25", "amount": 39.95, "code": "602030", "account_name": "FRAIS Historic Rally", "bu_axis": "Historic Rally",
            "vehicle": None, "move_id": 5, "move": "FACTU/2026/11/0096", "move_type": "in_invoice", "partner": "CB EVENTS"}
    base.update(k)
    return base


def rules(**k):
    return [i["rule"] for i in controls.check_line(L(**k))]


def test_vehicle_of_another_bu_is_flagged():
    assert rules(vehicle="[Modern Rally] Porsche 992 Rally GT3") == ["vehicle_bu"]       # le cas de la facture 0096
    assert rules(vehicle="[Historic Rally] Escort") == []


def test_account_and_axis_bu_must_agree():
    assert rules(bu_axis="Modern Rally") == ["account_bu"]
    assert rules(account_name="FRAIS CARS Others", code="602050", bu_axis="Modern Rally") == []        # charges communes réparties : normal
    assert rules(bu_axis="XC", code="602010", account_name="FRAIS XC") == []


def test_missing_bu_and_ignored_lines():
    assert rules(bu_axis=None) == ["missing_bu"]
    assert rules(code="615000", bu_axis="XC") == []                       # hors marge brute
    assert rules(bu_axis="OLD Modern Rally") == []


def test_run_tracks_new_open_and_resolved(monkeypatch):
    controls._coll = None
    from app import timesheets
    monkeypatch.setattr(controls, "_coll", timesheets.Coll("control_findings_test"))

    class P:
        lines = [L(vehicle="[Modern Rally] X")]
        def analytic_lines(self, a, b):
            return self.lines
    p = P()
    r = controls.run(p, date(2026, 11, 30))
    assert (r["open"], r["new"], r["resolved"]) == (1, 1, 0)
    assert controls.run(p, date(2026, 11, 30))["new"] == 0                  # pas de doublon
    p.lines = []
    r = controls.run(p, date(2026, 11, 30))
    assert r["resolved"] == 1 and controls.findings("open") == []           # corrigée dans Odoo : passe seule à « corrigée »
    p.lines = [L(vehicle="[Modern Rally] X")]
    assert controls.run(p, date(2026, 11, 30))["reopened"] == 1


def test_weekly_report_mail(monkeypatch):
    from app import timesheets
    monkeypatch.setattr(controls, "_coll", timesheets.Coll("control_findings_test2"))
    monkeypatch.setattr(settings, "CONTROL_RECIPIENTS", ["md@lifelive-motorsport.com"])

    class P:
        def analytic_lines(self, a, b):
            return [L(vehicle="[Modern Rally] X")]
    controls.run(P(), date(2026, 11, 30))
    mailer.OUTBOX.clear()
    r = controls.send_report(datetime(2026, 12, 1, tzinfo=timezone.utc))
    assert r["sent"] == ["md@lifelive-motorsport.com"]
    assert "FACTU/2026/11/0096" in mailer.OUTBOX[0]["body"] and "1 anomalie" in mailer.OUTBOX[0]["subject"]


def test_bu_on_a_sibling_analytic_line_is_not_missing():
    # Odoo répartit parfois une ligne de pièce sur plusieurs lignes analytiques : le compte BU peut être sur l'une, le reste sur l'autre
    lines = [L(id=1, ml=77, code="700013", account_name="CA XC Goldspeed EAX", bu_axis=None, move_id=9, move="INV/2026/01107", amount=-145.0),
             L(id=2, ml=77, code="700013", account_name="CA XC Goldspeed EAX", bu_axis="XC", move_id=9, move="INV/2026/01107", amount=-145.0)]
    assert controls.find_issues(lines) == []
    only_one = [dict(lines[0])]
    assert [i["rule"] for i in controls.find_issues(only_one)] == ["missing_bu"]


def test_split_bu_with_vehicle_and_account_in_the_split():
    ok = L(code="602050", account_name="FRAIS CARS Others", bu_axes=["Modern Rally", "Historic Rally", "Historic Racing"], vehicles=["[Historic Rally] Escort"])
    assert controls.check_line(ok) == []
    bad = L(code="602030", account_name="FRAIS Historic Rally", bu_axes=["Historic Rally"], vehicles=["[Modern Rally] Porsche"])
    assert [i["rule"] for i in controls.check_line(bad)] == ["vehicle_bu"]
    assert controls.check_line(L(code="602030", account_name="FRAIS Historic Rally", bu_axes=["Historic Rally", "Modern Rally"])) == []
