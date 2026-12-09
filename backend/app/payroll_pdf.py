"""Lecture du PDF de paie du secrétariat social (« LOHNABRECHNUNG », une page par personne) pour pré-remplir les fiches de paie de Coûts du personnel › Données source.

Lecture seule : rien n'est écrit ici, `parse()` renvoie des lignes (brut, cotisations patronales, net, page PDF découpée) que l'écran présente pour confirmation.
Les colonnes du bloc « Mitteilung » sont repérées par la position de leurs titres (une colonne vide, comme « ERHÖHTES BRUTTO » d'un employé, ne décale rien)."""
from __future__ import annotations

import base64
import io
import re
import zipfile

NUM = re.compile(r"^-?\d{1,3}(?:\.\d{3})*,\d{2}$|^-?\d+,\d{2}$")
# Positions habituelles (centres des chiffres) si les titres ne sont pas retrouvés
DEFAULT_COLS = {"brut": 67, "brut_lss": 130, "erh": 191, "lss_ee": 257, "lss_er": 326, "non_lss": 390, "steuerbar": 449, "bsv": 521}


def _num(s: str) -> float:
    return float(s.replace(".", "").replace(",", "."))


def _cx(w) -> float:
    return (w[0] + w[2]) / 2


def _columns(words: list, y0: float) -> dict[str, float]:
    """Centres des colonnes d'après la ligne de titres (y0 = ligne « ERHÖHTES »)."""
    line = sorted((w for w in words if abs(w[1] - y0) < 3), key=lambda w: w[0])
    line2 = [w for w in words if 8 < w[1] - y0 < 16]
    cols = dict(DEFAULT_COLS)
    brut = [w for w in line if w[4] == "BRUTTO"]
    lss = [w for w in line if w[4] == "LSS"]
    try:
        if len(brut) >= 2:
            cols["brut"] = _cx(brut[0]) + 5
            cols["brut_lss"] = (_cx(brut[1]) + _cx(lss[0])) / 2 + 2
        for w in line:
            if w[4] == "ERHÖHTES":
                cols["erh"] = _cx(w) + 4
            if w[4] == "STEUERBAR":
                cols["steuerbar"] = _cx(w)
        for w in line2:
            if w[4] == "ARBEITNEHMER":
                cols["lss_ee"] = _cx(w) + 7
            if w[4] == "ARBEITGEBER":
                cols["lss_er"] = _cx(w) + 9
            if w[4] == "STEUERVORABZUG":
                cols["bsv"] = _cx(w) + 7
        if len(lss) >= 4:
            cols["non_lss"] = (_cx([w for w in line if w[4] == "NICHT"][0]) + _cx(lss[-1])) / 2 + 3
    except Exception:
        pass
    return cols


def _nearest(cols: dict[str, float], x: float, tol: float = 30) -> str | None:
    k = min(cols, key=lambda c: abs(cols[c] - x))
    return k if abs(cols[k] - x) <= tol else None


def _parse_page(page) -> dict | None:
    words = page.get_text("words")
    text = page.get_text("text")
    if "Mitteilung" not in text:
        return None
    herr = next((w for w in words if w[4] in ("Herrn", "Herr", "Frau")), None)
    name = ""
    if herr:
        name = " ".join(w[4] for w in sorted((w for w in words if abs(w[1] - herr[1]) < 3 and w[0] > herr[2]), key=lambda w: w[0])).strip()
    title_m = re.search(r"Mitteilung\.?\s*\n\s*([^\n]+)", text)
    title = (title_m.group(1).strip() if title_m else "")
    period = re.search(r"(\d{2})/(\d{2})/(\d{4})\s+(\d{2})/(\d{2})/(\d{4})", text)
    month = None
    kind = None
    m = re.search(r"LOHN\s+(\d{2})/(\d{4})", title, re.I)
    if m:
        kind, month = "regular", f"{m.group(2)}-{m.group(1)}"
    else:
        if re.search(r"jahresend", title, re.I):
            kind = "bonus"
        elif re.search(r"urlaubsgeld|ferienlohn|urlaubsprämie|vacances", title, re.I):
            kind = "vacation"
        if period:
            month = f"{period.group(6)}-{period.group(5)}"
    erh = next((w for w in words if w[4] == "ERHÖHTES"), None)
    vals = {k: None for k in DEFAULT_COLS}
    net = None
    if erh:
        cols = _columns(words, erh[1])
        nat = next((w for w in words if w[4] == "NATURAL"), None)
        row1_end = (nat[1] - 8) if nat else erh[1] + 45
        for w in words:
            if NUM.match(w[4]) and erh[1] + 16 < w[1] < row1_end:
                k = _nearest(cols, _cx(w))
                if k:
                    vals[k] = _num(w[4])
        if nat:
            nettow = next((w for w in words if w[4] == "NETTO" and abs(w[1] - nat[1]) < 4), None)
            if nettow:
                row2 = [w for w in words if NUM.match(w[4]) and nat[1] + 10 < w[1] < nat[1] + 40]
                cand = min(row2, key=lambda w: abs(_cx(w) - _cx(nettow)), default=None)
                if cand is not None and abs(_cx(cand) - _cx(nettow)) < 25:
                    net = _num(cand[4])
    # Date d'entrée imprimée sur la fiche (« Eintrittsdatum 05/01/2026 », à défaut « Beschäftigung: 05/01/2026 »)
    start = None
    for pat in (r"Eintrittsdatum\s*(\d{2})/(\d{2})/(\d{4})", r"Besch\w*ftigung:?\s*(\d{2})/(\d{2})/(\d{4})"):
        m2 = re.search(pat, text, re.I)
        if m2:
            start = f"{m2.group(3)}-{m2.group(2)}-{m2.group(1)}"
            break
    brut = vals["brut"] or vals["brut_lss"] or 0.0                   # pécule de vacances : la colonne « BRUTTO » est vide, le brut soumis à l'ONSS est dans « BRUTTO LSS »
    non_lss = vals["non_lss"] or 0.0
    return {"name": name, "title": title, "kind": kind, "month": month, "brut_lss": brut, "non_lss": non_lss, "brut": round(brut + non_lss, 2),
            "patronal": vals["lss_er"] or 0.0, "net": net, "start": start}


def _ledger(doc) -> dict | None:
    """Feuille comptable du secrétariat (« Lohnabrechnung von … », comptes 618 / 620 / 621) : sert à confirmer que les fiches lues concordent."""
    txt = "\n".join(p.get_text("text") for p in doc)
    if "Lohnabrechnung von" not in txt:
        return None
    out = {"618": 0.0, "620_621": 0.0}
    for page in doc:
        lines: dict[int, list] = {}
        for w in page.get_text("words"):
            lines.setdefault(round(w[1] / 3), []).append(w)           # mots d'une même ligne (la colonne vide d'un compte sans montant ne prend pas le montant du suivant)
        for ws in lines.values():
            ws.sort(key=lambda w: w[0])
            if not re.fullmatch(r"6\d{7}", ws[0][4]):
                continue
            amt = next((_num(w[4]) for w in ws[1:] if NUM.match(w[4])), None)
            if amt is None:
                continue
            code = ws[0][4]
            if code.startswith("618"):
                out["618"] += amt
            elif code[:3] in ("620", "621"):
                out["620_621"] += amt
    return {k: round(v, 2) for k, v in out.items()}


def _pdf_docs(raw: bytes):
    import pymupdf
    if raw[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(raw))
        infos = z.infolist()
        if len(infos) > 200 or sum(i.file_size for i in infos) > 120 * 1024 * 1024:
            raise ValueError("Archive trop volumineuse")
        out = []
        for i in infos:
            if i.filename.lower().endswith(".pdf") and i.file_size <= 20 * 1024 * 1024:
                c = z.read(i)
                if c.startswith(b"%PDF"):
                    out.append((i.filename, pymupdf.open(stream=c, filetype="pdf")))
        return out
    if raw.startswith(b"%PDF"):
        return [("fichier.pdf", pymupdf.open(stream=raw, filetype="pdf"))]
    raise ValueError("Fichier PDF ou archive ZIP attendu")


def parse(raw: bytes) -> dict:
    """Lit un PDF de paie (ou un ZIP qui en contient un) : une ligne par page « Mitteilung » avec son PDF découpé (base64)."""
    import pymupdf
    docs = _pdf_docs(raw)
    pay = next(((n, d) for n, d in docs if d.page_count and "LOHNABRECHNUNG" in d[0].get_text("text").upper()), None)
    if pay is None:
        raise ValueError("Aucune fiche de paie du secrétariat (« LOHNABRECHNUNG ») trouvée")
    name, doc = pay
    rows, warnings = [], []
    for i, page in enumerate(doc):
        r = _parse_page(page)
        if r is None or not r["name"]:
            continue
        one = pymupdf.open()
        one.insert_pdf(doc, from_page=i, to_page=i)
        r["page"] = i + 1
        r["pdf"] = base64.b64encode(one.tobytes(garbage=3, deflate=True)).decode()
        if r["net"] is None:
            warnings.append(f"Page {i + 1} ({r['name']}) : net non lu")
        rows.append(r)
    if not rows:
        raise ValueError("Aucune page de fiche lisible")
    ledger = None
    for n, d in docs:
        ledger = ledger or _ledger(d)
    return {"file": name.split("/")[-1], "rows": rows, "ledger": ledger, "warnings": warnings}
