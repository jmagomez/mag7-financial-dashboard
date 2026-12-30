"""Envio com segunda tentativa: recusa 4.x.x do Gmail é passageira; a Action só dispara no push de data.json."""
import smtplib

import pytest

import send_email as S


def smtp_falso(monkeypatch, erros, na_conexao=False):
    """Cada chamada consome um erro da lista (None = aceita). Devolve as mensagens aceitas e as esperas."""
    aceitas, esperas, fila = [], [], list(erros)

    def proximo():
        e = fila.pop(0)
        if e:
            raise e

    class Falso:
        def __init__(self, *a, **k):
            if na_conexao:
                proximo()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def login(self, *a): pass
        def sendmail(self, user, rcpt, raw):
            if not na_conexao:
                proximo()
            aceitas.append(raw)

    monkeypatch.setattr(S.smtplib, "SMTP_SSL", Falso)
    monkeypatch.setattr(S.time, "sleep", esperas.append)
    return aceitas, esperas


E451 = smtplib.SMTPDataError(451, b"4.3.0 Mail server temporarily rejected message")


@pytest.mark.parametrize("erro, na_conexao", [
    (E451, False),
    (smtplib.SMTPRecipientsRefused({"a@b.c": (450, b"4.2.1")}), False),
    (TimeoutError("timed out"), True),
])
def test_recusa_passageira_envia_uma_vez_na_segunda(monkeypatch, erro, na_conexao):
    aceitas, esperas = smtp_falso(monkeypatch, [erro, None], na_conexao)
    S.deliver("a@b.c", "x", ["a@b.c"], "corpo")
    assert aceitas == ["corpo"] and esperas == [S.RETRY_WAIT_S]


@pytest.mark.parametrize("erro", [
    smtplib.SMTPDataError(552, b"5.2.3 too large"),
    smtplib.SMTPServerDisconnected("caiu depois do DATA"),   # pode já ter sido aceita: repetir duplicaria
])
def test_recusa_definitiva_ou_ambigua_nao_repete(monkeypatch, erro):
    aceitas, esperas = smtp_falso(monkeypatch, [erro, None])
    with pytest.raises(type(erro)):
        S.deliver("a@b.c", "x", ["a@b.c"], "corpo")
    assert not aceitas and not esperas


def test_duas_recusas_derrubam_o_job(monkeypatch):
    aceitas, esperas = smtp_falso(monkeypatch, [E451, E451])
    with pytest.raises(smtplib.SMTPDataError):
        S.deliver("a@b.c", "x", ["a@b.c"], "corpo")
    assert not aceitas and len(esperas) == 1
