"""Assunto e datas do e-mail: o que se lê na notificação do celular."""
import re

import common as C
import send_email as S


def test_corte_do_assunto_nao_parte_palavra_nem_numero():
    # 24/12/2026: o assunto terminava em "Nvidia sobe 4,"
    frase = "Quarta (23/12): véspera de Natal com as sete em alta ou estáveis; Nvidia sobe 4,06% no dia"
    curto = S.cut(frase)
    assert len(curto) <= 81 and curto.endswith("…")
    assert frase.startswith(curto[:-1]) and not re.search(r"\d,?…$", curto)
    assert S.cut("curta") == "curta"


def test_datas_em_portugues():
    assunto, texto, html, _ = S.build(C.load_data(), S.load_snapshots())
    dia = "/".join(reversed(C.load_data()["meta"]["generated"].split("-")))
    assert f"Mag 7 · {dia}" in assunto and dia in texto and f"Dados de {dia}" in html
    assert not re.search(r"(Dados|preços|Briefing) de 20\d\d-", html)
    assert S.dbr(None) == "" and S.dbr("n/d") == "n/d"
