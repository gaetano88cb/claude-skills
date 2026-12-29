import json
import os
import sys

import pytest

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import portfolio as P  # noqa: E402

CAT = P.load_json(P.CATALOG)
S = dict(P.DEFAULTS)


def pos(key, value, mix, qty=None, cost=None, liquid=False, excluded=False):
    return {"key": key, "isin": "", "ticker": key, "name": key, "quantity": qty, "value": float(value),
            "cost": cost, "liquid": liquid, "excluded": excluded, "mix": mix}


def plan(items, pid, **kw):
    st = dict(S, **kw.pop("settings", {}))
    return P.build_plan(items, CAT["portfolios"][pid], CAT, st, **kw)


# ---- catalogue

def test_catalogue_is_consistent():
    text = open(os.path.join(ROOT, "references", "portfolios.md"), encoding="utf-8").read()
    for pid, m in CAT["portfolios"].items():
        P.check_mix(m["targets"])
        assert "`%s`" % pid in text
    for d in (CAT["products"][c]["isin"] for c in CAT["products"]):
        assert P.valid_isin(d)
    assert all(P.valid_isin(i) for i in CAT["known"])
    for c in ("eq_world", "eq_dev_world"):
        assert sum(CAT["world_weights"][c].values()) == pytest.approx(1)


# ---- import

def write(tmp_path, text, name="p.csv", enc="utf-8"):
    f = tmp_path / name
    f.write_bytes(text.encode(enc))
    return str(f)


def test_italian_broker_csv(tmp_path):
    f = write(tmp_path, "Portafoglio al 29/12/2026\n\n"
              "Titolo;ISIN;Simbolo;Mercato;Strumento;Valuta;Quantità;P.zo medio di carico;Cambio di carico;Valore di carico;P.zo di mercato;Valore di mercato €;Var%\n"
              "VANGUARD FTSE ALL-WORLD;IE00BK5BQT80;VWCE;AFF;ETF;EUR;100;100,00;1;10.000,00;150,00;15.000,00;50\n"
              "Totale;;;;;;;;;10.000,00;;15.000,00;\n", enc="cp1252")
    d = P.import_file(f)
    (p,) = d["positions"]
    assert (p["key"], p["quantity"], p["value"], p["cost"]) == ("IE00BK5BQT80", 100, 15000, 10000)
    assert d["warnings"] == []


def test_degiro_style_prefers_euro_value(tmp_path):
    f = write(tmp_path, 'Prodotto,Symbol/ISIN,Quantità,Chiusura,Valore locale,,Valore in EUR\n'
              'APPLE INC,US0378331005,10,"200,00",USD,"2000,00","1700,50"\n'
              'CASH & CASH FUND (EUR),,,,EUR,"300,25","300,25"\n')
    ps = P.import_file(f)["positions"]
    assert [p["value"] for p in ps] == [1700.5, 300.25]
    assert ps[1]["liquid"]


def test_english_numbers_and_fx(tmp_path):
    f = write(tmp_path, "Symbol,Description,Quantity,Price,Market Value,Currency,Average Cost\n"
              'CSPX,S&P 500,10,"1,000.50","10,005.00",USD,800\n')
    with pytest.raises(P.Problem, match="USD"):
        P.import_file(f)
    p = P.import_file(f, fx={"USD": 0.9})["positions"][0]
    assert p["value"] == pytest.approx(9004.5)
    assert p["cost"] == pytest.approx(800 * 10 * 0.9)


def test_ambiguous_decimal_is_refused(tmp_path):
    f = write(tmp_path, "Nome;Valore\nETF A;1.234\nETF B;5.678\n")
    with pytest.raises(P.Problem, match="decimal"):
        P.import_file(f)
    assert P.import_file(f, decimal=",")["positions"][0]["value"] == 1234


def test_bond_nominal_and_duplicates(tmp_path):
    f = write(tmp_path, "Titolo;Quantità;Prezzo\nBTP 2040;10000;95,5\nETF X;2;10,5\nETF X;3;10,5\n")
    d = P.import_file(f)
    assert [p["value"] for p in d["positions"]] == [9550, 52.5]
    assert d["positions"][1]["quantity"] == 5
    assert d["positions"][0]["nominal"] and not d["positions"][1]["nominal"]


def test_short_position_refused(tmp_path):
    f = write(tmp_path, "Nome;Quantità;Prezzo;Valore\nETF;-5;10,5;-52,5\n")
    with pytest.raises(P.Problem, match="negative"):
        P.import_file(f)


def test_bad_isin_warns(tmp_path):
    f = write(tmp_path, "Nome;ISIN;Valore\nETF;IE00BK5BQT81;10,5\n")
    assert "check digit" in P.import_file(f)["warnings"][0]


def test_xlsx_with_second_sheet(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    wb.active.append(["Note"])
    ws = wb.create_sheet("Posizioni")
    ws.append(["Nome", "ISIN", "Quote", "Prezzo", "Controvalore"])
    ws.append(["Oro", "IE00B579F325", 10, 400.5, 4005])
    f = str(tmp_path / "p.xlsx")
    wb.save(f)
    assert P.import_file(f)["positions"][0]["value"] == 4005


def test_custom_mapping(tmp_path):
    f = write(tmp_path, "Cosa;Quanto\nVWCE;1000,50\n")
    with pytest.raises(P.Problem, match="header"):
        P.import_file(f)
    d = P.import_file(f, mapping={"name": "Cosa", "value": "Quanto"})
    assert d["positions"][0]["value"] == 1000.5


@pytest.mark.parametrize("name,cls", [
    ("Vanguard FTSE All-World UCITS ETF", "eq_world"), ("SPDR S&P 500 UCITS", "eq_us"),
    ("iShares MSCI World UCITS ETF", "eq_dev_world"),
    ("WisdomTree S&P 500 3x Daily Leveraged", None), ("S&P 500 Information Technology", None),
    ("iShares MSCI World Quality Factor", None), ("VanEck Gold Miners", None), ("Some Fund", None)])
def test_name_rules_are_cautious(name, cls):
    mix, _ = P.guess_mix({"liquid": False, "isin": "", "name": name}, CAT)
    assert mix == (None if cls is None else {cls: 100})


# ---- planning

def test_already_on_target_needs_nothing():
    r = plan([pos("W", 6000, {"eq_world": 100}), pos("B", 4000, {"bond_agg": 100})], "60-40")
    assert r["sells"] == [] and r["buys"] == []


def test_multi_asset_fund_is_kept():
    r = plan([pos("LS60", 10000, {"eq_world": 60, "bond_agg": 40})], "60-40")
    assert r["sells"] == [] and r["buys"] == []
    r = plan([pos("LS80", 10000, {"eq_world": 80, "bond_agg": 20})], "60-40")
    assert r["sold"] == pytest.approx(2500)
    assert [(b["class"], round(b["amount"])) for b in r["buys"]] == [("bond_agg", 2500)]


def test_sp500_holder_keeps_us_part_of_world():
    r = plan([pos("SP", 10000, {"eq_us": 100})], "all-world")
    assert r["sold"] == pytest.approx(3540)
    assert {b["class"]: round(b["amount"]) for b in r["buys"]} == {"eq_dev": 2420, "eq_em": 1120}


def test_simple_swaps_regional_etfs():
    r = plan([pos("SP", 4000, {"eq_us": 100}), pos("W", 6000, {"eq_world": 100})], "all-world", simple=True)
    assert [s["key"] for s in r["sells"]] == ["SP"]
    assert [(b["class"], round(b["amount"])) for b in r["buys"]] == [("eq_world", 4000)]


def test_bonds_trade_in_lots_and_top_ups_use_an_etf():
    btp = dict(pos("BTP", 9500, {"bond_gov_long": 100}, qty=10000), nominal=True)
    r = plan([btp, pos("W", 500, {"eq_world": 100})], "permanent")
    assert r["sells"][0]["units"] % 1000 == 0
    r = plan([dict(btp, value=950.0, quantity=1000), pos("W", 9050, {"eq_world": 100})], "permanent")
    (b,) = [b for b in r["buys"] if b["class"] == "bond_gov_long"]
    assert b["product"]["ticker"] == "IBGL"


def test_broker_cash_can_be_part_of_the_model():
    r = plan([pos("C", 1000, {"cash": 100}, liquid=True), pos("U", 9000, {"eq_us": 100})], "buffett-90-10")
    assert r["in_plan"] == pytest.approx(1000) and r["buys"] == [] and r["sells"] == []


def test_msci_world_plus_em():
    r = plan([pos("SWDA", 10000, {"eq_dev_world": 100})], "all-world")
    assert [b["class"] for b in r["buys"]] == ["eq_em"]


def test_new_money_buys_the_broad_etf():
    r = plan([pos("CASH", 10000, {"cash": 100}, liquid=True)], "60-40")
    assert {b["class"]: round(b["amount"]) for b in r["buys"]} == {"eq_world": 6000, "bond_agg": 4000}
    assert r["sells"] == []


def test_single_stocks_sold_unless_excluded():
    items = [pos("ENI", 2000, {"stock": 100}), pos("W", 8000, {"eq_world": 100})]
    r = plan(items, "all-world")
    assert [s["key"] for s in r["sells"]] == ["ENI"]
    items[0]["excluded"] = True
    r = plan(items, "all-world")
    assert r["sells"] == [] and r["total"] == 8000


def test_tax_rates_and_losses():
    st = {"settings": {"tax_country": "IT"}}
    assert plan([pos("A", 10000, {"stock": 100}, cost=6000)], "all-world", **st)["tax"] == pytest.approx(1040)
    assert plan([pos("G", 10000, {"bond_gov_long": 100}, cost=6000)], "all-world", settings={"tax_country": "IT"})["tax"] == pytest.approx(500)
    r = plan([pos("A", 5000, {"stock": 100}, cost=9000), pos("B", 5000, {"stock": 100}, cost=4000)], "all-world",
             settings={"tax_country": "IT"})
    assert r["tax"] == pytest.approx(260)  # losses are not netted
    assert plan([pos("A", 10000, {"stock": 100})], "all-world", settings={"tax_country": "IT"})["gain_missing"]


def test_whole_units():
    r = plan([pos("W", 7000, {"eq_world": 100}, qty=70), pos("B", 3000, {"bond_agg": 100}, qty=600)], "60-40")
    assert r["sells"][0]["units"] == 10
    assert r["buys"][0]["units"] == 200


MIXED = [pos("W", 5230, {"eq_world": 100}, qty=41, cost=4000), pos("S", 3110, {"eq_us": 100}, qty=7, cost=1500),
         pos("G", 990, {"gold": 100}, qty=3), pos("X", 1200, {"stock": 100}, qty=11),
         pos("L", 2500, {"eq_world": 40, "bond_agg": 60}, qty=90), pos("B", 4000, {"bond_gov_short": 100}, qty=30),
         pos("C", 777, {"cash": 100}, liquid=True)]


@pytest.mark.parametrize("pid", list(CAT["portfolios"]))
@pytest.mark.parametrize("cash", [0, 5000])
@pytest.mark.parametrize("scale", [1, 20])
def test_every_plan_balances_and_lands_near_target(pid, cash, scale):
    items = [dict(p, value=p["value"] * scale, quantity=p["quantity"] and p["quantity"] * scale) for p in MIXED]
    r = plan(items, pid, cash=cash)
    money_in = r["sold"] + cash + 777 * scale
    assert sum(b["amount"] for b in r["buys"]) <= money_in + 1
    assert r["rest"] >= -1
    now = P.slot_weights(r["after"], CAT["portfolios"][pid], CAT, r["total"])
    for c, w in CAT["portfolios"][pid]["targets"].items():
        assert now[c] == pytest.approx(w, abs=2.5 if scale == 20 else 4)


@pytest.mark.parametrize("pid", list(CAT["portfolios"]))
def test_no_sell_never_sells(pid):
    r = plan(MIXED, pid, cash=3000, no_sell=True)
    assert r["sells"] == []
    assert sum(b["amount"] for b in r["buys"]) <= 3777 + 1


# ---- drift

def exp(**kw):
    return {k: float(v) for k, v in kw.items()}


def test_bands():
    m = CAT["portfolios"]["permanent"]
    e = P.exposures([(pos("a", 29, {"eq_world": 100}), 29)], CAT)
    e.update(exp(bond_gov_long=23, cash=25, gold=23))
    assert P.drift(e, m, CAT, 100, S) == []
    e.update(exp(gold=30, bond_gov_long=16))
    assert {d[0] for d in P.drift(e, m, CAT, 100, S)} == {"gold", "bond_gov_long"}
    aw = CAT["portfolios"]["all-weather"]  # 7.5% target: the band is 25% of it
    e = P.exposures([(pos("a", 30, {"eq_world": 100}), 30)], CAT)
    e.update(exp(bond_gov_long=40, bond_gov_mid=13, gold=9.5, commodities=7.5))
    assert [d[0] for d in P.drift(e, aw, CAT, 100, S)] == ["gold"]


# ---- whole journey from the command line

def run(tmp_path, capsys, *args):
    code = P.main(["--file", str(tmp_path / "plan.json"), "--positions", str(tmp_path / "pos.json"),
                   "--today", "2026-12-29", *args])
    return code, capsys.readouterr().out


def test_journey(tmp_path, capsys):
    f = write(tmp_path, "Nome;ISIN;Quantità;Prezzo;Controvalore €;Prezzo medio\n"
              "Vanguard FTSE All-World;IE00BK5BQT80;70;100,00;7.000,00;80,00\n"
              "Fondo Misterioso;;30;100,00;3.000,00;100,00\n")
    assert run(tmp_path, capsys, "import", f)[0] == 0
    code, out = run(tmp_path, capsys, "compare")
    assert code == 2 and "Fondo Misterioso" in out
    assert run(tmp_path, capsys, "classify", "fondo-misterioso", "bond_agg=90")[0] == 2
    assert run(tmp_path, capsys, "classify", "fondo-misterioso", "bond_agg=100")[0] == 0
    code, out = run(tmp_path, capsys, "rebalance")
    assert code == 2
    code, out = run(tmp_path, capsys, "compare")
    assert code == 0 and all("[%s]" % p in out for p in CAT["portfolios"])
    code, out = run(tmp_path, capsys, "choose", "60-40")
    assert "SAVED" in out and "10 quote" in out
    state = json.load(open(tmp_path / "plan.json"))
    assert state["choice"]["portfolio"] == "60-40"

    # months later, back on target
    f = write(tmp_path, "Nome;ISIN;Quantità;Prezzo;Controvalore €\n"
              "Vanguard FTSE All-World;IE00BK5BQT80;60;103,00;6.180,00\nFondo Misterioso;;40;100,00;4.000,00\n")
    run(tmp_path, capsys, "import", f)
    code, out = run(tmp_path, capsys, "rebalance")
    assert "NOTHING TO DO" in out
    # equities ran away; new cash fixes it without selling
    f = write(tmp_path, "Nome;ISIN;Quantità;Prezzo;Controvalore €\n"
              "Vanguard FTSE All-World;IE00BK5BQT80;60;130,00;7.800,00\nFondo Misterioso;;40;100,00;4.000,00\n")
    run(tmp_path, capsys, "import", f)
    code, out = run(tmp_path, capsys, "rebalance")
    assert "FUORI BANDA" in out and "VENDERE" in out
    code, out = run(tmp_path, capsys, "rebalance", "--cash", "1000")
    assert "Solo acquisti" in out and "VENDERE" not in out
    assert len(json.load(open(tmp_path / "plan.json"))["history"]) == 4


def test_custom_portfolio_and_product(tmp_path, capsys):
    f = write(tmp_path, "Nome;Valore\nLiquidità;10000,00\n")
    run(tmp_path, capsys, "import", f)
    code, out = run(tmp_path, capsys, "choose", "mio", "--custom", "eq_world=70", "bond_gov_short=20", "gold=10")
    assert code == 0
    assert run(tmp_path, capsys, "product", "gold", "JE00B1VS3770", "WisdomTree Physical Gold", "--ticker", "PHAU")[0] == 0
    code, out = run(tmp_path, capsys, "plan")
    assert "PHAU" in out
    assert run(tmp_path, capsys, "product", "gold", "JE00B1VS3771", "x")[0] == 2
