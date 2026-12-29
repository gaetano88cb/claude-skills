#!/usr/bin/env python3
"""Portfolio arithmetic: import positions, compare with model ETF portfolios,
plan the trades, remember the choice, rebalance later.

Standard library only (openpyxl is needed just for .xlsx files).
"""
import argparse
import csv
import datetime
import io
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
CATALOG = os.path.join(HERE, "..", "assets", "portfolios.json")

CLASSES = {
    "eq_world": ("Azioni globali", "Global equities"),
    "eq_dev_world": ("Azioni paesi sviluppati", "Developed-world equities"),
    "eq_us": ("Azioni USA", "US equities"),
    "eq_dev": ("Azioni sviluppati ex USA", "Developed ex-US equities"),
    "eq_em": ("Azioni emergenti", "Emerging equities"),
    "eq_small_value": ("Azioni small cap value", "Small-cap value equities"),
    "eq_other": ("Azioni settoriali/tematiche/singolo paese", "Sector/thematic/single-country equities"),
    "stock": ("Azioni singole", "Single stocks"),
    "reit": ("Immobiliare (REIT)", "Real estate (REIT)"),
    "bond_agg": ("Obbligazioni aggregate", "Aggregate bonds"),
    "bond_gov_short": ("Titoli di Stato brevi", "Short government bonds"),
    "bond_gov_mid": ("Titoli di Stato medi", "Intermediate government bonds"),
    "bond_gov_long": ("Titoli di Stato lunghi", "Long government bonds"),
    "bond_infl": ("Obbligazioni indicizzate inflazione", "Inflation-linked bonds"),
    "bond_corp": ("Obbligazioni societarie", "Corporate bonds"),
    "bond_hy": ("Obbligazioni high yield/emergenti", "High-yield/EM bonds"),
    "gold": ("Oro", "Gold"),
    "commodities": ("Materie prime", "Commodities"),
    "cash": ("Liquidità/monetario", "Cash/money market"),
    "crypto": ("Criptovalute", "Crypto"),
    "other": ("Altro", "Other"),
}
GOV = {"bond_gov_short", "bond_gov_mid", "bond_gov_long", "bond_infl"}
DEFAULTS = {"drift_points": 5.0, "drift_relative": 25.0, "min_order": 100.0,
            "fractional": False, "tax_country": None}
MERGE = 0.02  # leftovers below 2% of the portfolio are folded into the main purchase

LANG = "it"


def t(it, en):
    return it if LANG == "it" else en


def label(cls):
    return CLASSES[cls][0 if LANG == "it" else 1]


def money(x):
    s = "{:,.0f}".format(x)
    return (s.replace(",", ".") if LANG == "it" else s) + " €"


def pct(x):
    s = "{:.1f}".format(x)
    return (s.replace(".", ",") if LANG == "it" else s) + "%"


def units(x):
    s = "{:.4f}".format(x).rstrip("0").rstrip(".")
    return s.replace(".", ",") if LANG == "it" else s


class Problem(Exception):
    """Something the user or Claude has to fix before numbers can be trusted."""


# ---------------------------------------------------------------- files

def load_json(path, default=None):
    if not os.path.exists(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def new_state():
    return {"version": 1, "settings": dict(DEFAULTS), "source": None,
            "assets": {}, "choice": None, "history": []}


# ---------------------------------------------------------------- import

def norm(s):
    s = str(s or "").replace("€", " eur ")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9%]+", " ", s).strip()


# Order matters: "valore di carico" must be read as a cost before "valore" as a value.
FIELDS = [
    ("isin", r"\bisin\b"),
    ("currency", r"^(valuta|divisa|currency|ccy)\b"),
    ("ignore", r"%|\bpeso\b|weight|\bvar\b|variazione|utile|perdit|profit|p l\b|gain|rendimento|rateo|cambio|\bfx\b"),
    ("avg_cost", r"medio|\bpmc\b|\bavg\b|average|(prezzo|price|p zo).*(carico|acquisto|purchase)|open price|cost.*price"),
    ("cost", r"carico|cost basis|costo|total cost|investito|invested"),
    ("value", r"^(valore|controvalore|ctv)\b|market value|position value|^value\b|\bvalue\b"),
    ("price", r"prezzo|\bp zo\b|price|chiusura|^close|quotazione|^ultimo|^last"),
    ("quantity", r"quantit|^q ta\b|^qta\b|^quote$|shares|units|^qty|pezzi"),
    ("ticker", r"ticker|simbolo|symbol|^codice$|^code$"),
    ("name", r"titolo|nome|descrizione|strumento|name|description|product|prodotto|security|^asset$|^etf$"),
]


def field_of(header):
    h = norm(header)
    if not h:
        return None
    for field, rx in FIELDS:
        if re.search(rx, h):
            return None if field == "ignore" else field
    return None


def map_header(row):
    """Return {field: column}; a euro value column beats a local-currency one."""
    cols, eur = {}, False
    for i, cell in enumerate(row):
        f = field_of(cell)
        if f is None:
            continue
        in_eur = bool(re.search(r"\beur\b", norm(cell)))
        if f not in cols or (f == "value" and in_eur and not eur):
            cols[f] = i
            if f == "value":
                eur = in_eur
    return cols, eur


def usable(cols):
    return ({"isin", "ticker", "name"} & cols.keys()
            and ("value" in cols or {"quantity", "price"} <= cols.keys()))


def find_header(rows):
    for i, row in enumerate(rows[:40]):
        cols, eur = map_header(row)
        if usable(cols):
            return i, cols, eur
    return None


def decode(raw):
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def read_tables(path, sheet=None):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        names = [sheet] if sheet else wb.sheetnames
        for n in names:
            if n not in wb.sheetnames:
                raise Problem("No sheet '%s'. Sheets: %s" % (n, ", ".join(wb.sheetnames)))
            yield n, [list(r) for r in wb[n].iter_rows(values_only=True)]
        return
    if ext == ".xls":
        raise Problem("Old .xls format: convert it to .xlsx or .csv first.")
    with open(path, "rb") as f:
        text = decode(f.read())
    for d in (";", "\t", ",", "|"):
        rows = list(csv.reader(io.StringIO(text), delimiter=d))
        yield "csv", rows


def clean_number(s):
    s = re.sub(r"[^\d,.\-()]", "", str(s).replace("\u2212", "-"))
    if s.startswith("(") and s.endswith(")"):
        s = "-" + s[1:-1]
    return s.strip("()")


def guess_decimal(strings):
    """Decide once for the whole file: '1.234' alone cannot be read safely."""
    votes, unsure = {",": 0, ".": 0}, False
    for s in map(clean_number, strings):
        c, d = s.count(","), s.count(".")
        if c and d:
            votes["," if s.rfind(",") > s.rfind(".") else "."] += 1
        elif c > 1:
            votes["."] += 1
        elif d > 1:
            votes[","] += 1
        elif c or d:
            sep = "," if c else "."
            whole, frac = s.lstrip("-").split(sep)
            if len(frac) != 3 or whole in ("", "0") or len(whole) > 3:
                votes[sep] += 1
            else:
                unsure = True
    if votes[","] and votes["."]:
        raise Problem("Numbers use both ',' and '.' as decimal separator: pass --decimal.")
    if votes[","] or votes["."]:
        return "," if votes[","] else "."
    if unsure:
        raise Problem("Cannot tell if '1.234' means 1234 or 1,234: check the file and pass --decimal , or --decimal .")
    return "."


def number(v, dec):
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = clean_number(v)
    if not re.search(r"\d", s):
        return None
    s = s.replace("." if dec == "," else ",", "").replace(dec, ".")
    try:
        return float(s)
    except ValueError:
        raise Problem("Cannot read the number '%s'." % v)


def valid_isin(s):
    s = str(s or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", s):
        return False
    digits = "".join(str(int(c, 36)) for c in s)
    total = 0
    for i, c in enumerate(reversed(digits)):
        n = int(c) * (2 if i % 2 else 1)
        total += n // 10 + n % 10
    return total % 10 == 0


CASH_RX = r"^(liquidit|cash|contant|saldo|conto (corrente|liquid))"


def import_file(path, sheet=None, decimal=None, fx=None, mapping=None):
    fx = dict(fx or {})
    fx["EUR"] = 1.0
    found = None
    seen = []
    for name, rows in read_tables(path, sheet):
        if mapping:
            for i, row in enumerate(rows[:40]):
                heads = [norm(c) for c in row]
                if all(norm(h) in heads for h in mapping.values()):
                    cols, eur = map_header(row)
                    for f, h in mapping.items():
                        cols = {k: v for k, v in cols.items() if v != heads.index(norm(h))}
                        cols[f] = heads.index(norm(h))
                    if "value" in mapping:
                        eur = "eur" in norm(mapping["value"]).split()
                    hit = (i, cols, eur)
                    break
            else:
                hit = None
        else:
            hit = find_header(rows)
        if hit and (found is None or len(hit[1]) > len(found[1][1])):
            found = (rows, hit)
            if name != "csv":
                break
        seen += [str(c) for r in rows[:5] for c in r if c][:10]
    if not found:
        raise Problem("No header row recognised. Use --map field=Header (fields: isin, ticker, name, "
                      "quantity, price, value, avg_cost, cost, currency). First cells: " + " | ".join(seen[:15]))
    rows, (start, cols, value_eur) = found
    body = rows[start + 1:]
    num_fields = [f for f in ("quantity", "price", "value", "avg_cost", "cost") if f in cols]

    def cell(row, f):
        i = cols.get(f)
        return row[i] if i is not None and i < len(row) else None

    if not decimal:
        decimal = guess_decimal([v for r in body for f in num_fields
                                 for v in [cell(r, f)] if isinstance(v, str)])
    out, warnings = {}, []
    for row in body:
        name = str(cell(row, "name") or "").strip()
        isin = str(cell(row, "isin") or "").strip().upper()
        ticker = str(cell(row, "ticker") or "").strip()
        if valid_isin(ticker) and not isin:
            isin, ticker = ticker.upper(), ""
        if isin and not valid_isin(isin):
            if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{10}", isin):
                warnings.append("%s: ISIN %s fails its check digit, probably a typo." % (name, isin))
            ticker, isin = ticker or isin, ""
        ident = name or ticker or isin
        if not ident or re.match(r"(sub ?)?tot(al|ale|ali)?\b", norm(ident)):
            continue
        qty, price, value, avg, cost = (number(cell(row, f), decimal)
                                        for f in ("quantity", "price", "value", "avg_cost", "cost"))
        if qty is None and value is None:
            continue
        cur = str(cell(row, "currency") or "").strip().upper()
        if not cur:
            m = re.search(r"\b(USD|GBP|CHF|EUR|JPY|SEK|NOK|DKK|CAD|AUD)\b", str(cell(row, "value") or ""))
            cur = m.group(1) if m else ""
        liquid = bool(re.match(CASH_RX, norm(ident))) and not isin
        if liquid and value is None:
            value = qty
        raw = qty * price if qty is not None and price is not None else None
        is_eur = value_eur and value is not None
        if value is None:
            if raw is None:
                raise Problem("%s: no value and no price." % ident)
            value = raw
            if re.search(r"\b(btp|bot|bund|bond|cct|oat|obbligaz)", norm(ident)) and price and 40 < price < 200 and qty >= 1000:
                value = raw / 100
                warnings.append("%s: value computed as nominal x price / 100." % ident)
        elif raw and cur in ("", "EUR") and value:
            ratio = raw / value
            if not (abs(ratio - 1) < 0.02 or abs(ratio - 100) < 5):
                warnings.append("%s: quantity x price is %.2f but the value is %.2f. Check currency and columns."
                                % (ident, raw, value))
        nominal = bool(raw and value and abs(raw / value - 100) < 5)  # bonds: quantity is face value
        if cur and cur != "EUR" and not is_eur:
            if cur not in fx:
                raise Problem("%s is in %s: look up the exchange rate and pass --fx %s=<euro per 1 %s>." % (ident, cur, cur, cur))
            value *= fx[cur]
            if cost is not None:
                cost *= fx[cur]
        if value < 0 or (qty or 0) < 0:
            raise Problem("%s is a negative (short or margin) position: this tool only handles long portfolios. "
                          "Remove it from the file and treat it separately." % ident)
        if value == 0:
            continue
        # The same ratio carries exchange rate and bond quoting from price to purchase cost.
        if cost is None and avg is not None and raw:
            cost = avg * qty * value / raw
        key = isin or ticker.upper() or re.sub(r"\s+", "-", norm(ident))[:40]
        p = {"key": key, "isin": isin, "ticker": ticker, "name": name or ident,
             "quantity": None if liquid else qty, "value": round(value, 2),
             "cost": None if cost is None else round(cost, 2), "liquid": liquid, "nominal": nominal}
        if key in out:
            o = out[key]
            o["value"] = round(o["value"] + p["value"], 2)
            o["quantity"] = None if None in (o["quantity"], p["quantity"]) else o["quantity"] + p["quantity"]
            o["cost"] = None if None in (o["cost"], p["cost"]) else round(o["cost"] + p["cost"], 2)
            warnings.append("%s appears on several rows: added together." % p["name"])
        else:
            out[key] = p
    if not out:
        raise Problem("Header found, but no positions under it.")
    if not value_eur and "currency" not in cols:
        warnings.append("No currency column: amounts are taken as euro. Confirm with the user.")
    return {"file": os.path.basename(path), "imported_on": datetime.date.today().isoformat(),
            "positions": list(out.values()), "warnings": warnings}


# ---------------------------------------------------------------- classification

NAME_RULES = [
    (r"all world|\bacwi\b|global all cap", "eq_world"),
    (r"small.*value", "eq_small_value"),
    (r"(s p|sp) 500|msci usa\b", "eq_us"),
    (r"world ex us", "eq_dev"),
    (r"msci (em|emerging)|emerging markets? (imi|ucits)", "eq_em"),
    (r"msci world ucits|ftse developed world", "eq_dev_world"),
    (r"global aggregate|gl(obal)? agg", "bond_agg"),
    (r"physical gold", "gold"),
    (r"overnight", "cash"),
]
NAME_BLOCK = (r"leverag|\b[2-5]x\b|short|inverse|equal weight|\binformation\b|technolog|health|energy|financ|quality|"
              r"momentum|minimum vol|dividend|screened enhanced|sector|hedged? to gbp|miners")


def guess_mix(p, cat):
    """(mix, how) for a position, or (None, None) when it must be looked up."""
    if p["liquid"]:
        return {"cash": 100}, "liquid"
    if p["isin"] in cat["known"]:
        return cat["known"][p["isin"]], "isin"
    for cls, prod in cat["products"].items():
        if p["isin"] and prod["isin"] == p["isin"]:
            return {cls: 100}, "isin"
    n = norm(p["name"])
    if not re.search(NAME_BLOCK, n):
        for rx, cls in NAME_RULES:
            if re.search(rx, n):
                return {cls: 100}, "name"
    return None, None


def check_mix(mix):
    for c, w in mix.items():
        if c not in CLASSES:
            raise Problem("Unknown class '%s'. Classes: %s" % (c, ", ".join(CLASSES)))
        if w <= 0:
            raise Problem("Weights must be positive.")
    if abs(sum(mix.values()) - 100) > 0.5:
        raise Problem("Weights must add up to 100 (now %g)." % sum(mix.values()))


def attach(data, state, cat):
    """Positions with their class mix. Refuses to go on if one is unknown."""
    out, missing = [], []
    for p in data["positions"]:
        a = state["assets"].get(p["key"], {})
        p = dict(p, excluded=bool(a.get("excluded")))
        p["mix"] = a.get("mix")
        if p["mix"] is None:
            p["mix"], _ = guess_mix(p, cat)
        if p["mix"] is None and not p["excluded"]:
            missing.append("%s (%s)" % (p["name"], p["key"]))
        out.append(p)
    if missing:
        raise Problem("Not classified yet: %s. Look each one up and run classify." % "; ".join(missing))
    return out


# ---------------------------------------------------------------- maths

def expand(mix, cat):
    """Class mix (any scale) -> basic classes, so world and regional ETFs are comparable."""
    out = {}
    for c, w in mix.items():
        for leaf, share in cat["world_weights"].get(c, {c: 1}).items():
            out[leaf] = out.get(leaf, 0) + w * share
    return out


def vector(p, cat, model=None):
    """Exposure per euro invested, with accepted substitutes moved onto the model's class."""
    v = expand({c: w / 100 for c, w in p["mix"].items()}, cat)
    if model:
        want = expand(model["targets"], cat)
        for slot, subs in model.get("accept", {}).items():
            for s in subs:
                if s in v and s not in want:
                    v[slot] = v.get(slot, 0) + v.pop(s)
    return v


def exposures(items, cat, model=None):
    """items: [(position, euros)] -> {basic class: euros}"""
    out = {}
    for p, eur in items:
        for c, w in vector(p, cat, model).items():
            out[c] = out.get(c, 0) + w * eur
    return out


def rows_for(model, cat):
    """Display rows: (class, basic classes in it, target %)."""
    return [(c, list(cat["world_weights"].get(c, {c: 1})), w) for c, w in model["targets"].items()]


def slot_weights(exp, model, cat, total):
    return {c: 100 * sum(exp.get(l, 0) for l in leaves) / total for c, leaves, _ in rows_for(model, cat)}


def drift(exp, model, cat, total, settings):
    """Rows outside the 5/25 bands: [(class, now %, target %)]."""
    now = slot_weights(exp, model, cat, total)
    out = []
    for c, _, w in rows_for(model, cat):
        band = min(settings["drift_points"], w * settings["drift_relative"] / 100)
        if abs(now[c] - w) >= band - 1e-9:
            out.append((c, now[c], w))
    want = expand(model["targets"], cat)
    for leaf in want:  # regional mix inside a global-equity target
        if leaf not in model["targets"]:
            cur = 100 * exp.get(leaf, 0) / total
            if abs(cur - want[leaf]) >= settings["drift_points"]:
                out.append((leaf, cur, want[leaf]))
    outside = 100 * sum(v for l, v in exp.items() if l not in want) / total
    if outside >= settings["drift_points"]:
        out.append(("other", outside, 0))
    return out


def tax_rate(p):
    gov = sum(w for c, w in p["mix"].items() if c in GOV) / 100
    return 0.125 * gov + 0.26 * (1 - gov)


def build_plan(positions, model, cat, settings, cash=0.0, no_sell=False, products=None, simple=False):
    held = [p for p in positions if not p["excluded"]]
    total = sum(p["value"] for p in held) + cash
    if total <= 0:
        raise Problem("Nothing to invest: the portfolio is empty.")
    need = {c: total * w / 100 for c, w in expand(model["targets"], cat).items()}
    slot = set(model["targets"])
    allowed = slot.union(*model.get("accept", {}).values())

    def rank(p):  # exact matches first, then the largest
        return (not (set(p["mix"]) <= slot), -p["value"])

    keep, liquid = {}, cash
    if no_sell:
        for p in held:
            if not p["liquid"]:
                keep[p["key"]] = p["value"]
                for c, w in vector(p, cat, model).items():
                    need[c] = need.get(c, 0) - w * p["value"]
        need = {c: max(0, v) for c, v in need.items()}
    for p in sorted(held, key=rank):
        if p["key"] in keep:
            continue
        vec = vector(p, cat, model)
        k = min([p["value"]] + [max(0, need.get(c, 0)) / w for c, w in vec.items() if w > 0])
        if simple and not p["liquid"] and not set(p["mix"]) <= allowed:
            k = 0.0
        left = p["value"] - k
        small = max(settings["min_order"], total * 0.005)
        if not p["liquid"] and left < small and k > 0:
            k = p["value"]  # not worth a trade
        elif not p["liquid"] and k < small:
            k = 0.0  # a crumb is not worth a line in the portfolio
        keep[p["key"]] = k
        for c, w in vec.items():
            need[c] = need.get(c, 0) - w * k
        if p["liquid"]:
            liquid += p["value"] - k
    need = {c: v for c, v in need.items() if v > 0.01}

    sells = []
    for p in held:
        amt = p["value"] - keep[p["key"]]
        if p["liquid"] or amt < 0.01:
            continue
        q = None
        if p["quantity"]:
            q = p["quantity"] * amt / p["value"]
            if keep[p["key"]] < 0.01:
                q = p["quantity"]
            elif not settings["fractional"]:
                step = 1000 if p.get("nominal") else 1
                q = float(min(p["quantity"], round(q / step) * step))
            amt = p["value"] * q / p["quantity"]
        if amt < 0.01:
            continue
        gain = None if p["cost"] is None else (p["value"] - p["cost"]) * amt / p["value"]
        tax = None
        if gain is not None and settings.get("tax_country") == "IT":
            tax = max(0, gain) * tax_rate(p)
        sells.append({"key": p["key"], "name": p["name"], "units": q, "amount": amt, "gain": gain,
                      "tax": tax, "all": keep[p["key"]] < 0.01, "nominal": bool(p.get("nominal"))})

    in_plan = sum(keep[p["key"]] for p in held if p["liquid"])
    budget = liquid + sum(s["amount"] for s in sells)
    want = sum(need.values())
    if want > budget and want > 0:
        need = {c: v * budget / want for c, v in need.items()}

    # Prefer one broad ETF over its regional pieces whenever the pieces are all missing.
    buys = {}
    held_classes = [next(iter(p["mix"])) for p in held if len(p["mix"]) == 1 and keep[p["key"]] > 0]
    composites = [c for c in held_classes + list(slot) + ["eq_dev_world"] if c in cat["world_weights"]]
    for comp in dict.fromkeys(composites):
        parts = cat["world_weights"][comp]
        if not isinstance(parts, dict):
            continue
        amt = min(need.get(l, 0) / w for l, w in parts.items())
        if amt > max(settings["min_order"], total * MERGE):
            buys[comp] = amt
            for l, w in parts.items():
                need[l] -= amt * w
    for c, v in need.items():
        if v > 0.01:
            buys[c] = buys.get(c, 0) + v
    floor = max(settings["min_order"], total * MERGE)
    exact = {c for c in model["targets"]}
    for c in sorted(buys, key=buys.get):
        big = max(buys, key=buys.get)
        limit = settings["min_order"] if c in exact else floor
        if c != big and buys[c] < limit:
            buys[big] += buys.pop(c)

    orders = []
    for c, amt in sorted(buys.items(), key=lambda x: -x[1]):
        if amt < settings["min_order"]:
            continue
        own = [p for p in held if p["mix"] == {c: 100} and not p["liquid"] and not p.get("nominal")
               and keep[p["key"]] > 0]
        q, prod = None, (products or {}).get(c) or cat["products"].get(c)
        if own:
            p = max(own, key=lambda p: p["value"])
            prod = {"isin": p["isin"], "ticker": p["ticker"], "name": p["name"]}
            if p["quantity"]:
                unit = p["value"] / p["quantity"]
                q = amt / unit
                if not settings["fractional"]:
                    q = float(int(q + 1e-9))
                    if q == 0:
                        continue
                amt = q * unit
        orders.append({"class": c, "amount": amt, "units": q, "product": prod, "held": bool(own)})

    # Use the amounts really traded, so whole-unit rounding shows up in the result.
    sold = {s["key"]: s["amount"] for s in sells}
    after = [(p, p["value"] - sold.get(p["key"], 0)) for p in held if not p["liquid"]]
    after += [({"mix": {o["class"]: 100}}, o["amount"]) for o in orders]
    rest = (sum(p["value"] for p in held if p["liquid"]) + cash
            + sum(s["amount"] for s in sells) - sum(o["amount"] for o in orders))
    after.append(({"mix": {"cash": 100}}, max(0, rest)))
    gains = [s["gain"] for s in sells]
    taxes = [s["tax"] for s in sells]
    return {"total": total, "sells": sells, "buys": orders, "rest": rest, "in_plan": in_plan,
            "after": exposures(after, cat, model),
            "before": exposures([(p, p["value"]) for p in held] + [({"mix": {"cash": 100}}, cash)], cat, model),
            "sold": sum(s["amount"] for s in sells),
            "tax": sum(taxes) if None not in taxes else None,
            "tax_known": sum(x for x in taxes if x is not None),
            "gain_missing": None in gains}


# ---------------------------------------------------------------- output

def get_model(cat, state, pid):
    if pid in cat["portfolios"]:
        return cat["portfolios"][pid]
    ch = state.get("choice") or {}
    if ch.get("portfolio") == pid:
        return ch["model"]
    raise Problem("Unknown portfolio '%s'. Available: %s" % (pid, ", ".join(cat["portfolios"])))


def prod_label(prod):
    if not prod:
        return t("ETF da scegliere", "ETF to be chosen")
    bits = [b for b in (prod.get("ticker"), prod.get("isin")) if b]
    return prod["name"] + (" (%s)" % ", ".join(bits) if bits else "")


def print_orders(plan, settings):
    if not plan["sells"] and not plan["buys"]:
        print(t("Nessuna operazione necessaria.", "No trades needed."))
        return
    if plan["sells"]:
        print(t("VENDERE", "SELL"))
        for s in plan["sells"]:
            line = "- %s: %s" % (s["name"], money(s["amount"]))
            if s["units"] is not None:
                line += " (%s %s%s)" % (units(s["units"]), t("nominali", "face value") if s["nominal"] else t("quote", "units"), t(", tutto", ", all") if s["all"] else "")
            elif s["all"]:
                line += t(" (tutto)", " (all)")
            if s["gain"] is not None:
                line += t(" | plus/minus ", " | gain/loss ") + money(s["gain"])
            print(line)
    if plan["buys"]:
        print(t("COMPRARE", "BUY"))
        for o in plan["buys"]:
            line = "- %s: %s" % (label(o["class"]), money(o["amount"]))
            if o["units"] is not None:
                line += " (%s %s)" % (units(o["units"]), t("quote", "units"))
            line += " -> " + prod_label(o["product"])
            if not o["held"]:
                line += t(" [esempio]", " [example]") if o["product"] else ""
            print(line)
    if settings.get("tax_country") == "IT" and plan["sells"]:
        if plan["tax_known"] or not plan["gain_missing"]:
            print(t("Imposte stimate sulle vendite: ", "Estimated tax on sales: ") + money(plan["tax_known"]))
        if plan["gain_missing"]:
            print(t("Prezzo di carico mancante per alcune vendite: imposta non stimabile del tutto.",
                    "Purchase cost missing for some sales: tax cannot be fully estimated."))
        if plan["tax_known"] >= 1:
            print(t("Se il broker trattiene l'imposta alla vendita, riduci gli acquisti dello stesso importo.",
                    "If the broker withholds the tax on sale, reduce the purchases by the same amount."))
    if plan["in_plan"] > 1:
        print(t("Liquidità da tenere, fa parte del portafoglio: ", "Cash to keep, it is part of the portfolio: ") + money(plan["in_plan"]))
    if plan["rest"] - plan["in_plan"] > 1:
        print(t("Liquidità residua: ", "Cash left: ") + money(plan["rest"] - plan["in_plan"]))


def print_weights(plan, model, cat):
    b = slot_weights(plan["before"], model, cat, plan["total"])
    a = slot_weights(plan["after"], model, cat, plan["total"])
    print(t("| Classe | Ora | Obiettivo | Dopo |", "| Class | Now | Target | After |"))
    print("|---|---|---|---|")
    for c, _, w in rows_for(model, cat):
        print("| %s | %s | %s | %s |" % (label(c), pct(b[c]), pct(w), pct(a[c])))


def snapshot(state, plan, model, cat, today, event):
    state["history"].append({
        "date": today, "event": event, "total": round(plan["total"], 2),
        "weights": {c: round(w, 1) for c, w in slot_weights(plan["before"], model, cat, plan["total"]).items()}})
    state["history"] = state["history"][-60:]


# ---------------------------------------------------------------- commands

def parse_pairs(items, cast=float):
    out = {}
    for it in items or []:
        k, _, v = it.partition("=")
        if not v:
            raise Problem("Expected name=value, got '%s'." % it)
        out[k.strip()] = cast(v)
    return out


def cmd_import(a, state, cat):
    fx = {k.upper(): v for k, v in parse_pairs(a.fx).items()}
    data = import_file(a.path, a.sheet, a.decimal, fx, parse_pairs(a.map, str))
    save_json(a.positions, data)
    total = sum(p["value"] for p in data["positions"])
    print(t("%d posizioni, totale %s", "%d positions, total %s") % (len(data["positions"]), money(total)))
    for p in data["positions"]:
        asset = state["assets"].get(p["key"], {})
        mix, how = asset.get("mix"), "saved"
        if mix is None:
            mix, how = guess_mix(p, cat)
        tag = "UNCLASSIFIED" if mix is None else "+".join("%s %g" % x for x in mix.items()) + " [by %s]" % how
        if asset.get("excluded"):
            tag += " EXCLUDED"
        print("- %s | %s | %s | %s | cost %s" % (p["key"], p["name"], money(p["value"]), tag,
                                                "?" if p["cost"] is None else money(p["cost"])))
    for w in data["warnings"]:
        print("WARNING: " + w)


def need_positions(a):
    data = load_json(a.positions)
    if not data:
        raise Problem("No positions: run import first.")
    return data


def cmd_classify(a, state, cat):
    keys = {p["key"] for p in need_positions(a)["positions"]}
    if a.key not in keys:
        raise Problem("Unknown position '%s'. Known: %s" % (a.key, ", ".join(sorted(keys))))
    mix = parse_pairs(a.mix)
    check_mix(mix)
    state["assets"].setdefault(a.key, {})["mix"] = mix
    save_json(a.file, state)
    print("OK %s = %s" % (a.key, mix))


def cmd_exclude(a, state, cat):
    keys = {p["key"] for p in need_positions(a)["positions"]}
    for k in a.keys:
        if k not in keys:
            raise Problem("Unknown position '%s'." % k)
        state["assets"].setdefault(k, {})["excluded"] = a.cmd == "exclude"
    save_json(a.file, state)
    print("OK %s: %s" % (a.cmd, ", ".join(a.keys)))


def cmd_settings(a, state, cat):
    for k, v in parse_pairs(a.values, str).items():
        if k == "source":
            state["source"] = v
        elif k == "tax_country":
            state["settings"][k] = None if v.lower() == "none" else v.upper()
        elif k == "fractional":
            state["settings"][k] = v.lower() in ("1", "true", "yes", "si")
        elif k in DEFAULTS:
            x = float(v)
            if x < 0:
                raise Problem("%s cannot be negative." % k)
            state["settings"][k] = x
        else:
            raise Problem("Unknown setting '%s'." % k)
    save_json(a.file, state)
    print(json.dumps(dict(state["settings"], source=state["source"]), ensure_ascii=False))


def cmd_analyze(a, state, cat):
    pos = attach(need_positions(a), state, cat)
    held = [p for p in pos if not p["excluded"]]
    total = sum(p["value"] for p in held)
    if not total:
        raise Problem("Every position is excluded.")
    print(t("Totale analizzato: ", "Total analysed: ") + money(total))
    out = sum(p["value"] for p in pos if p["excluded"])
    if out:
        print(t("Esclusi dal piano: ", "Excluded from the plan: ") + money(out))
    print(t("\n| Classe | Valore | Peso |", "\n| Class | Value | Weight |") + "\n|---|---|---|")
    exp = exposures([(p, p["value"]) for p in held], cat)
    for c, v in sorted(exp.items(), key=lambda x: -x[1]):
        print("| %s | %s | %s |" % (label(c), money(v), pct(100 * v / total)))
    eq = sum(v for c, v in exp.items() if c.startswith("eq_") or c == "stock")
    if eq:
        print(t("\nAzionario totale: %s; quota USA dell'azionario in fondi: %s",
                "\nTotal equity: %s; US share of fund equity: %s")
              % (pct(100 * eq / total), pct(100 * exp.get("eq_us", 0) / max(eq - exp.get("stock", 0), 0.01))))
    print(t("Posizioni maggiori:", "Largest positions:"))
    for p in sorted(held, key=lambda p: -p["value"])[:5]:
        print("- %s: %s" % (p["name"], pct(100 * p["value"] / total)))
    singles = [p for p in held if p["mix"].get("stock") and p["value"] / total > 0.05]
    for p in singles:
        print("FLAG: " + t("azione singola oltre il 5%: ", "single stock above 5%: ") + p["name"])
    if all(p["cost"] is not None for p in held if not p["liquid"]) and any(not p["liquid"] for p in held):
        g = sum(p["value"] - p["cost"] for p in held if not p["liquid"])
        print(t("Plus/minusvalenza latente: ", "Unrealised gain/loss: ") + money(g))
    else:
        print(t("Prezzi di carico incompleti: plusvalenze non calcolate.", "Purchase costs incomplete: gains not computed."))


def cmd_compare(a, state, cat):
    pos = attach(need_positions(a), state, cat)
    res = []
    for pid, m in cat["portfolios"].items():
        if a.only and pid not in a.only:
            continue
        plan = build_plan(pos, m, cat, state["settings"], a.cash, simple=a.simple)
        want = expand(m["targets"], cat)
        fit = sum(min(100 * plan["before"].get(c, 0) / plan["total"], w) for c, w in want.items())
        res.append((fit, pid, m, plan))
    if a.only and len(res) != len(set(a.only)):
        raise Problem("Unknown portfolio in --only. Available: " + ", ".join(cat["portfolios"]))
    res.sort(key=lambda r: -r[0])
    show_tax = state["settings"].get("tax_country") == "IT"
    print(t("| Portafoglio | id | Somiglianza | Da vendere | Operazioni |", "| Portfolio | id | Overlap | To sell | Trades |")
          + (t(" Imposte stimate |", " Est. tax |") if show_tax else ""))
    print("|---|---|---|---|---|" + ("---|" if show_tax else ""))
    for fit, pid, m, plan in res:
        line = "| %s | %s | %s | %s | %d |" % (m["name"], pid, pct(fit), money(plan["sold"]), len(plan["sells"]) + len(plan["buys"]))
        if show_tax:
            line += " %s |" % (money(plan["tax_known"]) + (" + ?" if plan["gain_missing"] else ""))
        print(line)
    for fit, pid, m, plan in res:
        print("\n## %s [%s]" % (m["name"], pid))
        print(" / ".join("%s %g%%" % (label(c), w) for c, w in m["targets"].items()))
        print_orders(plan, state["settings"])


def cmd_plan(a, state, cat):
    pos = attach(need_positions(a), state, cat)
    pid = a.portfolio or (state.get("choice") or {}).get("portfolio")
    if not pid:
        raise Problem("Say which portfolio.")
    m = get_model(cat, state, pid)
    prods = (state.get("choice") or {}).get("products")
    plan = build_plan(pos, m, cat, state["settings"], a.cash, a.no_sell, prods, a.simple)
    print("## %s [%s]\n" % (m["name"], pid))
    print_weights(plan, m, cat)
    print()
    print_orders(plan, state["settings"])
    return m, pid, plan


def cmd_choose(a, state, cat):
    old = state.get("choice")
    if a.custom:
        targets = parse_pairs(a.custom)
        check_mix(targets)
        cat["portfolios"][a.portfolio] = {"name": a.portfolio, "targets": targets}
    a.no_sell = False
    m, pid, plan = cmd_plan(a, state, cat)
    keep = old and old["portfolio"] == pid
    state["choice"] = {"portfolio": pid, "model": m, "chosen_on": a.today,
                       "products": old["products"] if keep else {}}
    snapshot(state, plan, m, cat, a.today, "choose")
    save_json(a.file, state)
    print("\nSAVED: %s, %s" % (m["name"], a.today))


def cmd_product(a, state, cat):
    if not state.get("choice"):
        raise Problem("Choose a portfolio first.")
    if a.cls not in CLASSES:
        raise Problem("Unknown class '%s'." % a.cls)
    if not valid_isin(a.isin):
        raise Problem("ISIN %s is not valid." % a.isin)
    state["choice"]["products"][a.cls] = {"isin": a.isin.upper(), "ticker": a.ticker or "", "name": a.name}
    state["assets"].setdefault(a.isin.upper(), {})["mix"] = {a.cls: 100}
    save_json(a.file, state)
    print("OK %s -> %s" % (a.cls, a.name))


def cmd_rebalance(a, state, cat):
    ch = state.get("choice")
    if not ch:
        raise Problem("No portfolio chosen yet: run compare, then choose.")
    pos = attach(need_positions(a), state, cat)
    m, s = ch["model"], state["settings"]
    base = build_plan(pos, m, cat, s, a.cash, False, ch["products"])
    held = [p for p in pos if not p["excluded"]]
    now = exposures([(p, p["value"]) for p in held], cat, m)
    out = drift(now, m, cat, sum(p["value"] for p in held), s)
    print(t("## Ribilanciamento verso %s (scelto il %s)\n", "## Rebalancing towards %s (chosen on %s)\n") % (m["name"], ch["chosen_on"]))
    prev = [h for h in state["history"] if h["event"] in ("choose", "rebalance")]
    if prev:
        print(t("Ultimo controllo: %s, totale %s", "Last check: %s, total %s") % (prev[-1]["date"], money(prev[-1]["total"])))
    plan, mode = base, "full"
    if a.no_sell or (a.cash > 0 and not a.full):
        buy_only = build_plan(pos, m, cat, s, a.cash, True, ch["products"])
        if a.no_sell or not drift(buy_only["after"], m, cat, buy_only["total"], s):
            plan, mode = buy_only, "buy"
    if not out and not a.cash and not a.full:
        print_weights(base, m, cat)
        print("\nNOTHING TO DO: " + t("tutte le classi sono dentro le bande.", "every class is inside its band."))
    else:
        for c, n, w in out:
            print(t("FUORI BANDA: %s %s, obiettivo %s", "OUT OF BAND: %s %s, target %s") % (label(c), pct(n), pct(w)))
        print_weights(plan, m, cat)
        print("\n" + (t("Solo acquisti con la nuova liquidità, nessuna vendita.", "Purchases with the new cash only, no sales.")
                      if mode == "buy" else t("Ribilanciamento completo.", "Full rebalancing.")))
        print_orders(plan, s)
        left = drift(plan["after"], m, cat, plan["total"], s)
        if left:
            print(t("Restano fuori banda: ", "Still out of band: ") + ", ".join(label(c) for c, _, _ in left))
    snapshot(state, base, m, cat, a.today, "rebalance")
    save_json(a.file, state)


def cmd_status(a, state, cat):
    ch = state.get("choice")
    print(json.dumps({"choice": ch and {"portfolio": ch["portfolio"], "name": ch["model"]["name"], "chosen_on": ch["chosen_on"],
                                        "targets": ch["model"]["targets"], "products": ch["products"]},
                      "source": state["source"], "settings": state["settings"],
                      "excluded": [k for k, v in state["assets"].items() if v.get("excluded")],
                      "history": state["history"][-5:]}, ensure_ascii=False, indent=2))


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--file", default="portfolio-plan.json", help="saved choice and classifications")
    ap.add_argument("--positions", default="positions.json", help="working copy of the imported positions")
    ap.add_argument("--lang", choices=["it", "en"], default="it")
    ap.add_argument("--today", default=datetime.date.today().isoformat())
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("import")
    p.add_argument("path")
    p.add_argument("--sheet")
    p.add_argument("--decimal", choices=[",", "."])
    p.add_argument("--fx", nargs="*")
    p.add_argument("--map", nargs="*")
    p = sub.add_parser("classify")
    p.add_argument("key")
    p.add_argument("mix", nargs="+")
    for n in ("exclude", "include"):
        p = sub.add_parser(n)
        p.add_argument("keys", nargs="+")
    p = sub.add_parser("settings")
    p.add_argument("values", nargs="*")
    sub.add_parser("analyze")
    sub.add_parser("status")
    p = sub.add_parser("compare")
    p.add_argument("--only", nargs="*")
    p.add_argument("--cash", type=float, default=0.0)
    p = sub.add_parser("plan")
    p.add_argument("portfolio", nargs="?")
    p.add_argument("--cash", type=float, default=0.0)
    p.add_argument("--no-sell", action="store_true")
    p = sub.add_parser("choose")
    p.add_argument("portfolio")
    p.add_argument("--custom", nargs="*")
    p.add_argument("--cash", type=float, default=0.0)
    p = sub.add_parser("product")
    p.add_argument("cls")
    p.add_argument("isin")
    p.add_argument("name")
    p.add_argument("--ticker")
    p = sub.add_parser("rebalance")
    p.add_argument("--cash", type=float, default=0.0)
    p.add_argument("--no-sell", action="store_true")
    p.add_argument("--full", action="store_true", help="rebalance fully even inside the bands")
    for n in ("compare", "plan", "choose"):
        sub.choices[n].add_argument("--simple", action="store_true",
                                    help="replace regional ETFs with the model's own ones: fewer lines, more sales")
    return ap


COMMANDS = {"import": cmd_import, "classify": cmd_classify, "exclude": cmd_exclude, "include": cmd_exclude,
            "settings": cmd_settings, "analyze": cmd_analyze, "status": cmd_status, "compare": cmd_compare,
            "plan": cmd_plan, "choose": cmd_choose, "product": cmd_product, "rebalance": cmd_rebalance}


def main(argv=None):
    global LANG
    a = build_parser().parse_args(argv)
    LANG = a.lang
    try:
        if getattr(a, "cash", 0) < 0:
            raise Problem("--cash cannot be negative.")
        cat = load_json(CATALOG)
        state = load_json(a.file) or new_state()
        if state.get("version") != 1:
            raise Problem("%s was written by another version." % a.file)
        COMMANDS[a.cmd](a, state, cat)
    except Problem as e:
        print("PROBLEM: %s" % e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
