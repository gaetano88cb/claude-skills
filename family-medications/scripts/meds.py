#!/usr/bin/env python3
"""Calculations for the family-medications skill. Python standard library only.

Core idea: the described therapy is assumed to be followed, so stock goes down
on its own, starting from the last count (or purchase) and subtracting every
scheduled dose up to now. The data file only changes when a therapy changes,
something is bought, or a count is corrected.

Commands (add --lang it for Italian output, default en):
  today    [--date YYYY-MM-DD]        who takes what (today or another day)
  stock                               what is left of each medication and when it runs out
  refill                              what to ask the doctor for, and when to go
  buy      ID [PACKS] [--units N]     record a purchase (updates the file)
  count    ID UNITS                   correct stock with a real count (updates the file)
  freeze   ID|all                     freeze estimated stock (before changing a therapy)
  check                               validate the data file

Data files written with the earlier Italian field names are read as well.
"""
import argparse
import json
import math
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_SETTINGS = {
    "timezone": "Europe/Rome",
    "lead_days": 7,       # days of notice needed for prescription + pharmacy
    "cover_days": 30,     # every visit should cover at least this many days
    "language": "en",
}

# Italian keys from the first version of the skill -> English keys.
LEGACY_KEYS = {
    "impostazioni": "settings", "farmaci": "medications", "fuso_orario": "timezone",
    "preavviso_giorni": "lead_days", "copertura_giorni": "cover_days", "lingua": "language",
    "persona": "person", "nome": "name", "dosaggio": "strength", "forma": "form",
    "unita_per_confezione": "units_per_pack", "orari": "schedule", "ora": "time",
    "quantita": "amount", "giorni": "days", "ogni": "every", "dal": "from",
    "inizio": "start", "fine": "end", "nota": "note", "scorta": "stock", "unita": "units", "al": "as_of",
    "al_bisogno": "as_needed", "serve_ricetta": "prescription",
    "max_confezioni_ricetta": "max_packs_per_prescription", "sospeso": "paused",
}
WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6,
            "lun": 0, "mar": 1, "mer": 2, "gio": 3, "ven": 4, "sab": 5, "dom": 6}

TEXT = {
    "en": {
        "days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "date": "{wd} {d} {m}",
        "today": "Today, {d}", "none": "  No doses scheduled.", "at": "  {t}", "past": "  (already past)",
        "ran_out_flag": "  !! RAN OUT, buy more", "as_needed_head": "\n  As needed (not counted in stock):",
        "stock_head": "Estimated stock on {d}, {t}", "as_needed": "as needed, not estimated",
        "paused": "paused", "packs": "{n} packs", "until_end": " - therapy ends {d}, enough",
        "no_future": " - no future doses", "ran_out": "RAN OUT on {d}", "runs_out": "runs out {d} (in {n} days)",
        "nothing": "No medication with stock to track.",
        "go_now": "See the doctor: NOW (today, {d})", "go_on": "Next suggested visit: {d} (in {n} days)",
        "one_visit": "One visit covers about {n} days for the whole family.",
        "doctor": "Ask the doctor for", "otc": "Buy at the pharmacy, no prescription needed",
        "qty_unknown": "quantity unknown", "before_visit": "runs out {d}, before the visit",
        "runs_out_short": "runs out {d}", "cap": "{n} packs needed, the doctor can prescribe {m} at a time",
        "rest": "Everything else lasts past the following visit (around {d}).",
        "bought": "{p} - {n}: {a} + {b} = {c} {f}", "now_ends": "  Now runs out {d}.",
        "counted": "{p} - {n}: estimated {a}, counted {b}.", "frozen": "{p} - {n}: stock frozen at {a} {f}",
        "no_id": "No medication with id '{i}'. Ids: {l}", "need_units": "{i} has no 'units_per_pack': use --units",
        "bad": "Problems in the file:", "ok": "File OK: {m} medications, {p} people.",
        "unit": "units",
    },
    "it": {
        "days": ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"],
        "months": ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"],
        "date": "{wd} {d} {m}",
        "today": "Oggi, {d}", "none": "  Nessuna dose prevista.", "at": "  ore {t}", "past": "  (già passate)",
        "ran_out_flag": "  !! FINITO, va ricomprato", "as_needed_head": "\n  Al bisogno (non conteggiati nelle scorte):",
        "stock_head": "Scorte stimate al {d}, ore {t}", "as_needed": "al bisogno, non stimato",
        "paused": "sospeso", "packs": "{n} conf.", "until_end": " - terapia fino al {d}, basta",
        "no_future": " - nessuna dose futura", "ran_out": "FINITO da {d}", "runs_out": "finisce {d} (tra {n} gg)",
        "nothing": "Nessun farmaco con scorta da calcolare.",
        "go_now": "Andare dal medico: SUBITO (oggi, {d})", "go_on": "Prossima visita consigliata: {d} (tra {n} gg)",
        "one_visit": "Una sola visita copre circa {n} giorni per tutta la famiglia.",
        "doctor": "Da chiedere al medico", "otc": "Da comprare in farmacia senza ricetta",
        "qty_unknown": "quantità da definire", "before_visit": "finisce {d}, prima della visita",
        "runs_out_short": "finisce {d}", "cap": "servirebbero {n} confezioni, il medico ne può prescrivere {m} per ricetta",
        "rest": "Tutto il resto basta oltre la visita successiva (circa {d}).",
        "bought": "{p} - {n}: {a} + {b} = {c} {f}", "now_ends": "  Ora finisce {d}.",
        "counted": "{p} - {n}: stimate {a}, contate {b}.", "frozen": "{p} - {n}: scorta fissata a {a} {f}",
        "no_id": "Nessun farmaco con id '{i}'. Id presenti: {l}", "need_units": "{i} non ha 'units_per_pack': usa --units",
        "bad": "Problemi nel file:", "ok": "File valido: {m} farmaci, {p} persone.",
        "unit": "unità",
    },
}
SINGULAR = {
    "tablets": "tablet", "capsules": "capsule", "vials": "vial", "sachets": "sachet", "patches": "patch",
    "compresse": "compressa", "capsule": "capsula", "flaconcini": "flaconcino", "bustine": "bustina",
    "fiale": "fiala", "cerotti": "cerotto", "supposte": "supposta", "siringhe": "siringa",
}

L = TEXT["en"]


def T(key, **kw):
    return L[key].format(**kw)


# ---------------------------------------------------------------- helpers

def fmt_date(d):
    return T("date", wd=L["days"][d.weekday()], d=d.day, m=L["months"][d.month - 1])


def fmt_num(x):
    x = float(x)
    s = str(int(x)) if x.is_integer() else f"{x:g}"
    return s.replace(".", ",") if L is TEXT["it"] else s


def form(m, q=None):
    plural = m.get("form") or L["unit"]
    if q is not None and abs(q - 1) < 1e-9:
        return SINGULAR.get(plural, plural)
    return plural


def label(m):
    return f"{m['name']} {m.get('strength', '')}".rstrip()


def parse_date(s):
    return date.fromisoformat(s)


def parse_moment(s, tz):
    """'2026-12-14' -> start of that day; '2026-12-14T09:30' -> that moment."""
    if "T" in s:
        dt = datetime.fromisoformat(s)
        return dt if dt.tzinfo else dt.replace(tzinfo=tz)
    return datetime.combine(parse_date(s), time(0, 0), tzinfo=tz)


def to_english(obj):
    if isinstance(obj, dict):
        return {LEGACY_KEYS.get(k, k): to_english(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [to_english(v) for v in obj]
    return obj


def load(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        sys.exit(f"Data file not found: {path}")
    except json.JSONDecodeError as e:
        sys.exit(f"The data file is not valid JSON: {e}")
    legacy_italian = "farmaci" in data
    data = to_english(data)
    settings = dict(DEFAULT_SETTINGS)
    if legacy_italian:
        settings["language"] = "it"
    settings.update(data.get("settings", {}))
    data["settings"] = settings
    data.setdefault("medications", [])
    return data


def save(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def tz_of(data):
    return ZoneInfo(data["settings"]["timezone"])


def now(data, args):
    tz = tz_of(data)
    if args.now:
        return parse_moment(args.now, tz)
    return datetime.now(tz).replace(second=0, microsecond=0)


def find(data, mid):
    for m in data["medications"]:
        if m["id"] == mid:
            return m
    sys.exit(T("no_id", i=mid, l=", ".join(m["id"] for m in data["medications"])))


# ---------------------------------------------------------------- dose calendar

def active_on(m, d):
    if m.get("as_needed") or m.get("paused"):
        return False
    if m.get("start") and d < parse_date(m["start"]):
        return False
    if m.get("end") and d > parse_date(m["end"]):
        return False
    days = m.get("days", "all")
    if days in ("all", "tutti"):
        return True
    if isinstance(days, list):
        return d.weekday() in {WEEKDAYS[x.lower()[:3]] for x in days}
    if isinstance(days, dict) and "every" in days:
        base = parse_date(m.get("start") or days.get("from"))
        return (d - base).days % int(days["every"]) == 0
    raise ValueError(f"Unrecognised 'days' for {m['id']}: {days}")


def doses_on(m, d, tz):
    if not active_on(m, d):
        return []
    out = []
    for s in m.get("schedule", []):
        hh, mm = map(int, s["time"].split(":"))
        out.append((datetime.combine(d, time(hh, mm), tzinfo=tz), float(s["amount"]), s.get("note", "")))
    return out


def used(m, start, end, tz):
    """Units scheduled in [start, end)."""
    if end <= start:
        return 0.0
    total, d = 0.0, start.date()
    while d <= end.date():
        for dt, q, _ in doses_on(m, d, tz):
            if start <= dt < end:
                total += q
        d += timedelta(days=1)
    return total


def left(m, when, tz):
    s = m.get("stock", {"units": 0, "as_of": when.date().isoformat()})
    return float(s["units"]) - used(m, parse_moment(s["as_of"], tz), when, tz)


def runs_out(m, tz, horizon_days=1100):
    """Moment of the first dose the stock cannot cover (None if never)."""
    if m.get("as_needed") or m.get("paused"):
        return None
    s = m.get("stock", {"units": 0, "as_of": date.today().isoformat()})
    rest = float(s["units"])
    start = parse_moment(s["as_of"], tz)
    d = start.date()
    end = parse_date(m["end"]) if m.get("end") else None
    for _ in range(horizon_days):
        if end and d > end:
            return None
        for dt, q, _ in doses_on(m, d, tz):
            if dt < start:
                continue
            if rest + 1e-9 < q:
                return dt
            rest -= q
        d += timedelta(days=1)
    return None


def packs(units, m):
    per = float(m.get("units_per_pack") or 0)
    return T("packs", n=fmt_num(round(units / per, 1))) if per else ""


def by_person(items, key=lambda x: x):
    groups = {}
    for it in items:
        groups.setdefault(key(it)["person"], []).append(it)
    return groups


# ---------------------------------------------------------------- commands

def cmd_today(data, args):
    tz = tz_of(data)
    cur = now(data, args)
    day = parse_date(args.date) if args.date else cur.date()
    rows = sorted(((dt, m["person"], m, q, note) for m in data["medications"]
                   for dt, q, note in doses_on(m, day, tz)), key=lambda r: (r[0], r[1]))
    print(T("today", d=fmt_date(day)) if day == cur.date() else fmt_date(day)[:1].upper() + fmt_date(day)[1:])
    if not rows:
        print(L["none"])
    last = None
    for dt, person, m, q, note in rows:
        hhmm = dt.strftime("%H:%M")
        if hhmm != last:
            last = hhmm
            past = L["past"] if day == cur.date() and dt <= cur else ""
            print("\n" + T("at", t=hhmm) + past)
        extra = f" - {note}" if note else ""
        flag = L["ran_out_flag"] if left(m, dt, tz) + 1e-9 < q else ""
        print(f"    {person}: {label(m)} - {fmt_num(q)} {form(m, q)}{extra}{flag}")
    as_needed = [m for m in data["medications"] if m.get("as_needed")]
    if as_needed:
        print(L["as_needed_head"])
        for m in as_needed:
            print(f"    {m['person']}: {label(m)}" + (f" - {m['note']}" if m.get("note") else ""))


def cmd_stock(data, args):
    tz = tz_of(data)
    cur = now(data, args)
    print(T("stock_head", d=fmt_date(cur.date()), t=cur.strftime("%H:%M")))
    for person, meds in by_person(data["medications"]).items():
        print(f"\n{person}")
        for m in meds:
            if m.get("as_needed"):
                print(f"  {label(m)}: {L['as_needed']}")
                continue
            if m.get("paused"):
                print(f"  {label(m)}: {L['paused']}")
                continue
            r = max(left(m, cur, tz), 0)
            e = runs_out(m, tz)
            line = f"  {label(m)}: {fmt_num(round(r, 1))} {form(m, r)}"
            if packs(r, m):
                line += f" ({packs(r, m)})"
            if e is None:
                line += T("until_end", d=fmt_date(parse_date(m["end"]))) if m.get("end") else L["no_future"]
            elif e <= cur:
                line += " - " + T("ran_out", d=fmt_date(e.date()))
            else:
                line += " - " + T("runs_out", d=fmt_date(e.date()), n=(e.date() - cur.date()).days)
            print(line)


def refill_plan(data, cur):
    tz = tz_of(data)
    lead = int(data["settings"]["lead_days"])
    cover = int(data["settings"]["cover_days"])
    status = [(m, e) for m in data["medications"] if (e := runs_out(m, tz)) is not None]
    if not status:
        return None, []
    # Visit when the first medication enters its notice period (never before today).
    first = min(e for _, e in status)
    visit = max(cur.date(), (first - timedelta(days=lead)).date())
    # Next visit expected 'cover' days later: get everything that would run out before then + notice.
    horizon = datetime.combine(visit, time(23, 59), tzinfo=tz) + timedelta(days=cover + lead)
    items = []
    for m, e in sorted(status, key=lambda x: x[1]):
        if e > horizon:
            continue
        need = used(m, cur, horizon, tz) - max(left(m, cur, tz), 0)
        per = float(m.get("units_per_pack") or 0)
        n = max(1, math.ceil(need / per - 1e-9)) if per else None
        note = ""
        cap = m.get("max_packs_per_prescription")
        if n and cap and n > cap:
            note, n = T("cap", n=n, m=cap), cap
        items.append({"med": m, "runs_out": e, "packs": n, "note": note})
    return visit, items


def cmd_refill(data, args):
    cur = now(data, args)
    visit, items = refill_plan(data, cur)
    if visit is None:
        print(L["nothing"])
        return
    today = cur.date()
    cover = int(data["settings"]["cover_days"])
    if visit <= today:
        print(T("go_now", d=fmt_date(today)))
    else:
        print(T("go_on", d=fmt_date(visit), n=(visit - today).days))
    print(T("one_visit", n=cover))
    groups = ((L["doctor"], [i for i in items if i["med"].get("prescription", True)]),
              (L["otc"], [i for i in items if not i["med"].get("prescription", True)]))
    for title, group in groups:
        if not group:
            continue
        print(f"\n{title}:")
        for person, its in by_person(group, key=lambda i: i["med"]).items():
            print(f"  {person}")
            for i in its:
                e = i["runs_out"]
                qty = T("packs", n=i["packs"]) if i["packs"] else L["qty_unknown"]
                if e <= cur:
                    when = T("ran_out", d=fmt_date(e.date()))
                elif e.date() <= visit:
                    when = T("before_visit", d=fmt_date(e.date()))
                else:
                    when = T("runs_out_short", d=fmt_date(e.date()))
                print(f"    - {label(i['med'])}: {qty} ({when})" + (f" - {i['note']}" if i["note"] else ""))
    print("\n" + T("rest", d=fmt_date(visit + timedelta(days=cover))))


def set_stock(m, units, cur):
    m["stock"] = {"units": round(units, 3), "as_of": cur.strftime("%Y-%m-%dT%H:%M")}


def report_runout(m, tz):
    e = runs_out(m, tz)
    if e:
        print(T("now_ends", d=fmt_date(e.date())))


def cmd_buy(data, args):
    tz = tz_of(data)
    cur = now(data, args)
    m = find(data, args.id)
    per = float(m.get("units_per_pack") or 0)
    if args.units is not None:
        added = args.units
    elif per:
        added = args.packs * per
    else:
        sys.exit(T("need_units", i=m["id"]))
    before = max(left(m, cur, tz), 0)
    set_stock(m, before + added, cur)
    save(args.file, data)
    print(T("bought", p=m["person"], n=m["name"], a=fmt_num(round(before, 1)), b=fmt_num(added),
            c=fmt_num(round(before + added, 1)), f=form(m)))
    report_runout(m, tz)


def cmd_count(data, args):
    tz = tz_of(data)
    cur = now(data, args)
    m = find(data, args.id)
    estimated = max(left(m, cur, tz), 0)
    set_stock(m, args.units, cur)
    save(args.file, data)
    print(T("counted", p=m["person"], n=m["name"], a=fmt_num(round(estimated, 1)), b=fmt_num(args.units)))
    report_runout(m, tz)


def cmd_freeze(data, args):
    """Run BEFORE changing schedule or dose, so past use stays computed with the old therapy."""
    tz = tz_of(data)
    cur = now(data, args)
    meds = data["medications"] if args.id in ("all", "tutti") else [find(data, args.id)]
    for m in meds:
        if m.get("as_needed") or "stock" not in m:
            continue
        r = max(left(m, cur, tz), 0)
        set_stock(m, r, cur)
        print(T("frozen", p=m["person"], n=m["name"], a=fmt_num(round(r, 1)), f=form(m)))
    save(args.file, data)


def cmd_check(data, args):
    errors, ids = [], set()
    for i, m in enumerate(data["medications"]):
        where = m.get("id", f"medication #{i + 1}")
        for field in ("id", "person", "name"):
            if not m.get(field):
                errors.append(f"{where}: missing '{field}'")
        if m.get("id") in ids:
            errors.append(f"{where}: duplicate id")
        ids.add(m.get("id"))
        if not m.get("as_needed"):
            if not m.get("schedule"):
                errors.append(f"{where}: missing 'schedule' (or mark it 'as_needed')")
            if "stock" not in m:
                errors.append(f"{where}: missing starting 'stock'")
            if not m.get("units_per_pack"):
                errors.append(f"{where}: missing 'units_per_pack'")
        try:
            for d in range(7):
                active_on(m, date.today() + timedelta(days=d))
            for s in m.get("schedule", []):
                hh, mm = map(int, s["time"].split(":"))
                float(s["amount"])
            if "stock" in m:
                parse_moment(m["stock"]["as_of"], tz_of(data))
        except Exception as e:  # noqa: BLE001
            errors.append(f"{where}: {e!r}")
    if errors:
        print(L["bad"])
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    print(T("ok", m=len(data["medications"]), p=len({m["person"] for m in data["medications"]})))


def main():
    global L
    p = argparse.ArgumentParser(description="Family medications")
    p.add_argument("--file", required=True, help="path to the JSON data file")
    p.add_argument("--lang", choices=sorted(TEXT), help="output language (default: settings.language)")
    p.add_argument("--now", help="pretend it is another moment (YYYY-MM-DDTHH:MM), for testing")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("today"); s.add_argument("--date")
    sub.add_parser("stock")
    sub.add_parser("refill")
    s = sub.add_parser("buy"); s.add_argument("id"); s.add_argument("packs", type=float, nargs="?", default=1)
    s.add_argument("--units", type=float)
    s = sub.add_parser("count"); s.add_argument("id"); s.add_argument("units", type=float)
    s = sub.add_parser("freeze"); s.add_argument("id", help="medication id, or 'all'")
    sub.add_parser("check")
    args = p.parse_args()
    data = load(args.file)
    L = TEXT.get(args.lang or data["settings"].get("language", "en"), TEXT["en"])
    {"today": cmd_today, "stock": cmd_stock, "refill": cmd_refill, "buy": cmd_buy,
     "count": cmd_count, "freeze": cmd_freeze, "check": cmd_check}[args.command](data, args)


if __name__ == "__main__":
    main()
