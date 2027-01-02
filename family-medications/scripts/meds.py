#!/usr/bin/env python3
"""Calculations for the family-medications skill. Python standard library only.

Core idea: the described therapy is assumed to be followed, so stock goes down
on its own, starting from the last count (or purchase) and subtracting every
scheduled dose up to now. 'update' writes that result down as the new starting
point, so the file shows the current stock; it never changes any other result.

Commands (add --lang it for Italian output, default en):
  today    [--date YYYY-MM-DD]        who takes what (today or another day)
  stock                               what is left of each medication and when it runs out
  refill                              what to ask the doctor for, and when to go
  remind   [--days N]                 same as refill, but only if something is due within N days (default 7)
  message  [--doctor X] [--sign Y]    the same requests as a message for the doctor, ready to paste;
                                      anything after a line with --- is for the family, not for the doctor
  request  ID|all [PACKS]             record that the doctor was asked for the prescription (0 packs = undo)
  form     [ID ...]                   confirmation form (HTML) for what was collected at the pharmacy
  collect  ID=PACKSxUNITS ...         record what was collected, with the units printed on the real box
                                      (updates the file); mixed boxes ID=1x28+1x30; ID=0 = not collected yet
  update                              bring the stock of every medication up to now (updates the file)
  lost     ID UNITS                   units lost, broken or taken in excess (updates the file)
  skipped  ID UNITS                   units of doses not taken, so still at home (updates the file)
  count    ID UNITS                   correct stock with a real count (updates the file)
  freeze   ID|all                     freeze estimated stock (before changing a therapy)
  check                               validate the data file

Every command checks the data file first and stops if something in it is wrong:
a mistake must never make a medication silently disappear from the list.

Data files written with the earlier Italian field names are read as well.
"""
import argparse
import calendar
import json
import math
import os
import re
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

DEFAULT_SETTINGS = {
    "timezone": "Europe/Rome",
    "lead_days": 7,       # days of notice needed for prescription + pharmacy
    "cover_days": 30,     # every visit should cover at least this many days
    "request_valid_days": 30,  # after this, an uncollected prescription must be asked for again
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
        "paused": "paused", "pack": "{n} pack", "packs": "{n} packs", "until_end": " - therapy ends {d}, enough",
        "no_future": " - no future doses", "ran_out": "RAN OUT on {d}", "runs_out": "runs out {d} (in {n} days)",
        "nothing": "No medication with stock to track.",
        "go_now": "See the doctor: NOW (today, {d})", "go_on": "Next suggested visit: {d} (in {n} days)",
        "one_visit": "One visit covers about {n} days for the whole family.",
        "doctor": "Ask the doctor for", "otc": "Buy at the pharmacy, no prescription needed",
        "before_visit": "runs out {d}, before the visit",
        "runs_out_short": "runs out {d}", "cap": "{n} packs needed, the doctor can prescribe {m} at a time",
        "rest": "Everything else lasts past the following visit (around {d}).",
        "bought": "{p} - {n}: {a} + {b} = {c} {f}", "now_ends": "  Now runs out {d}.",
        "counted": "{p} - {n}: estimated {a}, counted {b}.", "frozen": "{p} - {n}: stock frozen at {a} {f}",
        "updated": "Stock updated to {d}, {t}.", "moved": "{p} - {n}: {a} {s} {b} = {c} {f}",
        "too_many": "{p} - {n}: only {a} left by the estimate, so {b} cannot be removed. Count them and use 'count'.",
        "no_stock": "{i} has no stock to correct.",
        "no_id": "No medication with id '{i}'. Ids: {l}",
        "bad": "Problems in the file:", "ok": "File OK: {m} medications, {p} people.",
        "unit": "units",
        "pharmacy_now": "Pharmacy: NOW (today, {d})", "pharmacy_on": "Pharmacy: by {d} (in {n} days)",
        "pending": "Already requested, collect at the pharmacy", "asked_on": "asked on {d}",
        "following": "Following visit: {d}, because this one cannot cover everything: {l}.",
        "missing": "Still to collect at the pharmacy", "missing_line": "{q}, reminder from {d}",
        "not_collected": "{p} - {n}: not collected, still to get {q}.",
        "still_ask": "{p} - {n}: not collected, and no prescription was recorded: it stays on the doctor's list.",
        "remind_on": "REMIND ON {d} ({iso})", "nothing_to_collect": "Nothing is waiting to be collected.",
        "bad_collect": "Not understood: '{x}'. Use ID=PACKSxUNITS (dad-ramipril=1x28) or ID=0.",
        "twice": "'{i}' appears more than once.", "size": "  This box holds {a}, the usual one {b}.",
        "f_title": "Confirm what you collected at the pharmacy", "f_packs": "Boxes", "f_each": "{f} per box",
        "f_total": "Adding {n} {f}", "f_none": "Not collected: I will remind you", "f_part": "- the rest stays to collect",
        "f_confirm": "Confirm", "f_error": "Check the numbers for {m}", "f_zero": "not collected",
        "f_message": "Collected at the pharmacy:", "f_less": "Fewer", "f_more": "More",
        "nothing_due": "NOTHING TO DO", "requested": "{p} - {n}: requested, {q}",
        "unrequested": "{p} - {n}: request removed.",
        "msg_hello": "Hello", "msg_intro": "we would need these prescriptions:", "msg_bye": "Thank you",
        "box": "1 box", "boxes": "{n} boxes", "msg_no_strength": "No strength on file: {l}",
        "msg_early": "Not due yet: the next visit is {d}.",
        "msg_shared": "Shared box, asked for in {p}'s name: {l}",
        "none_to_request": "Nothing to ask the doctor for now.",
        "not_requestable": "{i} is not tracked as a prescription (no prescription needed, or as needed).",
    },
    "it": {
        "days": ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica"],
        "months": ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"],
        "date": "{wd} {d} {m}",
        "today": "Oggi, {d}", "none": "  Nessuna dose prevista.", "at": "  ore {t}", "past": "  (già passate)",
        "ran_out_flag": "  !! FINITO, va ricomprato", "as_needed_head": "\n  Al bisogno (non conteggiati nelle scorte):",
        "stock_head": "Scorte stimate al {d}, ore {t}", "as_needed": "al bisogno, non stimato",
        "paused": "sospeso", "pack": "{n} conf.", "packs": "{n} conf.", "until_end": " - terapia fino al {d}, basta",
        "no_future": " - nessuna dose futura", "ran_out": "FINITO da {d}", "runs_out": "finisce {d} (tra {n} gg)",
        "nothing": "Nessun farmaco con scorta da calcolare.",
        "go_now": "Andare dal medico: SUBITO (oggi, {d})", "go_on": "Prossima visita consigliata: {d} (tra {n} gg)",
        "one_visit": "Una sola visita copre circa {n} giorni per tutta la famiglia.",
        "doctor": "Da chiedere al medico", "otc": "Da comprare in farmacia senza ricetta",
        "before_visit": "finisce {d}, prima della visita",
        "runs_out_short": "finisce {d}", "cap": "servirebbero {n} confezioni, il medico ne può prescrivere {m} per ricetta",
        "rest": "Tutto il resto basta oltre la visita successiva (circa {d}).",
        "bought": "{p} - {n}: {a} + {b} = {c} {f}", "now_ends": "  Ora finisce {d}.",
        "counted": "{p} - {n}: stimate {a}, contate {b}.", "frozen": "{p} - {n}: scorta fissata a {a} {f}",
        "updated": "Scorte aggiornate a {d}, ore {t}.", "moved": "{p} - {n}: {a} {s} {b} = {c} {f}",
        "too_many": "{p} - {n}: ne risultano solo {a}, non se ne possono togliere {b}. Contale e usa 'count'.",
        "no_stock": "{i} non ha una scorta da correggere.",
        "no_id": "Nessun farmaco con id '{i}'. Id presenti: {l}",
        "bad": "Problemi nel file:", "ok": "File valido: {m} farmaci, {p} persone.",
        "unit": "unità",
        "pharmacy_now": "Farmacia: SUBITO (oggi, {d})", "pharmacy_on": "Farmacia: entro {d} (tra {n} gg)",
        "pending": "Già chiesti al medico, da ritirare in farmacia", "asked_on": "chiesto {d}",
        "following": "Visita successiva: {d}, perché questa non basta a coprire tutto: {l}.",
        "missing": "Ancora da ritirare in farmacia", "missing_line": "{q}, promemoria dal {d}",
        "not_collected": "{p} - {n}: non ritirato, resta da prendere {q}",
        "still_ask": "{p} - {n}: non ritirato, e la ricetta non risulta chiesta: resta nella lista del medico.",
        "remind_on": "PROMEMORIA IL {d} ({iso})", "nothing_to_collect": "Nessun farmaco in attesa di ritiro.",
        "bad_collect": "Non capito: '{x}'. Usa ID=CONFEZIONIxUNITA (papa-ramipril=1x28) oppure ID=0.",
        "twice": "'{i}' compare più di una volta.", "size": "  Questa scatola ne contiene {a}, quella solita {b}.",
        "f_title": "Conferma cosa hai ritirato in farmacia", "f_packs": "Scatole", "f_each": "{f} per scatola",
        "f_total": "Aggiungo {n} {f}", "f_none": "Non ritirato: te lo ricordo io", "f_part": "- il resto rimane da ritirare",
        "f_confirm": "Conferma", "f_error": "Controlla i numeri di {m}", "f_zero": "non ritirato",
        "f_message": "Ritirato in farmacia:", "f_less": "Meno", "f_more": "Più",
        "nothing_due": "NIENTE DA FARE", "requested": "{p} - {n}: segnato come chiesto al medico, {q}",
        "unrequested": "{p} - {n}: richiesta tolta.",
        "msg_hello": "Buongiorno", "msg_intro": "avremmo bisogno di queste ricette:", "msg_bye": "Grazie",
        "box": "1 scatola", "boxes": "{n} scatole", "msg_no_strength": "Senza dosaggio nei dati: {l}",
        "msg_early": "Non è ancora il momento: la prossima visita è {d}.",
        "msg_shared": "Scatola condivisa, chiesta a nome di {p}: {l}",
        "none_to_request": "Per ora non c'è niente da chiedere al medico.",
        "not_requestable": "{i} non è seguito come ricetta (senza ricetta, oppure al bisogno).",
    },
}
SINGULAR = {
    "tablets": "tablet", "capsules": "capsule", "vials": "vial", "sachets": "sachet", "patches": "patch",
    "compresse": "compressa", "capsule": "capsula", "flaconcini": "flaconcino", "bustine": "bustina",
    "fiale": "fiala", "cerotti": "cerotto", "supposte": "supposta", "siringhe": "siringa",
}

MED_FIELDS = {"id", "person", "name", "strength", "form", "units_per_pack", "schedule", "days", "start", "end",
              "stock", "as_needed", "prescription", "max_packs_per_prescription", "paused", "note", "requested",
              "last_pack_units", "to_collect", "restocked", "also_for"}
THERAPY_FIELDS = {"person", "schedule", "days", "start", "end"}  # of each person in "also_for"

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
    if not isinstance(data, dict) or not isinstance(data.get("medications", data.get("farmaci")), list):
        sys.exit(f"Not a family-medications file (no 'medications' list): {path}")
    legacy_italian = "farmaci" in data
    data = to_english(data)
    settings = dict(DEFAULT_SETTINGS)
    if legacy_italian:
        settings["language"] = "it"
    settings.update(data.get("settings", {}))
    data["settings"] = settings
    return data


def save(path, data):
    # Write next to the file and swap, so an interrupted save cannot leave half a file.
    tmp = Path(f"{path}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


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

def therapies(m):
    """One therapy per person taking this medication: usually one, more when a box is shared."""
    own = {k: m[k] for k in ("id", "as_needed", "paused") if k in m}
    return [m] + [{**t, **own} for t in m.get("also_for", [])]


def people(m):
    return ", ".join(t["person"] for t in therapies(m))


def last_day(m):
    """Last day of therapy for the whole box (None if someone goes on with no end)."""
    ends = [t.get("end") for t in therapies(m)]
    return max(map(parse_date, ends)) if all(ends) else None


def active_on(m, d):
    """m is one person's therapy."""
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
    if isinstance(days, dict) and "monthly" in days:  # the 31st falls on the last day of a shorter month
        return d.day == min(int(days["monthly"]), calendar.monthrange(d.year, d.month)[1])
    raise ValueError(f"Unrecognised 'days' for {m['id']}: {days}")


def doses_on(m, d, tz):
    """(moment, units, note, person) of everyone who uses this box, in order of time."""
    out = []
    for t in therapies(m):
        for s in t.get("schedule", []) if active_on(t, d) else []:
            hh, mm = map(int, s["time"].split(":"))
            out.append((datetime.combine(d, time(hh, mm), tzinfo=tz), float(s["amount"]), s.get("note", ""), t["person"]))
    return sorted(out, key=lambda dose: dose[0])


def used(m, start, end, tz):
    """Units scheduled in [start, end)."""
    if end <= start:
        return 0.0
    total, d = 0.0, start.date()
    while d <= end.date():
        for dt, q, *_ in doses_on(m, d, tz):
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
    end = last_day(m)
    for _ in range(horizon_days):
        if end and d > end:
            return None
        for dt, q, *_ in doses_on(m, d, tz):
            if dt < start:
                continue
            if rest + 1e-9 < q:
                return dt
            rest -= q
        d += timedelta(days=1)
    return None


def fmt_packs(n):
    return T("pack" if n == 1 else "packs", n=fmt_num(n))


def packs(units, m):
    per = float(m.get("units_per_pack") or 0)
    return fmt_packs(round(units / per, 1)) if per else ""


def stopped(m, cur):
    end = last_day(m)
    return bool(m.get("paused") or (end and end < cur.date()))


def pending(m, data, cur):
    """Packs already asked for and not collected yet (0 once the request has expired)."""
    q = m.get("requested")
    if not q or stopped(m, cur) or (cur.date() - parse_date(q["on"])).days > int(data["settings"]["request_valid_days"]):
        return 0
    return q["packs"]


def pack_size(m):
    """Units to expect per box: if the last box held fewer than the prescribed one, plan on fewer."""
    usual = float(m["units_per_pack"])
    return min(usual, float(m.get("last_pack_units", usual)))


def missing(data, cur):
    """What was marked as not collected (a lapsed prescription goes back to the doctor's list)."""
    return [m for m in data["medications"] if m.get("to_collect") and not stopped(m, cur)
            and (not m.get("prescription", True) or pending(m, data, cur))]


def with_packs(m, n, cur, tz):
    """Copy of the medication as if n more packs were already at home."""
    units = max(left(m, cur, tz), 0) + n * pack_size(m)
    return {**m, "stock": {"units": units, "as_of": cur.isoformat()}}


def by_person(items, key=lambda x: x):
    groups = {}
    for it in items:
        groups.setdefault(people(key(it)), []).append(it)
    return groups


# ---------------------------------------------------------------- commands

def cmd_today(data, args):
    tz = tz_of(data)
    cur = now(data, args)
    day = parse_date(args.date) if args.date else cur.date()
    rows = []
    for m in data["medications"]:
        together = {}  # units of the same box due at the same moment
        for dt, q, note, person in doses_on(m, day, tz):
            together[dt] = together.get(dt, 0) + q
            # Doses before the last update are already out of the stock: nothing to warn about.
            counted = "stock" in m and dt < parse_moment(m["stock"]["as_of"], tz)
            short = not counted and left(m, dt, tz) + 1e-9 < together[dt]
            rows.append((dt, person, m, q, note, short))
    rows.sort(key=lambda r: (r[0], r[1]))
    print(T("today", d=fmt_date(day)) if day == cur.date() else fmt_date(day)[:1].upper() + fmt_date(day)[1:])
    if not rows:
        print(L["none"])
    last = None
    for dt, person, m, q, note, short in rows:
        hhmm = dt.strftime("%H:%M")
        if hhmm != last:
            last = hhmm
            past = L["past"] if day == cur.date() and dt <= cur else ""
            print("\n" + T("at", t=hhmm) + past)
        extra = f" - {note}" if note else ""
        flag = L["ran_out_flag"] if short else ""
        print(f"    {person}: {label(m)} - {fmt_num(q)} {form(m, q)}{extra}{flag}")
    as_needed = [m for m in data["medications"] if m.get("as_needed")]
    if as_needed:
        print(L["as_needed_head"])
        for m in as_needed:
            print(f"    {people(m)}: {label(m)}" + (f" - {m['note']}" if m.get("note") else ""))
    if day == cur.date():
        print_missing(data, cur)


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
                line += T("until_end", d=fmt_date(last_day(m))) if last_day(m) else L["no_future"]
            elif e <= cur:
                line += " - " + T("ran_out", d=fmt_date(e.date()))
            else:
                line += " - " + T("runs_out", d=fmt_date(e.date()), n=(e.date() - cur.date()).days)
            print(line)


def due_day(meds, data, cur):
    """Day to act: when the first medication enters its notice period, never before today."""
    ends = [e for m in meds if (e := runs_out(m, tz_of(data))) is not None]
    if not ends:
        return None
    return max(cur.date(), (min(ends) - timedelta(days=int(data["settings"]["lead_days"]))).date())


def to_get(meds, day, data, cur):
    """Everything that would run out before the trip after this one, plus notice, with packs needed."""
    tz = tz_of(data)
    span = int(data["settings"]["cover_days"]) + int(data["settings"]["lead_days"])
    horizon = datetime.combine(day, time(23, 59), tzinfo=tz) + timedelta(days=span)
    items = []
    for m in meds:
        e = runs_out(m, tz)
        if e is None or e > horizon:
            continue
        need = used(m, cur, horizon, tz) - max(left(m, cur, tz), 0)
        n = max(1, math.ceil(need / pack_size(m) - 1e-9))
        cap = m.get("max_packs_per_prescription")
        note = ""
        if cap and n > cap and m.get("prescription", True):
            note, n = T("cap", n=n, m=cap), cap
        items.append({"med": m, "runs_out": e, "packs": n, "note": note})
    return sorted(items, key=lambda i: i["runs_out"])


def print_missing(data, cur):
    items = missing(data, cur)
    if items:
        print_group(L["missing"], [{"med": m} for m in items], lambda i: T(
            "missing_line", q=fmt_packs(i["med"]["to_collect"]["packs"]),
            d=fmt_date(parse_date(i["med"]["to_collect"]["remind_on"]))))


def refill_plan(data, cur):
    """Doctor and pharmacy are planned apart, so an over-the-counter item never causes a visit."""
    tz = tz_of(data)
    waiting = [m for m in data["medications"] if pending(m, data, cur)]
    # Packs already requested count as if they were at home: no need to ask for them again.
    rx = [with_packs(m, pending(m, data, cur), cur, tz) if m in waiting else m
          for m in data["medications"] if m.get("prescription", True)]
    otc = [m for m in data["medications"] if not m.get("prescription", True)]
    visit, shop = due_day(rx, data, cur), due_day(otc, data, cur)
    if visit and shop:
        shop = min(visit, shop)  # one trip when possible
    ask = to_get(rx, visit, data, cur) if visit else []
    buy = to_get(otc, shop, data, cur) if shop else []
    following, short = None, []
    if any(i["note"] for i in ask):
        got = {i["med"]["id"]: i["packs"] for i in ask}
        after = [with_packs(m, got[m["id"]], cur, tz) if m["id"] in got else m for m in rx]
        following = max(due_day(after, data, cur), visit + timedelta(days=1))
        short = [i["med"] for i in ask if i["note"]]
    return {"visit": visit, "shop": shop, "ask": ask, "buy": buy, "waiting": waiting,
            "following": following, "short": short}


def print_group(title, items, line):
    print(f"\n{title}:")
    for person, its in by_person(items, key=lambda i: i["med"]).items():
        print(f"  {person}")
        for i in its:
            print(f"    - {label(i['med'])}: {line(i)}")


def print_plan(plan, data, cur):
    tz, today, cover = tz_of(data), cur.date(), int(data["settings"]["cover_days"])
    visit, shop = plan["visit"], plan["shop"]

    def when(e, trip):
        if e is None:
            return ""
        if e <= cur:
            return T("ran_out", d=fmt_date(e.date()))
        return T("before_visit" if e.date() <= trip else "runs_out_short", d=fmt_date(e.date()))

    def line(trip):
        return lambda i: (f"{fmt_packs(i['packs'])} ({when(i['runs_out'], trip)})"
                          + (f" - {i['note']}" if i["note"] else ""))

    def day_line(now_key, on_key, day):
        return T(now_key, d=fmt_date(day)) if day <= today else T(on_key, d=fmt_date(day), n=(day - today).days)

    if visit:
        print(day_line("go_now", "go_on", visit))
        if not plan["following"]:
            print(T("one_visit", n=cover))
    if plan["buy"] and shop != visit:
        print(day_line("pharmacy_now", "pharmacy_on", shop))
    if plan["waiting"]:
        def waiting_line(i):
            m = i["med"]
            bits = [T("asked_on", d=fmt_date(parse_date(m["requested"]["on"]))), when(runs_out(m, tz), today)]
            return f"{fmt_packs(m['requested']['packs'])} ({', '.join(b for b in bits if b)})"
        print_group(L["pending"], [{"med": m} for m in plan["waiting"]], waiting_line)
    if plan["ask"]:
        print_group(L["doctor"], plan["ask"], line(visit))
    if plan["buy"]:
        print_group(L["otc"], plan["buy"], line(shop))
    if plan["following"]:
        print("\n" + T("following", d=fmt_date(plan["following"]),
                       l=", ".join(f"{label(m)} ({people(m)})" for m in plan["short"])))
    elif visit:
        print("\n" + T("rest", d=fmt_date(visit + timedelta(days=cover))))


def cmd_refill(data, args):
    cur = now(data, args)
    plan = refill_plan(data, cur)
    if not (plan["visit"] or plan["shop"] or plan["waiting"]):
        print(L["nothing"])
        return
    print_plan(plan, data, cur)


def cmd_message(data, args):
    """Only writes the text: the request is recorded with 'request', once it has really been sent."""
    cur = now(data, args)
    plan = refill_plan(data, cur)
    ask = plan["ask"]
    if not ask:
        print(L["none_to_request"])
        return
    patients = {}  # a prescription is made out to one person, even for a shared box
    for i in ask:
        patients.setdefault(i["med"]["person"], []).append(i)
    print(" ".join(x for x in (L["msg_hello"], args.doctor) if x) + ",\n" + L["msg_intro"])
    for person, items in patients.items():
        print(f"\n{person}")
        for i in items:
            print(f"- {label(i['med'])}: " + (L["box"] if i["packs"] == 1 else T("boxes", n=i["packs"])))
    print("\n" + L["msg_bye"] + (f",\n{args.sign}" if args.sign else ""))
    meds = [i["med"] for i in ask]
    notes = []
    if (plan["visit"] - cur.date()).days > 7:
        notes.append(T("msg_early", d=fmt_date(plan["visit"])))
    if bare := [f"{m['name']} ({people(m)})" for m in meds if not m.get("strength")]:
        notes.append(T("msg_no_strength", l=", ".join(bare)))
    notes += [T("msg_shared", p=m["person"], l=f"{label(m)} ({people(m)})") for m in meds if m.get("also_for")]
    if notes:
        print("\n---\n" + "\n".join(notes))


def cmd_remind(data, args):
    """For the scheduled check: speak only if something falls due before the next check."""
    cur = now(data, args)
    plan = refill_plan(data, cur)
    limit = cur.date() + timedelta(days=args.days)
    otc_missing = [m for m in missing(data, cur) if not m.get("prescription", True)]
    if plan["waiting"] or otc_missing or any(d and d < limit for d in (plan["visit"], plan["shop"])):
        print_plan(plan, data, cur)
        print_missing(data, cur)
    else:
        print(L["nothing_due"])


def cmd_request(data, args):
    cur = now(data, args)
    if args.id == "all":
        wanted = [(find(data, i["med"]["id"]), i["packs"] + pending(i["med"], data, cur))
                  for i in refill_plan(data, cur)["ask"]]
        if not wanted:
            sys.exit(L["none_to_request"])
    else:
        m = find(data, args.id)
        if m.get("as_needed") or not m.get("prescription", True):
            sys.exit(T("not_requestable", i=m["id"]))
        wanted = [(m, args.packs)]
    for m, n in wanted:
        if n:
            m["requested"] = {"packs": n, "on": cur.date().isoformat()}
            print(T("requested", p=people(m), n=label(m), q=fmt_packs(n)))
        else:
            m.pop("requested", None)
            m.pop("to_collect", None)
            print(T("unrequested", p=people(m), n=label(m)))
    save(args.file, data)


def set_stock(m, units, cur):
    m["stock"] = {"units": round(units, 3), "as_of": cur.strftime("%Y-%m-%dT%H:%M")}


def report_runout(m, tz):
    e = runs_out(m, tz)
    if e:
        print(T("now_ends", d=fmt_date(e.date())))


def to_confirm(data, cur, ids=()):
    """(medication, packs expected) to put in the collection form."""
    plan = refill_plan(data, cur)
    planned = {i["med"]["id"]: i["packs"] for i in plan["ask"] + plan["buy"]}

    def packs_for(m):
        return pending(m, data, cur) or (m.get("to_collect") or {}).get("packs") or planned.get(m["id"], 1)

    if ids:
        return [(m, packs_for(m)) for m in (find(data, i) for i in dict.fromkeys(ids))]
    soon = cur.date() + timedelta(days=int(data["settings"]["lead_days"]))
    due = {m["id"] for m in plan["waiting"] + missing(data, cur)}
    if plan["shop"] and plan["shop"] <= soon:
        due |= {i["med"]["id"] for i in plan["buy"]}
    if not plan["waiting"] and plan["visit"] and plan["visit"] <= soon:
        due |= {i["med"]["id"] for i in plan["ask"]}  # collected without telling us about the request
    return [(m, packs_for(m)) for m in data["medications"] if m["id"] in due]


def cmd_form(data, args):
    items = to_confirm(data, now(data, args), args.ids)
    if not items:
        sys.exit(L["nothing_to_collect"])
    payload = {
        "text": {**{k[2:]: v for k, v in L.items() if k.startswith("f_")}, "decimal": "," if L is TEXT["it"] else "."},
        "items": [{"id": m["id"], "person": people(m), "label": label(m), "form": form(m), "packs": n,
                   "units": m.get("last_pack_units") or m.get("units_per_pack") or 1,
                   "need": n * float(m.get("units_per_pack") or 0)} for m, n in items]}
    # Names come from the family: keep them from closing the script tag.
    blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    page = (Path(__file__).resolve().parent.parent / "assets" / "collect-form.html").read_text(encoding="utf-8")
    print(page.replace("__TITLE__", L["f_title"]).replace("__DATA__", blob))


def parse_boxes(text):
    """'1x28' -> [(1, 28)]; '1x28+1x30' -> [(1, 28), (1, 30)]; '0' -> []."""
    if text == "0":
        return []
    boxes = []
    for part in text.split("+"):
        hit = re.fullmatch(r"(\d+)x(\d+(?:[.,]\d+)?)", part)
        if not hit or not int(hit[1]) or not float(hit[2].replace(",", ".")):
            raise ValueError(text)
        boxes.append((int(hit[1]), float(hit[2].replace(",", "."))))
    return boxes


def reminder_day(m, cur, tz):
    """In two days, or the day before the last dose is gone if that is sooner; never before tomorrow."""
    e = runs_out(m, tz)
    day = cur.date() + timedelta(days=2)
    if e:
        day = min(day, e.date() - timedelta(days=1))
    return max(day, cur.date() + timedelta(days=1))


def cmd_collect(data, args):
    tz = tz_of(data)
    cur = now(data, args)
    todo = []
    for text in args.items:  # read everything first: one mistake must not leave half a purchase saved
        mid, _, amount = text.partition("=")
        try:
            boxes = parse_boxes(amount)
        except ValueError:
            sys.exit(T("bad_collect", x=text))
        todo.append((find(data, mid), boxes))
        if sum(m["id"] == mid for m, _ in todo) > 1:
            sys.exit(T("twice", i=mid))
    expected = {m["id"]: n for m, n in to_confirm(data, cur, [m["id"] for m, _ in todo])}
    reminders = []
    for m, boxes in todo:
        got, added = sum(n for n, _ in boxes), sum(n * u for n, u in boxes)
        asked = pending(m, data, cur) or (m.get("to_collect") or {}).get("packs") or 0
        rx = m.get("prescription", True) and not m.get("as_needed")
        usual = float(m.get("units_per_pack") or 0)
        if boxes:
            if not m.get("as_needed"):
                before = max(left(m, cur, tz), 0)
                set_stock(m, before + added, cur)
                print(T("bought", p=people(m), n=label(m), a=fmt_num(round(before, 1)), b=fmt_num(added),
                        c=fmt_num(round(before + added, 1)), f=form(m)))
                report_runout(m, tz)
            m["last_pack_units"] = min(u for _, u in boxes)
            day, last = cur.date().isoformat(), m.get("restocked") or {}
            m["restocked"] = {"packs": got + (last["packs"] if last.get("on") == day else 0), "on": day}
            if usual and m["last_pack_units"] != usual:
                print(T("size", a=fmt_num(m["last_pack_units"]), b=fmt_num(usual)))
            # Fewer but bigger boxes can still be the whole prescription.
            still = 0 if added + 1e-9 >= asked * usual else max(asked - got, 0)
        else:
            still = asked or (0 if rx else expected[m["id"]])
        if still:
            if m.get("requested"):
                m["requested"]["packs"] = still
            day = reminder_day(m, cur, tz)
            m["to_collect"] = {"packs": still, "remind_on": day.isoformat()}
            reminders.append(day)
            print(T("not_collected", p=people(m), n=label(m), q=fmt_packs(still)))
        elif boxes:
            m.pop("requested", None)
            m.pop("to_collect", None)
        else:
            print(T("still_ask", p=people(m), n=label(m)))
    save(args.file, data)
    if reminders:
        print("\n" + T("remind_on", d=fmt_date(min(reminders)), iso=min(reminders).isoformat()))


def settle(m, cur, tz):
    """Make the stock on file the one of this moment.

    A medication that has run out stops at the first dose it could not cover: going on to
    now would hide since when it has been missing.
    """
    if m.get("as_needed") or "stock" not in m or parse_moment(m["stock"]["as_of"], tz) >= cur:
        return
    e = runs_out(m, tz)
    when = min(cur, e) if e else cur
    set_stock(m, max(left(m, when, tz), 0), when)


def cmd_update(data, args):
    cur = now(data, args)
    for m in data["medications"]:
        settle(m, cur, tz_of(data))
    save(args.file, data)
    print(T("updated", d=fmt_date(cur.date()), t=cur.strftime("%H:%M")))


def cmd_move(data, args):
    """lost / skipped: the scheduled doses are subtracted too, as always."""
    tz = tz_of(data)
    cur = now(data, args)
    m = find(data, args.id)
    if m.get("as_needed") or "stock" not in m:
        sys.exit(T("no_stock", i=m["id"]))
    before, units = max(left(m, cur, tz), 0), args.units
    if args.command == "lost" and units > before + 1e-9:
        sys.exit(T("too_many", p=people(m), n=label(m), a=fmt_num(round(before, 1)), b=fmt_num(units)))
    after = before - units if args.command == "lost" else before + units
    set_stock(m, after, cur)
    save(args.file, data)
    print(T("moved", p=people(m), n=label(m), a=fmt_num(round(before, 2)), s="-" if args.command == "lost" else "+",
            b=fmt_num(units), c=fmt_num(round(after, 2)), f=form(m)))
    report_runout(m, tz)


def cmd_count(data, args):
    tz = tz_of(data)
    cur = now(data, args)
    m = find(data, args.id)
    estimated = max(left(m, cur, tz), 0)
    set_stock(m, args.units, cur)
    save(args.file, data)
    print(T("counted", p=people(m), n=m["name"], a=fmt_num(round(estimated, 1)), b=fmt_num(args.units)))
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
        print(T("frozen", p=people(m), n=m["name"], a=fmt_num(round(r, 1)), f=form(m)))
    save(args.file, data)


def is_number(x, above=None, least=None, whole=False):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        return False
    return (above is None or x > above) and (least is None or x >= least) and (not whole or x == int(x))


def therapy_problems(m, attempt):
    """Schedule and days of one person."""
    for s in m.get("schedule", []):
        attempt(f"time in 'schedule': {s}", lambda: bool(time(*map(int, s["time"].split(":")))))
        attempt(f"amount in 'schedule' (must be more than 0): {s}", lambda: is_number(s["amount"], above=0))
    days = m.get("days", "all")
    if isinstance(days, dict):
        if "monthly" in days:
            attempt(f"'days' (a day from 1 to 31): {days}", lambda: "every" not in days
                    and is_number(days["monthly"], least=1, whole=True) and days["monthly"] <= 31)
        else:
            attempt(f"'days': {days}", lambda: is_number(days["every"], least=1, whole=True))
    elif isinstance(days, list):
        attempt(f"'days': {days}", lambda: bool(days))
    attempt(f"'days' ({days}), 'start' or 'end'", lambda: active_on({**m, "paused": False}, date.today()) in (True, False))
    attempt("dates: 'end' is before 'start'", lambda: not (m.get("start") and m.get("end"))
            or parse_date(m["start"]) <= parse_date(m["end"]))


def med_problems(m, tz):
    """Everything wrong with one medication, as short messages."""
    out = [f"missing '{k}'" for k in ("id", "person", "name") if not m.get(k)]
    out += [f"unknown field '{k}'" for k in m if k not in MED_FIELDS]
    if not m.get("as_needed"):
        out += [f"missing '{k}'" for k in ("schedule", "stock", "units_per_pack") if k not in m]
        if m.get("schedule") == []:
            out.append("empty 'schedule' (or mark it 'as_needed')")
    if "units_per_pack" in m and not is_number(m["units_per_pack"], above=0):
        out.append("'units_per_pack' must be more than 0")
    cap = m.get("max_packs_per_prescription")
    if cap is not None and not is_number(cap, least=1, whole=True):
        out.append("'max_packs_per_prescription' must be a whole number, 1 or more")

    def attempt(what, fn):
        try:
            if fn() is False:
                out.append(f"bad {what}")
        except Exception:  # noqa: BLE001 - any failure here means the value is unusable
            out.append(f"bad {what}")

    also = m.get("also_for", [])
    if not isinstance(also, list) or not all(isinstance(t, dict) for t in also):
        return out + ["'also_for' must be a list of people with their schedule"]
    names = [t.get("person") for t in [m, *also]]
    for t in also:
        out += [f"'also_for': unknown field '{k}'" for k in t if k not in THERAPY_FIELDS]
        if not t.get("person"):
            out.append("'also_for': missing 'person'")
        if not t.get("schedule") and not m.get("as_needed"):
            out.append(f"'also_for': missing 'schedule' for {t.get('person')}")
    if len(set(names)) < len(names):
        out.append("the same person appears twice")
    if any("," in str(n) for n in names):
        out.append("one name in 'person', no commas: the others who share the box go in 'also_for'")
    for t in [m, *also]:
        therapy_problems({**t, "id": m.get("id")}, attempt)
    if "stock" in m:
        attempt(f"'stock' (units 0 or more, and a date): {m['stock']}",
                lambda: is_number(m["stock"]["units"], least=0) and bool(parse_moment(m["stock"]["as_of"], tz)))
    if "last_pack_units" in m and not is_number(m["last_pack_units"], above=0):
        out.append("'last_pack_units' must be more than 0")
    if "to_collect" in m:
        attempt(f"'to_collect': {m['to_collect']}", lambda: is_number(m["to_collect"]["packs"], least=1, whole=True)
                and bool(parse_date(m["to_collect"]["remind_on"])))
    if "restocked" in m:
        attempt(f"'restocked': {m['restocked']}", lambda: is_number(m["restocked"]["packs"], least=1, whole=True)
                and bool(parse_date(m["restocked"]["on"])))
    if "requested" in m:
        attempt(f"'requested': {m['requested']}", lambda: is_number(m["requested"]["packs"], least=1, whole=True)
                and bool(parse_date(m["requested"]["on"])))
    return out


def problems(data):
    settings, out = data["settings"], []
    out += [f"settings: unknown field '{k}'" for k in settings if k not in DEFAULT_SETTINGS]
    for k, least in (("lead_days", 0), ("cover_days", 1), ("request_valid_days", 1)):
        if not is_number(settings[k], least=least, whole=True):
            out.append(f"settings: '{k}' must be a whole number, {least} or more")
    try:
        tz = tz_of(data)
    except Exception:  # noqa: BLE001
        return out + [f"settings: unknown timezone '{settings['timezone']}'"]
    ids = set()
    for i, m in enumerate(data["medications"]):
        if not isinstance(m, dict):
            out.append(f"medication #{i + 1}: not an object")
            continue
        where = m.get("id") or f"medication #{i + 1}"
        out += [f"{where}: {x}" for x in med_problems(m, tz)]
        if m.get("id") in ids:
            out.append(f"{where}: duplicate id")
        ids.add(m.get("id"))
    if not out:
        spelled = {}
        for m in data["medications"]:
            for t in therapies(m):
                spelled.setdefault(" ".join(t["person"].split()).casefold(), set()).add(t["person"])
        out += [f"the same person is written in different ways: {', '.join(sorted(v))}"
                for v in spelled.values() if len(v) > 1]
    return out


def cmd_check(data, args):
    print(T("ok", m=len(data["medications"]), p=len({t["person"] for m in data["medications"] for t in therapies(m)})))


def not_negative(text):
    x = float(text)
    if not is_number(x, least=0):
        raise ValueError
    return x


def positive(text):
    x = float(text.replace(",", "."))
    if not is_number(x, above=0):
        raise ValueError
    return x


def whole_packs(text):
    n = int(text)
    if n < 0:
        raise ValueError
    return n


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
    s = sub.add_parser("message"); s.add_argument("--doctor", default=""); s.add_argument("--sign", default="")
    s = sub.add_parser("remind"); s.add_argument("--days", type=whole_packs, default=7)
    s = sub.add_parser("request"); s.add_argument("id", help="medication id, or 'all'")
    s.add_argument("packs", type=whole_packs, nargs="?", default=1)
    s = sub.add_parser("form"); s.add_argument("ids", nargs="*", metavar="ID")
    s = sub.add_parser("collect"); s.add_argument("items", nargs="+", metavar="ID=PACKSxUNITS")
    s = sub.add_parser("count"); s.add_argument("id"); s.add_argument("units", type=not_negative)
    sub.add_parser("update")
    for name in ("lost", "skipped"):
        s = sub.add_parser(name); s.add_argument("id"); s.add_argument("units", type=positive)
    s = sub.add_parser("freeze"); s.add_argument("id", help="medication id, or 'all'")
    sub.add_parser("check")
    args = p.parse_args()
    data = load(args.file)
    L = TEXT.get(args.lang or data["settings"].get("language", "en"), TEXT["en"])
    if found := problems(data):
        print(L["bad"])
        for x in found:
            print(f"  - {x}")
        sys.exit(1)
    {"today": cmd_today, "stock": cmd_stock, "refill": cmd_refill, "message": cmd_message, "remind": cmd_remind,
     "request": cmd_request, "form": cmd_form, "collect": cmd_collect,
     "update": cmd_update, "lost": cmd_move, "skipped": cmd_move, "count": cmd_count, "freeze": cmd_freeze, "check": cmd_check}[args.command](data, args)


if __name__ == "__main__":
    main()
