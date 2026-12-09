import json
import subprocess
from pathlib import Path

JS = Path(__file__).resolve().parents[2] / "frontend" / "staffcalc.js"


def run(expr: str):
    out = subprocess.run(["node", "-e", f"const SC=require('{JS}');console.log(JSON.stringify({expr}))"], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def test_employee_costs_annualisation_daily_and_hourly():
    p = {"brut_override": None, "patronal_pct": 25, "monthly_other": 100, "fte": 100, "hours_week": 38,
         "payslips": [{"month": "2026-01", "brut": 3000, "patronal": 600}, {"month": "2026-02", "brut": 4000, "patronal": 1400}],
         "extras": [{"monthly": 300}, {"monthly": 50}]}
    r = run(f"SC.employeeCosts({json.dumps(p)}, {{annual_factor: 13.92, days_per_year: 220}}, 0, 2026)")
    assert r["brut"] == 3500 and r["patronal"] == 1000                                   # moyenne des fiches de salaire de l'année : brut et cotisations réelles
    assert round(r["remunAnnual"], 2) == round(4500 * 13.92, 2) == 62640
    assert r["recurringAnnual"] == 1200 and r["extrasAnnual"] == 4200
    assert r["annual"] == 62640 + 1200 + 4200 and round(r["monthly"], 2) == round(68040 / 12, 2)
    assert round(r["daily"], 2) == round(68040 / 220, 2) and round(r["hourly"], 2) == round(68040 / 220 / 7.6, 2)


def test_reference_is_the_average_of_this_years_salary_payslips_never_a_manual_value():
    # Une valeur « brut de référence » encore stockée est ignorée dès qu'il existe une fiche de salaire ; cotisations : celles des fiches (réelles), sinon estimées fiche par fiche.
    cp = {"annual_factor": 13.92, "days_per_year": 220}
    p = {"brut_override": 2000, "patronal_pct": 25, "monthly_other": 0, "fte": 50, "hours_week": 38, "extras": [],
         "payslips": [{"month": "2025-12", "brut": 9000, "patronal": 9}, {"month": "2026-01", "brut": 3000, "patronal": 700}, {"month": "2026-02", "brut": 3200}, {"month": "2026-03", "kind": "bonus", "brut": 9999, "patronal": 1}]}
    r = run(f"SC.employeeCosts({json.dumps(p)}, {json.dumps(cp)}, 0, 2026)")
    assert r["brut"] == 3100 and r["patronal"] == (700 + 3200 * 0.25) / 2 and r["provisional"] is False     # 2025 et la prime ne comptent pas ; la 2e fiche sans cotisations : estimée à 25 %
    assert r["ref"]["n"] == 2 and r["ref"]["from"] == "2026-01" and r["ref"]["to"] == "2026-02" and r["ref"]["estimated"] == 1
    assert round(r["daily"], 2) == round((3100 + 750) * 13.92 / 110, 2)                  # mi-temps : 110 jours
    r = run(f"SC.employeeCosts({json.dumps(p)}, {json.dumps(cp)}, 0, 2027)")              # début d'année : aucune fiche de 2027, on prend la dernière fiche de salaire
    assert r["brut"] == 3200 and r["refMonth"] == "2026-02"
    p["payslips"] = [{"month": "2026-05", "kind": "bonus", "brut": 9999, "patronal": 1}]  # sans fiche de salaire : brut provisoire saisi
    r = run(f"SC.employeeCosts({json.dumps(p)}, {json.dumps(cp)}, 0, 2026)")
    assert r["brut"] == 2000 and r["patronal"] == 500 and r["provisional"] is True


def test_independent_allocation_and_payroll_by_month():
    ind = run("SC.independentCosts({extras:[{monthly:200}], fte:100, hours_week:38}, {annual_factor:13.92, days_per_year:220}, 30000, 6)")
    assert ind["invoicedMonthlyAvg"] == 5000 and ind["invoicedAnnual"] == 60000 and ind["annual"] == 62400
    assert ind["realYtd"] == 30000 + 200 * 6                                              # réel à ce jour, sans projection
    four = run("SC.independentCosts({extras:[], fte:100, hours_week:38}, {annual_factor:13.92, days_per_year:220}, 19553.98, 4)")
    assert round(four["annual"], 2) == round(19553.98 / 4 * 12, 2)                        # 4 factures sur 4 mois, projetées sur 12
    a = run("SC.allocate(100000, {XC: 60, HISTORIC_RACING: 10, SHARED: 20})")
    assert a["XC"] == 60000 and a["HISTORIC_RACING"] == 10000 and a["SHARED"] == 20000 and a["UNALLOCATED"] == 10000 and a["pct"] == 90
    m = run("SC.payrollByMonth([{kind:'salarie', patronal_pct:25, payslips:[{month:'2026-01', brut:1000},{month:'2026-02', brut:1000, patronal:300}]},"
            "{kind:'independant', payslips:[{month:'2026-01', brut:5000}]}])")
    assert m == {"2026-01": 1250, "2026-02": 1300}
    m2 = run("SC.payrollByMonth([{kind:'salarie', patronal_pct:25, payslips:[{month:'2026-01', brut:1000}]},{kind:'salarie', in_payroll:false, payslips:[{month:'2026-01', brut:5000}]}])")
    assert m2 == {"2026-01": 1250}                                                       # gérant exclu du contrôle 620/621


def test_person_factor_overrides_global_factor():
    p = {"brut_override": 3000, "patronal_pct": 0, "factor": 12, "monthly_other": 0, "fte": 100, "hours_week": 38, "payslips": [], "extras": []}
    r = run(f"SC.employeeCosts({json.dumps(p)}, {{annual_factor: 13.92, days_per_year: 220}})")
    assert r["factor"] == 12 and r["remunAnnual"] == 36000
    p["factor"] = None
    assert run(f"SC.employeeCosts({json.dumps(p)}, {{annual_factor: 13.92, days_per_year: 220}})")["remunAnnual"] == 3000 * 13.92


def test_adjusted_cost_uses_billable_rate_and_hours_ratio():
    p = {"brut_override": 3000, "patronal_pct": 0, "factor": 12, "monthly_other": 0, "fte": 100, "hours_week": 40, "billable_pct": 50, "hours_pct": 120, "payslips": [], "extras": []}
    r = run(f"SC.employeeCosts({json.dumps(p)}, {{annual_factor: 13.92, days_per_year: 220}})")
    assert round(r["adjFactor"], 4) == 0.6 and round(r["hourlyAdj"], 4) == round(r["hourly"] / 0.6, 4)         # 50 % facturable, 120 % de temps presté
    assert round(r["dailyAdj"], 2) == round(r["daily"] / 0.6, 2)
    p.pop("billable_pct"); p.pop("hours_pct")
    r = run(f"SC.employeeCosts({json.dumps(p)}, {{annual_factor: 13.92, days_per_year: 220}})")
    assert r["adjFactor"] == 1 and r["hourlyAdj"] == r["hourly"]


def test_employee_real_cost_to_date_sums_slips_and_recurring_costs_of_worked_months():
    p = {"patronal_pct": 30, "monthly_other": 100, "extras": [{"monthly": 50}],
         "payslips": [{"month": "2026-01", "brut": 3000, "patronal": 1000}, {"month": "2026-02", "brut": 3000}, {"month": "2025-12", "brut": 9999}]}
    r = run(f"SC.employeeRealYtd({json.dumps(p)}, 2026, 400)")
    assert r["months"] == 2 and r["real"] == 4000 + 3900 + (100 + 50) * 2 + 400                        # fiche 1 (patronal réel) + fiche 2 (patronal estimé 30 %) + récurrents + cotisations du gérant


def test_vacation_pay_and_bonus_count_in_real_cost_but_not_in_reference_or_months():
    p = {"patronal_pct": 25, "monthly_other": 100, "fte": 100, "hours_week": 38, "extras": [], "brut_override": None,
         "payslips": [{"month": "2026-05", "brut": 3000}, {"month": "2026-05", "kind": "vacation", "brut": 2000, "patronal": 500},
                      {"month": "2026-12", "brut": 3000}, {"month": "2026-12", "kind": "bonus", "brut": 3000}]}
    r = run(f"SC.employeeRealYtd({json.dumps(p)}, 2026)")
    assert r["months"] == 2                                                                 # deux mois de salaire : les coûts récurrents ne sont pas comptés pour le pécule ni la prime
    assert r["real"] == 3750 + 2500 + 3750 + 3750 + 100 * 2                                 # toutes les fiches (patronal estimé à 25 % sauf si connu)
    c = run(f"SC.employeeCosts({json.dumps(p)}, {{annual_factor: 13.92, days_per_year: 220}})")
    assert c["brut"] == 3000                                                                # le brut de référence vient du dernier salaire, pas de la prime
    m = run(f"SC.payrollByMonth([{{kind:'salarie', patronal_pct:25, payslips:{json.dumps(p['payslips'])}}}])")
    assert m["2026-12"] == 3750 + 3750 and m["2026-05"] == 3750 + 2500                      # le contrôle comptable additionne les fiches du mois


def test_reference_average_excludes_the_incomplete_entry_and_exit_months():
    cp = {"annual_factor": 13.92, "days_per_year": 220}
    base = {"patronal_pct": 25, "monthly_other": 0, "fte": 100, "hours_week": 38, "extras": [],
            "payslips": [{"month": "2026-03", "brut": 1000, "patronal": 300}, {"month": "2026-04", "brut": 3000, "patronal": 900}, {"month": "2026-05", "brut": 3200, "patronal": 1000}]}
    r = run(f"SC.employeeCosts({json.dumps({**base, 'start': '2026-03-09'})}, {json.dumps(cp)}, 0, 2026)")
    assert r["brut"] == 3100 and r["patronal"] == 950 and r["ref"]["excluded"] == ["2026-03"]          # entrée le 9 mars : mars (incomplet) exclu
    r = run(f"SC.employeeCosts({json.dumps({**base, 'start': '2026-03-01'})}, {json.dumps(cp)}, 0, 2026)")
    assert abs(r["brut"] - (1000 + 3000 + 3200) / 3) < 1e-9 and r["ref"]["excluded"] == []                 # entrée le 1er : mois complet, compté
    r = run(f"SC.employeeCosts({json.dumps({**base, 'start': '2026-01-01', 'end': '2026-05-15'})}, {json.dumps(cp)}, 0, 2026)")
    assert r["ref"]["excluded"] == ["2026-05"] and r["brut"] == 2000                                    # sortie le 15 mai : mai exclu
    one = {**base, "payslips": [{"month": "2026-03", "brut": 1000, "patronal": 300}], "start": "2026-03-09"}
    r = run(f"SC.employeeCosts({json.dumps(one)}, {json.dumps(cp)}, 0, 2026)")
    assert r["brut"] == 1000 and r["ref"]["excluded"] == []                                             # rien d'autre : on garde la seule fiche


def test_presence_fraction_of_the_year_from_entry_and_exit_dates():
    def f(p, year=2026):
        return run(f"SC.presence({json.dumps(p)}, {year})")
    assert f({"active": True}) == 1 and f({"active": True, "start": "2025-01-20"}) == 1                  # présent toute l'année
    assert abs(f({"active": True, "start": "2026-07-02"}) - 183 / 365) < 1e-9                             # entrée en cours d'année : du 2 juillet au 31 décembre
    assert abs(f({"active": False, "start": "2025-09-01", "end": "2026-09-25"}) - 268 / 365) < 1e-9      # sortie : du 1er janvier au 25 septembre
    assert f({"active": True, "start": "2027-01-05"}) == 0 and f({"active": False, "end": "2025-12-31"}) == 0
    slips = [{"month": "2026-01", "brut": 1}, {"month": "2026-06", "brut": 1}]
    assert abs(f({"active": False, "payslips": slips}) - 181 / 365) < 1e-9                                # inactive sans date de sortie : fin du mois de la dernière fiche (30 juin)
    assert f({"active": False, "payslips": []}) == 0                                                      # inactive sans date ni fiche : absente
