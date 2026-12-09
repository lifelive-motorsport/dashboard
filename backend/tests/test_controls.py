from datetime import timedelta, date, datetime, timezone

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


def _fresh(monkeypatch, tag):
    from app import timesheets
    monkeypatch.setattr(controls, "_coll", timesheets.Coll("control_findings_" + tag))
    monkeypatch.setattr(controls, "_scoll", timesheets.Coll("control_settings_" + tag))


def test_weekly_report_mail_is_a_summary(monkeypatch):
    _fresh(monkeypatch, "t2")
    monkeypatch.setattr(settings, "CONTROL_RECIPIENTS", ["md@lifelive-motorsport.com"])
    monkeypatch.setattr(settings, "PUBLIC_URL", "https://logbook.example")

    class P:
        def analytic_lines(self, a, b):
            return [L(vehicle="[Modern Rally] X")]
    controls.run(P(), date(2026, 11, 30))
    mailer.OUTBOX.clear()
    r = controls.send_report(datetime.now(timezone.utc) + timedelta(minutes=1))
    assert r["sent"] == ["md@lifelive-motorsport.com"]
    m = mailer.OUTBOX[0]
    assert "1 anomalie" in m["subject"] and "Taux de correction" in m["body"]
    assert "FACTU/2026/11/0096" not in m["body"]                                  # pas de liste de pièces : une synthèse
    assert "https://logbook.example/#/gerer/controls?rule=vehicle_bu" in m["body"]  # lien vers la catégorie


def test_weekly_correction_rate_per_category(monkeypatch):
    _fresh(monkeypatch, "t3")
    now = datetime(2026, 12, 10, 12, tzinfo=timezone.utc)
    d = lambda n: (now - timedelta(days=n)).isoformat()
    def put(i, rule, first, status="open", resolved=None):
        controls.coll().put(i, {"id": i, "rule": rule, "status": status, "first_seen": first, "last_seen": first, "resolved_at": resolved, "date": "2026-11-01", "move": i})
    for k in range(4):                                         # 4 anomalies de TVA ouvertes avant la semaine : 3 corrigées cette semaine
        put(f"a{k}", "vat_scope", d(20), "resolved" if k < 3 else "open", d(2) if k < 3 else None)
    put("n1", "vat_scope", d(1))                               # 1 nouvelle
    put("b1", "old_account", d(20), "resolved", d(10))         # corrigée la semaine précédente (seule anomalie de cette catégorie : 100 %)
    st = controls.weekly_stats(now)
    v = st["cats"]["vat_scope"]["week"]
    assert (v["start"], v["fixed"], v["new"], v["end"], v["rate"]) == (4, 3, 1, 2, 75)
    o = st["cats"]["old_account"]
    assert o["week"]["end"] == 0 and o["prev"]["rate"] == 100 and o["prev"]["fixed"] == 1
    assert st["week"]["rate"] == 75


def test_report_is_sent_only_at_the_chosen_slot(monkeypatch):
    _fresh(monkeypatch, "t4")
    monkeypatch.setattr(settings, "CONTROL_RECIPIENTS", ["md@lifelive-motorsport.com"])
    mailer.OUTBOX.clear()
    assert controls.report_settings()["day"] == 3 and controls.report_settings()["hour"] == 8          # jeudi 08 h par défaut
    mon = datetime(2026, 12, 7, 7, tzinfo=timezone.utc)                                                # lundi : rien
    assert controls.send_report_if_due(mon)["due"] is False
    thu = datetime(2026, 12, 10, 7, 30, tzinfo=timezone.utc)                                           # jeudi 08:30 à Bruxelles
    assert controls.send_report_if_due(thu)["due"] is True and len(mailer.OUTBOX) == 1
    assert controls.send_report_if_due(thu + timedelta(hours=1))["due"] is False                       # créneau déjà servi
    assert controls.send_report_if_due(datetime(2026, 12, 11, 12, tzinfo=timezone.utc))["due"] is False
    controls.save_report_settings(["md@lifelive-motorsport.com"], 4, 9)                                # vendredi 09 h
    assert controls.send_report_if_due(datetime(2026, 12, 11, 8, 30, tzinfo=timezone.utc))["due"] is True


def test_report_subscription_api(monkeypatch):
    from starlette.testclient import TestClient
    from app.main import app
    _fresh(monkeypatch, "t5")
    c = TestClient(app)
    g = c.get("/api/admin/controls/report").json()
    assert g["day"] == 3 and g["hour"] == 8 and g["days"][3] == "jeudi"
    assert c.put("/api/admin/controls/report", json={"recipients": ["inconnu@exemple.com"], "day": 1, "hour": 7}).status_code == 400    # pas éligible
    mail = (g["candidates"] or [{"email": "anonymous"}])[0]["email"]
    if g["candidates"]:
        r = c.put("/api/admin/controls/report", json={"recipients": [mail], "day": 1, "hour": 7}).json()
        assert r["day"] == 1 and r["hour"] == 7 and r["recipients"] == [mail]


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


# ---- contrôles des factures --------------------------------------------------------------------------------------------------------------------

TAXES = {1: {"name": "21% G", "rate": 21.0, "pct": True, "incl": False, "country": "BE", "scope": "goods"},
         2: {"name": "21% S", "rate": 21.0, "pct": True, "incl": False, "country": "BE", "scope": "service"},
         3: {"name": "6% G", "rate": 6.0, "pct": True, "incl": False, "country": "BE", "scope": "goods"},
         4: {"name": "20% FR", "rate": 20.0, "pct": True, "incl": False, "country": "FR", "scope": "goods"}}


def inv(**k):
    base = {"id": 1, "name": "FACTU/1", "type": "in_invoice", "date": "2026-11-25", "partner": "Fourn", "partner_id": 7, "partner_country": "BE", "partner_vat": "", "untaxed": 100.0, "tax": 21.0,
            "total": 121.0, "typed_total": 0.0,
            "lines": [{"id": 10, "code": "604010", "account": "ACHATS XC", "subtotal": 100.0, "tax_ids": [1], "name": "Pièce", "kind": "goods"}]}
    base.update(k)
    return base


def inv_rules(m, history=None):
    return sorted({i["rule"] for i in controls.check_invoice(m, TAXES, history or {}, "BE")})


def test_clean_invoice_has_no_issue():
    assert inv_rules(inv()) == []
    assert inv_rules(inv(type="out_invoice", lines=[{"id": 10, "code": "700011", "account": "CA XC", "subtotal": 100.0, "tax_ids": [1], "name": "x", "kind": "goods"}])) == []


def test_old_and_unusual_accounts_on_both_directions():
    old = inv(lines=[{"id": 10, "code": "604099", "account": "old - ACHATS", "subtotal": 100.0, "tax_ids": [1], "name": "x", "kind": "goods"}])
    assert inv_rules(old) == ["old_account"]
    sale_on_expense = inv(type="out_invoice", lines=[{"id": 10, "code": "604010", "account": "ACHATS XC", "subtotal": 100.0, "tax_ids": [1], "name": "x", "kind": "goods"}])
    assert inv_rules(sale_on_expense) == ["unusual_class"]
    hist = {7: {"604020": 9, "604010": 1}}                                          # ce fournisseur est à 90 % sur 604020
    assert inv_rules(inv(), hist) == ["unusual_partner"]
    assert inv_rules(inv(), {7: {"604010": 9, "604020": 1}}) == []


def test_vat_rates_scope_and_country():
    two = inv(untaxed=200.0, tax=27.0, total=227.0, lines=[{"id": 1, "code": "604010", "account": "A", "subtotal": 100.0, "tax_ids": [1], "name": "a", "kind": "goods"},
                                                           {"id": 2, "code": "604010", "account": "A", "subtotal": 100.0, "tax_ids": [3], "name": "b", "kind": "goods"}])
    assert inv_rules(two) == ["vat_mixed"]
    assert inv_rules(inv(lines=[{"id": 10, "code": "604010", "account": "A", "subtotal": 100.0, "tax_ids": [2], "name": "x", "kind": "goods"}])) == ["vat_scope"]
    foreign = inv(partner_country="DE", tax=20.0, total=120.0, lines=[{"id": 10, "code": "604010", "account": "A", "subtotal": 100.0, "tax_ids": [4], "name": "x", "kind": "goods"}])
    assert "vat_country" in inv_rules(foreign)                                      # TVA française ni de l'émetteur (DE) ni de la société (BE)
    belgian_on_spanish_b2b = inv(type="out_invoice", partner_country="ES", partner_vat="ESB25515198", lines=[{"id": 10, "code": "700013", "account": "CA", "subtotal": 100.0, "tax_ids": [1], "name": "x", "kind": "goods"}])
    assert "vat_country" in inv_rules(belgian_on_spanish_b2b)


def test_totals_must_match():
    assert inv_rules(inv(total=130.0)) == ["total_mismatch"]
    assert inv_rules(inv(typed_total=99.0)) == ["total_mismatch"]
    assert inv_rules(inv(tax=10.0, total=110.0)) == ["total_mismatch"]               # TVA ≠ taux × base
    assert inv_rules(inv(untaxed=150.0, total=171.0)) == ["total_mismatch"]          # lignes ≠ total hors TVA


def test_failing_scan_does_not_resolve_its_findings(monkeypatch):
    from app import timesheets
    monkeypatch.setattr(controls, "_coll", timesheets.Coll("control_findings_test3"))

    class P:
        ok = True
        def analytic_lines(self, a, b):
            return []
        def invoice_audit(self, a, b):
            if not self.ok:
                raise RuntimeError("boom")
            return {"moves": [inv(total=130.0)], "taxes": TAXES, "history": {}, "company_country": "BE"}
    p = P()
    assert controls.run(p, date(2026, 11, 30))["open"] == 1
    p.ok = False
    r = controls.run(p, date(2026, 11, 30))
    assert r["errors"] and len(controls.findings("open")) == 1                       # l'anomalie reste ouverte : le contrôle était en panne


def test_deducted_deposit_line_is_not_a_total_mismatch():
    # facture INV/2026/01522 : 34 100 € - acompte 20 460 € = 13 640 €, TVA 0 %
    taxes = {9: {"name": "0% EX", "rate": 0.0, "pct": True, "incl": False, "country": "BE", "scope": None}}
    m = inv(type="out_invoice", untaxed=13640.0, tax=0.0, total=13640.0,
            lines=[{"id": 1, "code": "700010", "account": "CA XC Manufacturer", "subtotal": 34100.0, "tax_ids": [9], "name": "TN11", "kind": None},
                   {"id": 2, "code": "700010", "account": "CA XC Manufacturer", "subtotal": -20460.0, "tax_ids": [9], "name": "Acompte", "kind": None}])
    assert controls.check_invoice(m, taxes, {}, "BE") == []
    with_vat = inv(type="out_invoice", untaxed=13640.0, tax=2864.4, total=16504.4,
                   lines=[{"id": 1, "code": "700010", "account": "CA", "subtotal": 34100.0, "tax_ids": [1], "name": "a", "kind": None},
                          {"id": 2, "code": "700010", "account": "CA", "subtotal": -20460.0, "tax_ids": [1], "name": "acompte", "kind": None}])
    assert controls.check_invoice(with_vat, TAXES, {}, "BE") == []


def test_reverse_charge_tax_has_no_net_vat():
    # facture Shirtbox (Luxembourg) : « 21% EU M » = autoliquidation, TVA nette 0 sur 106 €
    taxes = {5: {"name": "21% EU M", "rate": 21.0, "pct": True, "incl": False, "net": 0.0, "country": "BE", "scope": None}}
    m = inv(partner_country="LU", untaxed=106.0, tax=0.0, total=106.0,
            lines=[{"id": 1, "code": "602040", "account": "FRAIS Historic Racing", "subtotal": 75.0, "tax_ids": [5], "name": "x", "kind": None},
                   {"id": 2, "code": "602020", "account": "FRAIS Modern Rally", "subtotal": 31.0, "tax_ids": [5], "name": "y", "kind": None}])
    assert controls.check_invoice(m, taxes, {}, "BE") == []
    wrong = dict(m, tax=22.26, total=128.26)                                         # TVA réellement facturée alors que la taxe l'annule
    assert [i["rule"] for i in controls.check_invoice(wrong, taxes, {}, "BE")] == ["total_mismatch"]
    unknown = {5: dict(taxes[5], net=None)}
    assert controls.check_invoice(m, unknown, {}, "BE") == []                       # effet net inconnu : on ne recalcule pas


def test_transport_line_with_service_vat_is_normal():
    taxes = {8: {"name": "0% EU S", "rate": 0.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "service"}}
    line = {"id": 1, "code": "700010", "account": "CA XC Manufacturer", "subtotal": 439.0, "tax_ids": [8], "name": "Engine on wooden pallet to Bulgaria", "kind": "goods", "pname": "[920001] Transport"}
    m = inv(type="out_invoice", partner_country="BG", partner_vat="BG207886006", untaxed=439.0, tax=0.0, total=439.0, lines=[line])
    rules = lambda mv: sorted({i["rule"] for i in controls.check_invoice(mv, taxes, {}, "BE")})
    assert "vat_scope" not in rules(m)                                                 # produit « Transport » : normal en TVA services
    part = dict(line, pname="[100] Pièce moteur", name="Pièce")
    assert "vat_scope" in rules(dict(m, lines=[part]))                                 # une vraie marchandise en TVA services reste signalée


def test_negative_discount_line_is_ignored_by_mixed_rate_rule():
    # facture Worldline : 94,94 € à 21 % et une réduction de -6,63 € à 0 %
    taxes = {1: TAXES[1], 5: {"name": "0% G", "rate": 0.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "goods"}}
    m = inv(untaxed=88.31, tax=19.94, total=108.25,
            lines=[{"id": 1, "code": "602012", "account": "FRAIS XC", "subtotal": 94.94, "tax_ids": [1], "name": "Formule", "kind": None},
                   {"id": 2, "code": "602012", "account": "FRAIS XC", "subtotal": -6.63, "tax_ids": [5], "name": "Réduction", "kind": None}])
    assert "vat_mixed" not in {i["rule"] for i in controls.check_invoice(m, taxes, {}, "BE")}
    two_positive = dict(m, lines=[dict(m["lines"][0]), dict(m["lines"][1], subtotal=6.63, tax_ids=[3])])
    assert "vat_mixed" in {i["rule"] for i in controls.check_invoice(two_positive, {**taxes, 3: TAXES[3]}, {}, "BE")}      # deux lignes positives à 21 % et 6 % (même compte et même nature) : toujours signalé


def test_general_expenses_journal_may_use_any_class_but_needs_analytic():
    # facture ONSS GE/2026/11/0003 : compte 454, journal « Purchase journal General Expenses », aucune imputation analytique
    line = {"id": 1, "code": "45400000", "account": "OFFICE NAT. DE LA SECURITE SOC.", "subtotal": 13764.10, "tax_ids": [], "name": "Provisions", "kind": None, "analytic": False}
    m = inv(journal="Purchase journal General Expenses", untaxed=13764.10, tax=0.0, total=13764.10, lines=[line])
    assert [i["rule"] for i in controls.check_invoice(m, {}, {}, "BE")] == ["missing_analytic"]         # plus de « classe inhabituelle », mais le manque d'analytique est signalé
    ok = inv(journal="Purchase journal General Expenses", untaxed=13764.10, tax=0.0, total=13764.10, lines=[dict(line, analytic=True)])
    assert controls.check_invoice(ok, {}, {}, "BE") == []
    in_normal_journal = inv(journal="Purchase journal", untaxed=13764.10, tax=0.0, total=13764.10, lines=[dict(line, analytic=True)])
    assert [i["rule"] for i in controls.check_invoice(in_normal_journal, {}, {}, "BE")] == ["unusual_class"]


def test_goods_and_services_may_have_different_vat_rates():
    # facture Edenred : chèques repas (marchandise, « 0% M ») et frais de gestion (service, « 21% S »)
    taxes = {1: {"name": "21% S", "rate": 21.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "service"},
             2: {"name": "0% M", "rate": 0.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "goods"},
             3: {"name": "6% S", "rate": 6.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "service"}}
    m = inv(untaxed=724.66, tax=11.06, total=735.72,
            lines=[{"id": 1, "code": "612040", "account": "Frais administratifs", "subtotal": 52.66, "tax_ids": [1], "name": "Manual", "kind": None},
                   {"id": 2, "code": "623003", "account": "Chèques repas", "subtotal": 672.0, "tax_ids": [2], "name": "Valeur faciale", "kind": None}])
    rules = lambda mv: {i["rule"] for i in controls.check_invoice(mv, taxes, {}, "BE")}
    assert "vat_mixed" not in rules(m)
    two_services = dict(m, lines=[m["lines"][0], dict(m["lines"][1], tax_ids=[3], code="612040", account="Frais administratifs")])
    assert "vat_mixed" in rules(two_services)                                       # deux taux différents sur des services : signalé


def test_service_typed_generic_product_with_goods_vat_is_not_flagged():
    # facture INV/2026/01524 : « Various (XC Parts) » (typé service dans Odoo) vendu avec « 0% EU M » (marchandises) : correct
    taxes = {7: {"name": "0% EU M", "rate": 0.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "goods"}}
    m = inv(type="out_invoice", partner_country="NL", partner_vat="NL862071641B01", untaxed=4000.0, tax=0.0, total=4000.0,
            lines=[{"id": 1, "code": "700010", "account": "CA XC Manufacturer", "subtotal": 4000.0, "tax_ids": [7], "name": "Sale of a used Yamaha MT09", "kind": "service", "pname": "Various (XC Parts)", "analytic": True}])
    assert "vat_scope" not in {i["rule"] for i in controls.check_invoice(m, taxes, {}, "BE")}


def test_transport_product_with_goods_vat_is_flagged():
    # facture INV/2026/01476 : « [920001] Transport » facturé en TVA « M » (marchandises) au lieu de « S »
    taxes = {7: {"name": "0% EU M", "rate": 0.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "goods"},
             8: {"name": "0% EU S", "rate": 0.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "service"}}

    def facture(pname, tax, desc="x"):
        return inv(type="out_invoice", partner_country="SK", partner_vat="SK2022372264", untaxed=189.49, tax=0.0, total=189.49,
                   lines=[{"id": 1, "code": "700010", "account": "CA XC Manufacturer", "subtotal": 189.49, "tax_ids": [tax], "name": desc, "kind": "goods", "pname": pname, "analytic": True}])
    rules = lambda mv: {i["rule"] for i in controls.check_invoice(mv, taxes, {}, "BE")}
    assert "vat_scope" in rules(facture("[920001] Transport", 7))                      # transport en TVA M : signalé
    assert "vat_scope" not in rules(facture("[920001] Transport", 8))                  # TVA S : correct
    assert "vat_scope" not in rules(facture("Various (XC Parts)", 7, "Transport for the anti roll bar"))   # produit générique : seule la description parle de transport, on ne signale pas


def test_different_rates_on_different_accounts_are_normal():
    # facture Deroanne : eau (623005, 6 %) et papier (612020, 21 %) : comptes différents, taux différents = normal
    taxes = {1: TAXES[1], 3: TAXES[3]}
    m = inv(untaxed=309.8, tax=28.85, total=338.65,
            lines=[{"id": 1, "code": "623005", "account": "Frais de cantine", "subtotal": 241.44, "tax_ids": [3], "name": "Eau", "kind": None},
                   {"id": 2, "code": "612020", "account": "Fournitures de bureau", "subtotal": 68.36, "tax_ids": [1], "name": "Papier", "kind": None}])
    assert "vat_mixed" not in {i["rule"] for i in controls.check_invoice(m, taxes, {}, "BE")}
    same = dict(m, lines=[m["lines"][0], dict(m["lines"][1], code="623005")])
    assert "vat_mixed" in {i["rule"] for i in controls.check_invoice(same, taxes, {}, "BE")}        # même compte, deux taux : signalé


def test_fuel_card_issuer_has_vat_of_several_countries():
    # facture DKV : plein dans plusieurs pays, TVA 17 / 20 / 21 / 22 % sur le même compte
    taxes = {1: {"name": "17% LU", "rate": 17.0, "pct": True, "incl": False, "net": 1.0, "country": "LU", "scope": None},
             2: {"name": "20% FR", "rate": 20.0, "pct": True, "incl": False, "net": 1.0, "country": "FR", "scope": None},
             3: {"name": "21% BE", "rate": 21.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": None}}
    lines = [{"id": i, "code": "615000", "account": "Carburant", "subtotal": 100.0, "tax_ids": [i], "name": "plein", "kind": None} for i in (1, 2, 3)]
    m = inv(partner="DKV Euro Service GmbH + Co. KG", partner_country="DE", untaxed=300.0, tax=58.0, total=358.0, lines=lines)
    rules = lambda mv: {i["rule"] for i in controls.check_invoice(mv, taxes, {}, "BE")}
    assert "vat_mixed" not in rules(m) and "vat_country" not in rules(m)
    other = dict(m, partner="Fournisseur quelconque")                                   # même facture chez un autre fournisseur, mais taxes de pays différents sur un même compte : normal aussi
    assert "vat_mixed" not in rules(other)


def test_unusual_partner_rule_is_for_suppliers_on_the_current_chart_only():
    hist = {7: {"604020": 9, "604010": 1}}
    assert [i["rule"] for i in controls.check_invoice(inv(), TAXES, hist, "BE")] == ["unusual_partner"]            # fournisseur : signalé
    sale = inv(type="out_invoice", lines=[{"id": 10, "code": "700013", "account": "CA XC Goldspeed EAX", "subtotal": 100.0, "tax_ids": [1], "name": "x", "kind": None}])
    assert "unusual_partner" not in {i["rule"] for i in controls.check_invoice(sale, TAXES, {7: {"70010000": 6, "700010": 1}}, "BE")}   # client : jamais (et ancien plan à 8 chiffres)
    assert "unusual_partner" not in {i["rule"] for i in controls.check_invoice(inv(), TAXES, {7: {"60402000": 9}}, "BE")}               # ancien code à 8 chiffres : ignoré


def test_unusual_partner_ignores_cost_type_within_the_same_bu():
    # M-Racing : sous-traitant habituellement en 603040 (sous-traitance Historic Racing) qui refacture ses frais en 602040 : même BU, normal
    taxes = TAXES
    hist = {7: {"603040": 15, "602040": 1}}
    m = inv(lines=[{"id": 10, "code": "602040", "account": "FRAIS Historic Racing", "subtotal": 100.0, "tax_ids": [1], "name": "Transport", "kind": None, "analytic": True}])
    assert "unusual_partner" not in {i["rule"] for i in controls.check_invoice(m, taxes, hist, "BE")}
    other_bu = inv(lines=[{"id": 10, "code": "602020", "account": "FRAIS Modern Rally", "subtotal": 100.0, "tax_ids": [1], "name": "x", "kind": None, "analytic": True}])
    assert "unusual_partner" in {i["rule"] for i in controls.check_invoice(other_bu, taxes, hist, "BE")}      # autre BU que d'habitude : signalé


def test_zero_rate_exemption_line_does_not_count_as_a_different_rate():
    # facture Engie : électricité à 21 % et « exonération art. 28 du code TVA » à 0 %, même compte 612013
    taxes = {1: {"name": "21% S", "rate": 21.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "service"},
             2: {"name": "0% S", "rate": 0.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "service"},
             3: {"name": "6% S", "rate": 6.0, "pct": True, "incl": False, "net": 1.0, "country": "BE", "scope": "service"}}
    line = lambda i, sub, t: {"id": i, "code": "612013", "account": "Électricité", "subtotal": sub, "tax_ids": [t], "name": "Électricité", "kind": None, "analytic": True}
    m = inv(journal="Purchase journal General Expenses", untaxed=1085.77, tax=227.59, total=1313.36, lines=[line(1, 1083.76, 1), line(2, 2.01, 2)])
    rules = lambda mv: {i["rule"] for i in controls.check_invoice(mv, taxes, {}, "BE")}
    assert "vat_mixed" not in rules(m)
    assert "vat_mixed" in rules(dict(m, lines=[line(1, 1083.76, 1), line(2, 2.01, 3)]))                  # 21 % et 6 % sur le même compte : signalé


def test_disabled_rules_are_filtered_from_the_scan(monkeypatch):
    from app import settings
    taxes = {1: TAXES[1], 3: TAXES[3]}
    m = inv(untaxed=200.0, tax=27.0, total=227.0, lines=[{"id": 1, "code": "602040", "account": "FRAIS", "subtotal": 100.0, "tax_ids": [1], "name": "a", "kind": None, "analytic": True},
                                                          {"id": 2, "code": "602040", "account": "FRAIS", "subtotal": 100.0, "tax_ids": [3], "name": "b", "kind": None, "analytic": True}])
    data = {"moves": [m], "taxes": taxes, "history": {}, "company_country": "BE"}
    monkeypatch.setattr(settings, "CONTROL_DISABLED_RULES", ["vat_mixed"])
    assert "vat_mixed" not in {i["rule"] for i in controls.find_invoice_issues(data)}
    monkeypatch.setattr(settings, "CONTROL_DISABLED_RULES", ["none"])
    assert "vat_mixed" in {i["rule"] for i in controls.find_invoice_issues(data)}


def test_controls_page_is_grantable_by_category(monkeypatch):
    """Gérer › Contrôles Odoo : le Super User la coche pour une catégorie (ex. Office Manager) ; sans la case, 403."""
    from starlette.testclient import TestClient
    from app import settings, users
    from app.main import app
    c = TestClient(app)

    def as_category(pages):
        monkeypatch.setattr(settings, "XC_ONLY_EMAILS", [])                              # le Super User règle la catégorie…
        users.invalidate()
        assert c.put("/api/users", json={"categories": [{"id": "xc", "name": "Office Manager", "pages": pages}], "users": []}).status_code == 200
        monkeypatch.setattr(settings, "XC_ONLY_EMAILS", ["anonymous"])                   # … puis la démonstration ouvre Logbook avec cette catégorie
        users.invalidate()
    as_category(["staff/people"])
    assert c.get("/api/admin/controls").status_code == 403                               # catégorie sans la page : refusé
    assert c.post("/api/admin/controls/run").status_code == 403
    as_category(["staff/people", "gerer/controls"])
    assert c.get("/api/session").json()["pages"] == ["gerer/controls", "staff/people"]
    assert c.get("/api/admin/controls").status_code == 200                               # page cochée : ouvert
    assert c.post("/api/admin/controls/run").status_code == 200
    assert c.get("/api/admin/history").status_code == 403                                # les autres pages d'administration restent fermées
    monkeypatch.setattr(settings, "XC_ONLY_EMAILS", [])
    users.invalidate()
    users.store().put([], "t"); users.invalidate()


def test_staff_costs_readable_by_granted_category(monkeypatch):
    """Gérer › Coûts du personnel : une catégorie qui a coché une page « staff/… » lit /api/staff (sans modifier) ; sans case, c'est « restreint »."""
    from starlette.testclient import TestClient
    from app import settings, users
    from app.main import app
    c = TestClient(app)

    def as_category(pages):
        monkeypatch.setattr(settings, "XC_ONLY_EMAILS", [])
        users.invalidate()
        assert c.put("/api/users", json={"categories": [{"id": "xc", "name": "Finance", "pages": pages}], "users": []}).status_code == 200
        monkeypatch.setattr(settings, "XC_ONLY_EMAILS", ["anonymous"])
        users.invalidate()
    from app import adjustments
    as_category(["overview/nm"])
    monkeypatch.setattr(adjustments, "can_edit", lambda u: False)                          # démonstration sans authentification : tout le monde éditerait ; on simule un non-administrateur
    monkeypatch.setattr(adjustments, "can_reference", lambda u: False)
    assert c.get("/api/staff").json().get("restricted") is True
    as_category(["overview/nm", "staff/xc"])
    j = c.get("/api/staff").json()
    assert not j.get("restricted") and j["can_edit"] is False and j["can_save"] is False
    assert c.get("/api/staff/accounting?year=2026").status_code != 403
    assert c.put("/api/staff", json={"data": {}, "base": None}).status_code in (403, 422)    # jamais la modification
    monkeypatch.setattr(settings, "XC_ONLY_EMAILS", [])
    users.invalidate()
    users.store().put([], "t"); users.invalidate()


def test_mail_sender_has_a_display_name(monkeypatch):
    from app import gauth
    sent = {}
    class R:
        status_code = 200
    class S:
        def post(self, url, json=None, timeout=0):
            import base64
            sent["raw"] = base64.urlsafe_b64decode(json["raw"]).decode()
            return R()
    monkeypatch.setattr(mailer, "enabled", lambda: True)
    monkeypatch.setattr(gauth, "session", lambda scopes: S())
    monkeypatch.setattr(settings, "GOOGLE_DELEGATED_USER", "logbook@lifelive-motorsport.com")
    mailer.send("a@b.c", "Sujet", "Corps")
    assert "logbook@lifelive-motorsport.com" in sent["raw"] and "Lifelive Motorsport" in sent["raw"].split("From:")[1].split("\n")[0] or "=?utf-8?" in sent["raw"].split("From:")[1].split("\n")[0]
