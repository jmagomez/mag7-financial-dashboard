"""Fase 3: validação dos blocos de derived no formato v2 (asOf, tier, source obrigatórios)."""
import copy
from datetime import date

import common as C
import validate

HOJE = date(2026, 12, 27)


def _check(der, today=HOJE):
    validate.errors.clear()
    validate.warnings.clear()
    validate.check_v2_blocks(der, today)
    return list(validate.errors), list(validate.warnings)


def _real():
    return copy.deepcopy(C.load("fundamentals.json")["derived"])


def test_arquivo_real_passa_sem_erro_nem_aviso():
    assert _check(_real()) == ([], [])


def test_numero_solto_em_bloco_migrado_e_erro():
    der = _real()
    der["fcfTTM"]["AAPL"] = 108
    errs, _ = _check(der)
    assert errs == ["derived.fcfTTM.AAPL: precisa do formato v2 (objeto com asOf, tier e source), não número solto"]


def test_tier_invalido_data_ruim_e_fonte_sem_https():
    der = _real()
    der["oneOffTTM"]["MSFT"]["tier"] = "estimado"
    der["ebitdaImplB"]["AAPL"]["asOf"] = "27/08/2026"
    der["balanceQ2_2026"]["TSLA"]["source"]["url"] = "http://exemplo.com"
    errs, _ = _check(der)
    assert any("oneOffTTM.MSFT.tier" in e for e in errs)
    assert any("ebitdaImplB.AAPL.asOf" in e for e in errs)
    assert any("balanceQ2_2026.TSLA.source" in e for e in errs)


def test_data_no_futuro_e_erro_e_dado_velho_e_aviso():
    der = _real()
    der["fcfTTM"]["MSFT"]["asOf"] = "2027-01-15"
    errs, _ = _check(der)
    assert any("fcfTTM.MSFT.asOf 2027-01-15 está no futuro" in e for e in errs)
    errs, warns = _check(_real(), today=date(2027, 6, 1))
    assert errs == []
    assert any("fcfTTM.AAPL" in w for w in warns)


def test_todos_os_blocos_escalares_estao_em_v2():
    der = _real()
    assert all(isinstance(v, dict) for blk in C.SCALAR_DERIVED for v in der[blk].values())
    assert set(C.SCALAR_DERIVED) <= set(validate.V2_BLOCKS)
    assert _check(der) == ([], [])


def _capex(der):
    validate.errors.clear()
    validate.check_capex_ttm(der)
    return list(validate.errors)


def test_ocf_menos_capex_bate_com_o_fcf_auditado_nas_7():
    assert _capex(_real()) == []


def test_capex_que_nao_fecha_com_o_fcf_empresa_ausente_e_data_diferente_sao_erro():
    der = _real()
    der["capexTTM"]["AMZN"].pop("fcfAdjB")
    assert any("capexTTM.AMZN: OCF" in e for e in _capex(der))
    der = _real()
    del der["ocfTTM"]["TSLA"]
    assert any("para TSLA" in e for e in _capex(der))
    der = _real()
    der["capexTTM"]["AAPL"]["asOf"] = "2026-06-27"
    assert any("capexTTM.AAPL: data-base" in e for e in _capex(der))


def test_fwd_eps_e_o_preco_da_data_dividido_pelo_fwd_pe():
    der = _real()
    precos = {s["date"]: s["prices"] for s in C.load("history/snapshots.json")["snapshots"] if s.get("prices")}
    for t in C.TICKERS:
        pe, eps = der["fwdPE"][t], der["fwdEPS"][t]
        assert pe["asOf"] == eps["asOf"]
        preco = precos.get(pe["asOf"], {}).get(t)
        if preco:  # snapshot da data ainda no arquivo
            assert abs(preco / pe["value"] - eps["value"]) <= 0.006, t


def _erros(checagem, dado):
    validate.errors.clear()
    checagem(dado)
    return list(validate.errors)


def test_margem_bruta_cobre_as_7_e_acompanha_a_data_do_fcf():
    assert _erros(validate.check_gross_margin, _real()) == []
    der = _real()
    der["grossMarginTTM"]["GOOGL"]["asOf"] = "2026-06-30"
    assert any("grossMarginTTM.GOOGL: data-base" in e for e in _erros(validate.check_gross_margin, der))
    der = _real()
    del der["grossMarginTTM"]["META"]
    assert any("grossMarginTTM.META" in e for e in _erros(validate.check_gross_margin, der))


def test_trimestres_somam_a_receita_anual():
    """Alphabet, 28/12/2026: o 4T25 estava como 113,1 (o certo é 113,8) e o ano como 402,96 (402,84)."""
    fund = C.load("fundamentals.json")
    assert _erros(validate.check_receita_anual, fund) == []
    ruim = copy.deepcopy(fund)
    g = next(c for c in ruim["companies"] if c["ticker"] == "GOOGL")
    g["revHistory"][ruim["meta"]["historyLabels"].index("Q4'25")] = 113.1
    g["annual"]["revenueB"] = 402.96
    assert any(e.startswith("GOOGL: trimestres somam") for e in _erros(validate.check_receita_anual, ruim))


def test_caixa_anual_fecha_com_capex_e_fcf():
    """Os dois erros achados em 30/12/2026: caixa de outro ano (Apple) e CapEx errado (Microsoft)."""
    fund = C.load("fundamentals.json")
    assert _erros(validate.check_caixa_anual, fund) == []
    ruim = copy.deepcopy(fund)
    por = {c["ticker"]: c for c in ruim["companies"]}
    por["AAPL"]["annual"]["operatingCashFlowB"] = 118.3
    por["MSFT"]["capex"][-1], por["MSFT"]["fcfAnnual"][-1] = 54.8, 72.9
    del por["TSLA"]["annual"]["operatingCashFlowB"]
    erros = _erros(validate.check_caixa_anual, ruim)
    assert [e.split(":")[0] for e in erros] == ["AAPL", "MSFT", "TSLA"]


def test_acoes_no_caixa_e_preferenciais():
    der = _real()
    assert _erros(validate.check_balance, der) == []
    assert der["balanceQ2_2026"]["NVDA"]["cash"] == 97.7, "a Nvidia segue a mesma regra da Alphabet"
    der["balanceQ2_2026"]["NVDA"]["equityB"] = 98
    der["balanceQ2_2026"]["GOOGL"]["prefB"] = 0
    errs = _erros(validate.check_balance, der)
    assert any("NVDA: equityB" in e for e in errs) and any("GOOGL.prefB" in e for e in errs)
