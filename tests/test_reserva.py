"""Rotina de reserva: publica só número conferível, diz que não pesquisou e para na dúvida. Sem rede."""
import copy
from datetime import UTC, date, datetime

import pytest

import common as C
import daily
import reserva as R
import send_email as S

ONTEM, PREGAO, HOJE = "2026-12-30", "2026-12-31", "2027-01-01"


@pytest.fixture()
def base():
    d, doc = C.load("data.json"), C.load("history/snapshots.json")
    d, doc = copy.deepcopy(d), copy.deepcopy(doc)
    px = {t: 100.0 + i for i, t in enumerate(C.TICKERS)}
    d["meta"]["marketSnapshot"], d["meta"]["generated"] = ONTEM, PREGAO
    d["meta"]["cdsAsOf"] = {t: "2026-12-21" for t in d["meta"]["cdsAsOf"]}
    for c in d["companies"]:
        c["cds"] = {"NVDA": 136, "META": 111, "MSFT": 43}.get(c["ticker"])
    doc["snapshots"] = [{"date": ONTEM, "prices": px, "cds": {}}]
    ser = {t: {ONTEM: px[t], PREGAO: round(px[t] * (0.93 if t == "META" else 1.01), 2)} for t in C.TICKERS}
    return d, doc, ser


def test_ultimo_pregao_pula_fim_de_semana_e_feriado():
    fechados = R.feriados()
    assert "2027-01-01" in fechados and "2027-01-18" in fechados
    assert R.ultimo_pregao(date(2027, 1, 4), fechados) == "2026-12-31"   # segunda, depois de 01/01
    assert R.ultimo_pregao(date(2027, 1, 19), fechados) == "2027-01-15"  # terça, depois do feriado de segunda
    assert R.ultimo_pregao(date(2026, 12, 31), fechados) == "2026-12-30"


def test_le_a_resposta_do_yahoo_na_data_de_nova_york_e_descarta_nulo():
    ts = [int(datetime(2026, 12, d, 14, 30, tzinfo=UTC).timestamp()) for d in (29, 30, 31)]
    r = {"chart": {"result": [{"timestamp": ts, "indicators": {"quote": [{"close": [343.399993, None, 0]}]}}]}}
    assert R.ler_serie(r) == {"2026-12-29": 343.4}


def test_edicao_automatica_atualiza_precos_e_nao_finge_pesquisa(base, monkeypatch):
    d, doc, ser = base
    nota, log = d["meta"]["cdsNote"], copy.deepcopy(d["meta"]["cdsLog"])
    auditoria = copy.deepcopy(d["meta"]["audit"])
    R.conferir_anterior(ser, R.anterior(doc["snapshots"], PREGAO))
    d, doc = daily.apply(d, doc, R.montar(d, doc["snapshots"], ser, PREGAO, HOJE))
    m = d["meta"]
    assert m["marketSnapshot"] == PREGAO and m["generated"] == HOJE and doc["snapshots"][-1]["date"] == PREGAO
    assert (m["cdsNote"], m["cdsLog"], m["audit"]) == (nota, log, auditoria), "o que não foi verificado não muda, nem de data"
    brief = m["dailyBrief"]
    assert brief["headline"].startswith("Edição automática, sem pesquisa") and "Meta -7,0%" in brief["headline"]
    assert "Nvidia ~136 bps (21/12), Meta ~111 bps (21/12)" in brief["bullets"][1] and "Microsoft" not in brief["bullets"][1]
    monkeypatch.setattr(S, "today_br", lambda: date.fromisoformat(HOJE))
    assunto = S.build(C.merge(d, C.load("fundamentals.json")), doc["snapshots"])[0]
    assert assunto.startswith("🔴 NOVO ALERTA: Meta -7,0%") and "Edição automática" in assunto


def test_feriado_sai_sem_pregao_novo(base):
    d, doc, ser = base
    d["meta"]["marketSnapshot"] = PREGAO
    doc["snapshots"].append({"date": PREGAO, "prices": {t: ser[t][PREGAO] for t in C.TICKERS}, "note": "da rotina", "cds": {}})
    delta = R.montar(d, doc["snapshots"], ser, PREGAO, "2027-01-04")
    assert "Não houve pregão novo desde 31/12" in delta["dailyBrief"]["headline"] and "snapshotNote" not in delta
    _, doc = daily.apply(d, doc, delta)
    assert doc["snapshots"][-1]["note"] == "da rotina"


def test_fechamento_anterior_que_nao_bate_para_a_rotina(base):
    _, doc, ser = base
    ser["META"][ONTEM] /= 2  # desdobramento 2 por 1 reescreve a série
    with pytest.raises(SystemExit, match="META"):
        R.conferir_anterior(ser, doc["snapshots"][-1])


def test_sem_uma_das_sete_nao_publica(base):
    _, _, ser = base
    esperas = []

    def baixar(t, n):
        if t == "GOOGL":
            raise OSError("429")
        if t == "AAPL" and n == 1:
            return {ONTEM: 1.0}  # servidor atrasado; o outro tem o dia
        return ser[t]

    with pytest.raises(SystemExit, match="GOOGL OSError: 429") as e:
        R.series(PREGAO, baixar, esperas.append)
    assert "AAPL" not in str(e.value) and len(esperas) == R.TENTATIVAS - 1


@pytest.mark.parametrize(("log", "publica"), [("hoje", False), ("2026-01-01", True)])
def test_so_age_quando_o_email_do_dia_nao_saiu(monkeypatch, tmp_path, log, publica):
    hoje = datetime.now(R.BRASILIA).date()
    real = C.load
    monkeypatch.setattr(C, "load", lambda rel, default=None: {"lastSent": hoje.isoformat() if log == "hoje" else log}
                        if rel.endswith("email_log.json") else real(rel, default))
    monkeypatch.setattr(R.sys, "argv", ["reserva.py"])
    monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "o"))

    def buscou(_):
        raise SystemExit("buscou")
    monkeypatch.setattr(R, "series", buscou)
    monkeypatch.setattr(R, "ultimo_pregao", lambda *_: "2099-01-01")
    if publica and hoje.weekday() < 5:
        with pytest.raises(SystemExit, match="buscou"):
            R.main()
    else:
        R.main()
        assert (tmp_path / "o").read_text() == "publicar=false\n"


def test_a_coleta_diz_quem_e():
    """O Yahoo responde 200 ao nome do projeto (medido em 02/01/2027): não há por que imitar navegador."""
    assert R.AGENTE["User-Agent"].startswith("mag7-financial-dashboard/")
    assert "+https://github.com/jmagomez/" in R.AGENTE["User-Agent"]
