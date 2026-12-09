"""Lecture du PDF de paie du secrétariat social : PDF de synthèse fabriqué avec la mise en page réelle (colonnes repérées par la position de leurs titres)."""
import base64
import json
import subprocess
from pathlib import Path

import pymupdf

from app import payroll_pdf

SC = Path(__file__).resolve().parents[2] / "frontend" / "staffcalc.js"


def _page(doc, name, title, row1, row2, start=None, period="01/10/2026 31/10/2026"):
    p = doc.new_page(width=595, height=842)
    def put(x, top, s):
        p.insert_text((x, top + 8), s, fontsize=8)
    put(35, 20, "LOHNABRECHNUNG")
    put(100, 40, period)
    put(303, 97, "Herrn " + name)
    put(35, 540, "Mitteilung.")
    put(35, 552, title)
    for x, s in ((48, "BRUTTO"), (103, "BRUTTO"), (133, "LSS"), (168, "ERHÖHTES"), (243, "LSS"), (310, "LSS"), (368, "NICHT"), (390, "LSS"), (427, "STEUERBAR"), (500, "BERUF")):
        put(x, 573, s)
    for x, s in ((174, "BRUTTO"), (226, "ARBEITNEHMER"), (295, "ARBEITGEBER"), (495, "STEUERVORABZUG")):
        put(x, 585, s)
    for x, s in row1:
        put(x, 597, s)
    if start:
        put(60, 700, "Eintrittsdatum")
        put(300, 700, start)
    for x, s in ((31, "NICHT"), (54, "STEUERB.+"), (98, "NICHT"), (120, "STEUERB.-"), (176, "NETTO"), (230, "NATURAL"), (495, "NETTO")):
        put(x, 622, s)
    for x, s in row2:
        put(x, 644, s)


def _pdf():
    d = pymupdf.open()
    _page(d, "DUPONT MARIE ANNE", "LOHN 10/2026",
          [(52, "2500,00"), (115, "2500,00"), (176, "2700,00"), (245, "326,00"), (311, "900,00"), (382, "0,00"), (434, "2100,00"), (511, "410,00")],
          [(56, "500,00"), (126, "20,00"), (176, "2000,00")], start="05/01/2026")
    _page(d, "MARTIN PIERRE", "LOHN 10/2026",                                                    # une part non soumise à l'ONSS
          [(52, "2000,00"), (115, "2000,00"), (176, "2160,00"), (245, "290,00"), (311, "750,00"), (382, "300,00"), (434, "2050,00")],
          [(56, "40,00"), (126, "15,00"), (176, "1800,00")])
    _page(d, "LAMBERT SOPHIE", "LOHN 10/2026",                                                    # pas de « brut majoré » : la colonne vide ne décale rien
          [(52, "4000,00"), (115, "4000,00"), (245, "520,00"), (311, "380,00"), (382, "0,00"), (434, "3400,00")],
          [(56, "500,00"), (126, "60,00"), (176, "2900,00")])
    _page(d, "MOREAU LUC", "LOHN 10/2026", [(374, "4500,00"), (434, "4500,00")], [(56, "100,00"), (126, "15,00"), (176, "3000,00")])      # gérant : tout hors ONSS
    _page(d, "PETIT JEAN", "Jahresendprämie 2026",
          [(52, "2200,00"), (115, "2200,00"), (176, "2380,00"), (245, "300,00"), (311, "800,00"), (382, "0,00"), (434, "1900,00")],
          [(56, "0,00"), (126, "15,00"), (176, "1100,00")], period="01/12/2026 31/12/2026")
    _page(d, "ROUX CLAIRE", "Urlaubsgeld 2026",                                                       # pécule : « BRUTTO » vide, brut dans « BRUTTO LSS » + part hors ONSS, aucune cotisation patronale sur la fiche
          [(115, "3000,00"), (245, "400,00"), (382, "250,00"), (434, "2800,00")], [(66, "0,00"), (131, "0,00"), (176, "1600,00")], period="01/06/2026 30/06/2026")
    return d.tobytes()


def test_parse_pages_columns_kinds_and_pdf_split():
    r = payroll_pdf.parse(_pdf())
    by = {x["name"]: x for x in r["rows"]}
    m = by["DUPONT MARIE ANNE"]
    assert (m["kind"], m["month"], m["brut"], m["patronal"], m["net"]) == ("regular", "2026-10", 2500.00, 900.00, 2000.0)
    a = by["MARTIN PIERRE"]
    assert a["brut"] == 2300.0 and a["non_lss"] == 300.0 and a["patronal"] == 750.0      # brut = brut ONSS + part non soumise
    d = by["LAMBERT SOPHIE"]
    assert d["brut"] == 4000.0 and d["patronal"] == 380.0 and d["net"] == 2900.0           # colonne vide : rien ne se décale
    g = by["MOREAU LUC"]
    assert g["brut"] == 4500.0 and g["patronal"] == 0 and g["net"] == 3000.0
    b = by["PETIT JEAN"]
    assert (b["kind"], b["month"], b["brut"], b["net"]) == ("bonus", "2026-12", 2200.0, 1100.0)     # prime de fin d'année : mois lu dans la période
    v = by["ROUX CLAIRE"]
    assert (v["month"], v["brut"], v["non_lss"], v["patronal"], v["net"]) == ("2026-06", 3250.0, 250.0, 0.0, 1600.0)      # 3 000 (soumis) + 250 (hors ONSS)
    assert m["start"] == "2026-01-05" and a["start"] is None                                 # date d'entrée lue sur la fiche quand elle y figure
    one = pymupdf.open(stream=base64.b64decode(m["pdf"]), filetype="pdf")
    assert one.page_count == 1 and "DUPONT" in one[0].get_text()                            # la page de la personne, seule


def test_parse_rejects_other_files():
    import pytest
    with pytest.raises(ValueError):
        payroll_pdf.parse(b"pas un pdf")
    d = pymupdf.open()
    d.new_page().insert_text((50, 50), "autre document")
    with pytest.raises(ValueError):
        payroll_pdf.parse(d.tobytes())


def test_staff_payroll_parse_route_needs_a_pdf():
    from starlette.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    r = c.post("/api/staff/payroll/parse", content=_pdf(), headers={"Content-Type": "application/pdf"})
    assert r.status_code == 200 and len(r.json()["rows"]) == 6
    assert c.post("/api/staff/payroll/parse", content=b"x", headers={"Content-Type": "application/pdf"}).status_code == 422


def test_match_person_by_name_tokens():
    people = [{"id": "a", "name": "Marie Dupont"}, {"id": "b", "name": "Luc Moreau"}, {"id": "c", "name": "Pierre Martin"}, {"id": "d", "name": "Élodie Durand-Leroy"}]
    def m(n):
        out = subprocess.run(["node", "-e", f"const SC=require('{SC}');const p=SC.matchPerson({json.dumps(people)}, {json.dumps(n)});console.log(JSON.stringify(p && p.id))"], capture_output=True, text=True, check=True).stdout
        return json.loads(out)
    assert m("DUPONT MARIE ANNE") == "a"
    assert m("MOREAU LUC") == "b" and m("MARTIN PIERRE") == "c"
    assert m("DURAND-LEROY ELODIE") == "d"                                                 # accents et tirets sans importance
    assert m("INCONNU PAUL") is None
