"""src/daily.py::apply — a parte numérica determinística (market cap = preço × ações reportadas, pesos, cdsLog)."""
import copy
import re

import pytest

import common as C
import daily


@pytest.fixture()
def base():
    return C.load("data.json"), C.load("history/snapshots.json")


def _delta(d, bump=1.01, trade="2099-01-01", today="2099-01-02"):
    return {"tradeDate": trade, "today": today,
            "prices": {c["ticker"]: round(c["price"] * bump, 2) for c in d["companies"]},
            "cdsLog": "teste", "snapshotNote": "teste"}


def test_market_cap_e_preco_vezes_acoes_reportadas(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    sh = C.shares_reported(C.load("fundamentals.json"))
    delta = _delta(d)
    nd, ns = daily.apply(d, s, delta)
    for c in nd["companies"]:
        assert c["marketCapB"] == round(delta["prices"][c["ticker"]] * sh[c["ticker"]]["total"] / 1000)
    assert ns["snapshots"][-1]["marketCapB"] == {c["ticker"]: c["marketCapB"] for c in nd["companies"]}


# Valores CONGELADOS de 12/11/2026 (últimos publicados com o método antigo) e as capas dos 10-Q/10-K da Fase 3c.
# Não leem data.json nem fundamentals.json de propósito: o teste documenta a troca e não quebra quando os dados do dia mudam.
PRECO_12_11 = {"AAPL": 354.88, "MSFT": 523.0, "NVDA": 166.19, "GOOGL": 298.7, "AMZN": 267.44, "META": 623.61, "TSLA": 397.45}
CAP_IMPLICITA_12_11 = {"AAPL": 5180, "MSFT": 3884, "NVDA": 4025, "GOOGL": 3653, "AMZN": 2886, "META": 1590, "TSLA": 1567}
ACOES_CAPA_MI = {"AAPL": 14532.182, "MSFT": 7426.194552, "NVDA": 24100, "GOOGL": 12294, "AMZN": 10813.138306, "META": 2556.241253, "TSLA": 3952.757946}


def test_troca_do_metodo_muda_ate_0_6_por_cento_por_empresa():
    """Explica a diferença da Fase 3d: com os MESMOS preços de 12/11, market cap das ações implícitas (publicado)
    × preço × ações reportadas. Nenhuma empresa muda mais de 0,6% e o total, menos de 0,5% (22.785 → 22.775 bi)."""
    new = {t: round(PRECO_12_11[t] * ACOES_CAPA_MI[t] / 1000) for t in C.TICKERS}
    assert sum(CAP_IMPLICITA_12_11.values()) == 22785 and sum(new.values()) == 22775
    for t in C.TICKERS:
        assert abs(new[t] / CAP_IMPLICITA_12_11[t] - 1) <= 0.006, (t, CAP_IMPLICITA_12_11[t], new[t])
    assert abs(sum(new.values()) / sum(CAP_IMPLICITA_12_11.values()) - 1) < 0.0005
    assert {t: new[t] - CAP_IMPLICITA_12_11[t] for t in C.TICKERS} == {"AAPL": -23, "MSFT": 0, "NVDA": -20, "GOOGL": 19, "AMZN": 6, "META": 4, "TSLA": 4}


def test_nota_de_precos_descreve_o_novo_metodo_e_e_idempotente(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    nd, ns = daily.apply(d, s, _delta(d))
    note = nd["meta"]["priceNote"]
    assert "ações em circulação da capa do último 10-Q/10-K" in note and "implícita" not in note and "Difere até" not in note
    assert "preço de 01/01 ×" in note
    nd2, _ = daily.apply(nd, ns, _delta(nd, 1.02, trade="2099-01-03", today="2099-01-04"))
    n2 = nd2["meta"]["priceNote"]
    assert n2.count("Market cap = ") == 1 and "preço de 03/01 ×" in n2


def test_pesos_somam_100_e_total_confere(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    nd, _ = daily.apply(d, s, _delta(d, 0.93))
    assert abs(sum(c["weight"] for c in nd["companies"]) - 100) < 0.05
    assert abs(nd["meta"]["totalMarketCapT"] * 1000 - sum(c["marketCapB"] for c in nd["companies"])) < 1


def test_snapshot_do_dia_e_cdslog(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    nd, ns = daily.apply(d, s, _delta(d))
    assert ns["snapshots"][-1]["date"] == "2099-01-01"
    assert [x["date"] for x in ns["snapshots"]] == sorted({x["date"] for x in ns["snapshots"]})
    log = nd["meta"]["cdsLog"]
    assert len(log) <= C.CDS_LOG_KEEP and log[-1]["date"] == "2099-01-02" and "ª checagem" in log[-1]["text"]


def test_numero_da_checagem_nao_dobra_nem_avanca_na_reexecucao(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    nd, ns = daily.apply(d, s, {**_delta(d), "cdsLog": "7ª checagem: 7ª checagem: texto"})
    primeiro = nd["meta"]["cdsLog"][-1]["text"]
    assert re.fullmatch(r"\d+ª checagem: texto", primeiro)
    nd2, _ = daily.apply(nd, ns, {**_delta(nd, 1.02), "cdsLog": "texto"})
    assert nd2["meta"]["cdsLog"][-1]["text"] == primeiro


def test_reexecucao_no_mesmo_dia_substitui_em_vez_de_duplicar(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    nd, ns = daily.apply(d, s, _delta(d))
    nd2, ns2 = daily.apply(nd, ns, _delta(nd, 1.0))
    assert [x["date"] for x in ns2["snapshots"]].count("2099-01-01") == 1
    assert [x["date"] for x in nd2["meta"]["cdsLog"]].count("2099-01-02") == 1


def test_recusa_preco_faltando_e_data_futura(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    delta = _delta(d)
    del delta["prices"]["TSLA"]
    with pytest.raises(SystemExit):
        daily.apply(copy.deepcopy(d), copy.deepcopy(s), delta)
    with pytest.raises(SystemExit):
        daily.apply(copy.deepcopy(d), copy.deepcopy(s), _delta(d, trade="2199-01-01"))


def test_cds_so_muda_quando_ha_cotacao_nova(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    before = {c["ticker"]: c["cds"] for c in d["companies"]}
    delta = _delta(d)
    delta["cds"] = {"META": {"bps": 125, "asOf": "2099-01-01"}}
    nd, _ = daily.apply(d, s, delta)
    after = {c["ticker"]: c["cds"] for c in nd["companies"]}
    assert after["META"] == 125 and nd["meta"]["cdsAsOf"]["META"] == "2099-01-01"
    assert {k: v for k, v in after.items() if k != "META"} == {k: v for k, v in before.items() if k != "META"}


def test_nota_de_precos_nao_acumula_a_frase_dos_agregadores(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    frase = " Pode diferir dos market caps de agregadores, que usam outras contagens de ações."
    d["meta"]["priceNote"] += frase * 3
    nd, _ = daily.apply(d, s, _delta(d))
    assert nd["meta"]["priceNote"].count(frase.strip()) == 1


def test_fontes_da_nota_com_parenteses_sao_trocadas_por_inteiro(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    d["meta"]["priceNote"] = re.sub(r"\(fontes: .*?\)(?= — cap)", "(fontes: A (16h37 ET); B)", d["meta"]["priceNote"])
    nd, _ = daily.apply(d, s, {**_delta(d), "priceSourceShort": "C"})
    assert "(fontes: C) — cap total" in nd["meta"]["priceNote"]


def test_preco_repetido_sem_declarar_e_recusado(base):
    """24/12/2026: o preço da Alphabet foi repetido e o painel publicou 0,00%."""
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    delta = _delta(d)
    delta["prices"]["GOOGL"] = s["snapshots"][-1]["prices"]["GOOGL"]
    with pytest.raises(SystemExit, match="GOOGL"):
        daily.apply(copy.deepcopy(d), copy.deepcopy(s), delta)
    _, repetido = daily.apply(copy.deepcopy(d), copy.deepcopy(s), {**delta, "carried": ["GOOGL"]})
    assert repetido["snapshots"][-1]["carried"] == ["GOOGL"]
    assert '"carried": ["GOOGL"]' in daily.dump_snaps(repetido)
    _, igual = daily.apply(copy.deepcopy(d), copy.deepcopy(s), {**delta, "flat": ["GOOGL"]})
    assert "carried" not in igual["snapshots"][-1]


def test_carried_exige_o_preco_do_pregao_anterior(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    with pytest.raises(SystemExit, match="carried exige"):
        daily.apply(d, s, {**_delta(d), "carried": ["AAPL"]})


def test_variacao_acima_de_25_por_cento_exige_declaracao(base):
    """Dividendo em ações (Meta, classe C): o preço cai à metade e, com as ações antigas, o market cap também."""
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    delta = _delta(d)
    delta["prices"]["META"] = round(s["snapshots"][-1]["prices"]["META"] / 2, 2)
    with pytest.raises(SystemExit, match=r"META \(-50%\).*sharesOut"):
        daily.apply(copy.deepcopy(d), copy.deepcopy(s), delta)
    _, ns = daily.apply(copy.deepcopy(d), copy.deepcopy(s), {**delta, "jump": ["META"]})
    assert ns["snapshots"][-1]["jump"] == ["META"] and '"jump": ["META"]' in daily.dump_snaps(ns)
    with pytest.raises(SystemExit, match="jump só para"):
        daily.apply(d, s, {**_delta(d), "jump": ["AAPL"]})


def test_validador_compara_com_o_pregao_anterior_e_nao_com_o_proprio_dia():
    """O snapshot do dia é gravado junto com data.json: comparar com ele nunca acusava salto."""
    import validate
    comps = [{"ticker": "META", "price": 300.0, "cds": 300}]
    hs = [{"date": "2026-12-23", "prices": {"META": 600.0}, "cds": {"META": 100}},
          {"date": "2026-12-24", "prices": {"META": 300.0}, "cds": {"META": 300}}]

    def erros(rows):
        validate.errors.clear()
        validate.check_jumps(comps, {}, rows, "2026-12-24")
        out = list(validate.errors)
        validate.errors.clear()
        return out
    assert [e.split(":")[0] for e in erros(hs)] == ["META", "CDS META"]
    hs[1]["jump"] = ["META"]
    assert [e.split(":")[0] for e in erros(hs)] == ["CDS META"]
    hs[1]["jumpCds"] = ["META"]
    assert erros(hs) == []


def test_troca_de_fonte_do_cds_e_marcada_no_snapshot_e_no_email(base):
    import send_email as S
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    q = {"META": {"bps": 105, "asOf": "2099-01-01", "newSource": True}, "NVDA": {"bps": 130, "asOf": "2099-01-01"}}
    nd, ns = daily.apply(d, s, {**_delta(d), "cds": q})
    assert ns["snapshots"][-1]["cdsRebased"] == ["META"] and '"cdsRebased": ["META"]' in daily.dump_snaps(ns)
    texto = S.build(C.merge(nd, C.load("fundamentals.json")), ns["snapshots"])[1]
    linha = {x.split(":")[0]: x for x in texto.splitlines() if x.startswith("CDS ")}
    assert "fonte nova" in linha["CDS META"] and "fonte nova" not in linha["CDS NVDA"]
    _, de_novo = daily.apply(nd, ns, _delta(nd, 1.02))
    assert de_novo["snapshots"][-1]["cdsRebased"] == ["META"]


def test_cds_conferido_vai_para_o_snapshot(base):
    d, s = copy.deepcopy(base[0]), copy.deepcopy(base[1])
    _, ns = daily.apply(d, s, {**_delta(d), "cds": {"META": {"bps": 400, "asOf": "2099-01-01", "jump": True}}})
    assert ns["snapshots"][-1]["jumpCds"] == ["META"] and '"jumpCds": ["META"]' in daily.dump_snaps(ns)


def test_email_nao_mostra_zero_para_preco_repetido():
    import send_email as S
    d = C.load_data()
    snaps = copy.deepcopy(C.load("history/snapshots.json")["snapshots"])
    snaps[-1]["prices"]["GOOGL"] = snaps[-2]["prices"]["GOOGL"]
    snaps[-1].pop("carried", None)  # o teste não pode herdar o "carried" do dia
    def linha(ss):
        html = S.build(copy.deepcopy(d), ss)[2]
        return html[html.index("Alphabet <span"):][:700]
    assert "0,0%" in linha(snaps)
    snaps[-1]["carried"] = ["GOOGL"]
    assert "0,0%" not in linha(snaps) and "n/d" in linha(snaps)


def test_delta_velho_nao_faz_o_painel_voltar_no_tempo(base):
    d, s = base
    with pytest.raises(SystemExit, match="anterior ao pregão publicado"):
        daily.apply(copy.deepcopy(d), copy.deepcopy(s), _delta(d, 1.0, trade="2026-10-01", today="2099-01-02"))
    velha = {**_delta(d), "cds": {"META": {"bps": 90, "asOf": "2026-01-02"}}}
    with pytest.raises(SystemExit, match="cds.META"):
        daily.apply(copy.deepcopy(d), copy.deepcopy(s), velha)


def test_nota_de_cds_mantem_o_ponto_final_da_frase():
    nota = daily.sync_credit_note("Meta ~115. Nvidia (~60). Oracle ~1.294.", {"META": 118, "NVDA": 61, "ORCL": 345})
    assert nota == "Meta ~118. Nvidia (~61). Oracle ~345."
