"""Assunto do e-mail: fato novo x condição que persiste. É o canal de aviso da rotina (31/12/2026: sem push na sessão)."""
import copy

import pytest

import common as C
import send_email as S

BASE = {t: 100.0 for t in C.TICKERS}
CDS = {"NVDA": 136, "META": 111, "MSFT": 43, "ORCL": 345}


def _email(precos=None, cds=None, gerado="2026-12-31", ultimo="2026-12-30", alerts=None, brief_date=None, **snap):
    d = copy.deepcopy(C.load_data())
    d["meta"]["generated"] = gerado
    d["meta"]["dailyBrief"].update(date=brief_date or gerado, headline="Resumo do dia")
    d["meta"]["dailyBrief"].pop("alerts", None)
    if alerts:
        d["meta"]["dailyBrief"]["alerts"] = alerts
    for c in d["companies"]:
        c["cds"] = {**CDS, **(cds or {})}.get(c["ticker"])
    snaps = [{"date": "2026-12-23", "prices": BASE, "cds": CDS},
             {"date": ultimo, "prices": {**BASE, **(precos or {})}, "cds": {**CDS, **(cds or {})}, **snap}]
    return S.build(d, snaps)


def test_cds_alto_que_so_persiste_nao_vira_novo_alerta():
    # de 26/10 a 31/12/2026 os 41 e-mails saíram com o mesmo "ALERTA": o assunto não distinguia nada
    assunto, texto, html, alerta = _email({"META": 95.1})
    assert assunto.startswith("⚠️ ALERTA — Mag 7 · 31/12/2026") and alerta
    assert "NOVO ALERTA" not in assunto + texto + html


def test_queda_de_preco_vai_para_o_assunto_com_a_maior_primeiro():
    assunto, texto, html, _ = _email({"TSLA": 105.0, "META": 92.8})
    assert assunto.startswith("🔴 NOVO ALERTA: Meta -7,2%; Tesla +5,0% — Mag 7 · 31/12/2026")
    assert "NOVO ALERTA: Meta -7,2%; Tesla +5,0%" in texto and "🔴 NOVO ALERTA:</b> Meta -7,2%" in html


@pytest.mark.parametrize(("cds", "esperado"), [
    ({"NVDA": 160}, "CDS NVDA 136→160 bps"),   # +17,6%
    ({"NVDA": 150}, None),                      # +10,3%, já estava acima de 100
    ({"ORCL": 280}, "CDS ORCL 345→280 bps"),   # -18,8%, referência fora das 7
])
def test_variacao_de_cds(cds, esperado):
    assunto = _email(cds=cds)[0]
    assert (esperado in assunto) if esperado else "NOVO" not in assunto


def test_troca_de_fonte_nao_e_variacao_mas_cruzar_100_avisa():
    assert "NOVO" not in _email(cds={"MSFT": 60}, cdsRebased=["MSFT"])[0]
    assert "CDS MSFT 43→104 bps (fonte nova)" in _email(cds={"MSFT": 104}, cdsRebased=["MSFT"])[0]


def test_feriado_nao_repete_o_alerta_do_pregao_ja_avisado():
    # sexta 25/12 avisa o pregão de 24/12; segunda 28/12 não teve pregão novo
    assert "Meta -7,2%" in _email({"META": 92.8}, gerado="2026-12-25", ultimo="2026-12-24")[0]
    assert "NOVO" not in _email({"META": 92.8}, gerado="2026-12-28", ultimo="2026-12-24")[0]
    assert "Meta -7,2%" in _email({"META": 92.8}, gerado="2026-12-21", ultimo="2026-12-18")[0]


def test_preco_repetido_por_falta_de_fechamento_nao_alerta():
    assert "NOVO" not in _email({"META": 92.8}, carried=["META"])[0]


def test_rating_declarado_pela_rotina_so_vale_no_dia():
    frase = "S&P rebaixa Nvidia para AA-"
    assunto, _, html, _ = _email(alerts=[frase])
    assert frase in assunto and "S&amp;P rebaixa" in html
    assert "NOVO" not in _email(alerts=[frase], brief_date="2026-12-30")[0]
