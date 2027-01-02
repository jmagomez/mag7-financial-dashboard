#!/usr/bin/env python3
"""Rotina de reserva do e-mail diário, agendada no GitHub (.github/workflows/rotina-reserva.yml).

A rotina principal roda no Claude: pesquisa CDS, ratings e notícias e escreve o briefing. Isso um script não faz.
De 26/10 a 31/12/2026 ela faltou em 9 de 49 dias úteis e o leitor ficou sem nada. Esta reserva cobre só o que é
mecânico: se o e-mail de hoje não saiu, busca o fechamento das 7 ações no Yahoo Finance, aplica daily.py e publica
uma edição que diz, no título, que não houve pesquisa.

O que ela NÃO faz: não toca em CDS (nem na data "verificado em"), rating, auditoria ou calendário, e não escreve
interpretação. Se um preço falta, ou o fechamento anterior do Yahoo não bate com o já publicado, ela para com erro.

Uso: python src/reserva.py            aplica (não envia: isso é do workflow)
     python src/reserva.py --ensaio   busca, monta e compara com os snapshots, sem gravar; ignora a trava do dia
"""
import json
import os
import re
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import common as C
import daily

YAHOO = "https://query{n}.finance.yahoo.com/v8/finance/chart/{t}?range=1mo&interval=1d"
AGENTE = {"User-Agent": "mag7-financial-dashboard/1.0 (+https://github.com/jmagomez/mag7-financial-dashboard)"}
NOVA_YORK, BRASILIA = ZoneInfo("America/New_York"), ZoneInfo("America/Sao_Paulo")
TENTATIVAS, ESPERA_S = 3, 60
TOL_ANTERIOR_PCT = 0.5   # fechamento anterior: Yahoo x publicado; acima disso é desdobramento, ticker trocado ou erro


def feriados():
    """Feriados da NYSE: a lista do painel (web/src/lib/freshness.ts) é a única do repositório."""
    with open(C.path("web/src/lib/freshness.ts"), encoding="utf-8") as f:
        m = re.search(r"NYSE_CLOSED = new Set\(\[(.*?)\]\)", f.read(), re.S)
    dias = set(re.findall(r'"(\d{4}-\d{2}-\d{2})"', m.group(1))) if m else set()
    if not dias:
        raise SystemExit("NYSE_CLOSED não encontrado em web/src/lib/freshness.ts")
    return dias


def ultimo_pregao(hoje_ny, fechados):
    """Último pregão da NYSE anterior a `hoje_ny` (o de hoje pode estar aberto)."""
    d = hoje_ny - timedelta(days=1)
    while d.weekday() > 4 or d.isoformat() in fechados:
        d -= timedelta(days=1)
    return d.isoformat()


def ler_serie(resposta):
    """{data em Nova York: fechamento} da resposta do Yahoo. Fechamento nulo ou não positivo fica de fora."""
    r = resposta["chart"]["result"][0]
    fech = r["indicators"]["quote"][0]["close"]
    dias = [datetime.fromtimestamp(ts, NOVA_YORK).date().isoformat() for ts in r["timestamp"]]
    return {d: round(float(v), 2) for d, v in zip(dias, fech, strict=True) if v and v > 0}


def baixar(t, n):
    with urllib.request.urlopen(urllib.request.Request(YAHOO.format(n=n, t=t), headers=AGENTE), timeout=60) as r:
        return ler_serie(json.load(r))


def series(pregao, baixar=baixar, espera=time.sleep):
    """Séries das 7 ações, todas com `pregao`. Alterna os dois servidores do Yahoo; sem alguma, para."""
    out, erros = {}, {}
    for k in range(TENTATIVAS):
        if k:
            espera(ESPERA_S)
        for t in C.TICKERS:
            if t in out:
                continue
            try:
                s = baixar(t, k % 2 + 1)
            except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
                erros[t] = f"{type(e).__name__}: {e}"
                continue
            if pregao in s:
                out[t] = s
            else:
                erros[t] = f"sem o fechamento de {pregao} (vai até {max(s, default='nada')})"
        if len(out) == len(C.TICKERS):
            return out
    raise SystemExit("Yahoo Finance: " + "; ".join(f"{t} {erros[t]}" for t in C.TICKERS if t not in out))


def anterior(snaps, pregao):
    return next((s for s in reversed(snaps) if s.get("prices") and s["date"] < pregao), None)


def conferir_anterior(ser, prev):
    """O fechamento já publicado é o mesmo no Yahoo? Desdobramento reescreve a série inteira e aparece aqui."""
    if not prev:
        return
    ruins = []
    for t in C.TICKERS:
        y, p = ser[t].get(prev["date"]), prev["prices"].get(t)
        if y and p and t not in prev.get("carried", ()) and abs(y / p - 1) * 100 > TOL_ANTERIOR_PCT:
            ruins.append(f"{t} {y} no Yahoo, {p} publicado")
    if ruins:
        raise SystemExit(f"fechamento de {prev['date']} não bate: {'; '.join(ruins)}. Confira desdobramento ou provento antes de publicar.")


def num(v, casas=2):
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v):
    s = num(v, 1)
    return ("" if s.startswith("-") else "+") + s + "%" if s.strip("-0,") else "0,0%"


def montar(d, snaps, ser, pregao, hoje):
    """Delta para daily.apply: preços e um briefing só com números."""
    m = d["meta"]
    px = {t: ser[t][pregao] for t in C.TICKERS}
    prev = anterior(snaps, pregao)
    var = {t: (px[t] / prev["prices"][t] - 1) * 100 for t in C.TICKERS} if prev else {}
    dia = daily.br(pregao)[:5]
    novo = pregao != m["marketSnapshot"]

    precos = "; ".join(f"{C.NAMES[t]} US$ {num(px[t])}" + (f" ({pct(var[t])})" if var else "") for t in C.TICKERS)
    desde = f", variação desde {daily.br(prev['date'])[:5]}" if prev else ""
    maiores = sorted(var, key=lambda t: -abs(var[t]))[:2]
    resumo = "; ".join(f"{C.NAMES[t]} {pct(var[t])}" for t in maiores)
    titulo = f"Edição automática, sem pesquisa de notícias e de CDS. Fechamento de {dia}: {resumo}" if novo else \
        f"Edição automática, sem pesquisa de notícias e de CDS. Não houve pregão novo desde {dia}"

    asof = m["cdsAsOf"]
    niveis = [(C.NAMES[c["ticker"]], c["cds"], asof[c["ticker"]]) for c in d["companies"] if c.get("cds") is not None]
    altos = [x for x in niveis if x[1] > C.CDS_ALERT]
    txt = ", ".join(f"{n} ~{v:g} bps ({daily.br(a)[:5]})" for n, v, a in altos)
    credito = "Crédito: os níveis de CDS (credit default swap, seguro contra calote) de 5 anos são os da última edição com pesquisa. "
    credito += f"Seguem acima de {C.CDS_ALERT} bps (pontos-base): {txt}." if altos else f"Nenhum acima de {C.CDS_ALERT} bps (pontos-base)."
    fonte = "https://finance.yahoo.com/quote/AAPL/history/"
    delta = {
        "tradeDate": pregao, "today": hoje, "prices": px, "cdsNote": m["cdsNote"],
        "flat": [t for t in C.TICKERS if prev and px[t] == prev["prices"].get(t)],
        "priceTier": "secondary",
        "priceSource": {"label": f"Preços de {daily.br(pregao)} (Yahoo Finance)", "url": fonte},
        "priceSourceShort": "Yahoo Finance",
        "dailyBrief": {
            "date": hoje, "headline": titulo,
            "bullets": [
                f"Preços (fechamento de {dia}{desde}): {precos}.",
                credito,
                "Esta edição foi montada pelo GitHub porque a rotina com pesquisa não publicou hoje. Preços, market cap e pesos estão "
                "atualizados; notícias, ratings e CDS não foram verificados. Informação, sem recomendação de investimento.",
            ],
            "sources": [{"label": "Yahoo Finance, fechamentos diários", "url": fonte}],
        },
    }
    if novo:
        delta["snapshotNote"] = f"Fechamentos de {dia} do Yahoo Finance, pela rotina de reserva do GitHub. Sem pesquisa de CDS, ratings e notícias."
    return delta


def comparar(ser, snaps, n=10):
    """Ensaio: quanto o Yahoo difere do que o painel publicou nos últimos `n` pregões."""
    difs = [(abs(ser[t][s["date"]] / s["prices"][t] - 1) * 100, t, s["date"], ser[t][s["date"]], s["prices"][t])
            for s in snaps[-n:] if s.get("prices") for t in C.TICKERS if s["date"] in ser[t] and t in s["prices"]]
    iguais = sum(1 for x in difs if abs(x[3] - x[4]) < 0.005)
    print(f"Yahoo x publicado, últimos {n} pregões: {iguais} de {len(difs)} idênticos ao centavo")
    for dif, t, dia, y, p in sorted(difs, reverse=True)[:5]:
        print(f"  {dia} {t}: Yahoo {y}, publicado {p} ({dif:.3f}%)")


def saida(chave, valor):
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"{chave}={valor}\n")


def main():
    ensaio = "--ensaio" in sys.argv
    hoje = datetime.now(BRASILIA).date()
    log = C.load("history/email_log.json", {}).get("lastSent", "")
    if not ensaio and log >= hoje.isoformat():
        print(f"O e-mail de {hoje:%d/%m/%Y} já saiu. Nada a fazer.")
        return saida("publicar", "false")
    if not ensaio and hoje.weekday() > 4:
        print("Fim de semana: sem edição.")
        return saida("publicar", "false")

    d, doc = C.load("data.json"), C.load("history/snapshots.json")
    pregao = ultimo_pregao(datetime.now(NOVA_YORK).date(), feriados())
    if pregao < d["meta"]["marketSnapshot"]:
        raise SystemExit(f"data.json já está em {d['meta']['marketSnapshot']}, depois do último pregão encerrado ({pregao})")
    ser = series(pregao)
    if ensaio:
        comparar(ser, doc["snapshots"])
    conferir_anterior(ser, anterior(doc["snapshots"], pregao))
    delta = montar(d, doc["snapshots"], ser, pregao, hoje.isoformat())
    d, doc = daily.apply(d, doc, delta)
    if ensaio:
        print(json.dumps(delta, ensure_ascii=False, indent=1))
        return None
    with open(C.path("data.json"), "w", encoding="utf-8") as f:
        f.write(daily.dump_data(d))
    with open(C.path("history/snapshots.json"), "w", encoding="utf-8") as f:
        f.write(daily.dump_snaps(doc))
    print(f"Edição automática montada: pregão de {date.fromisoformat(pregao):%d/%m/%Y}.")
    return saida("publicar", "true")


if __name__ == "__main__":
    main()
