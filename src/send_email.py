#!/usr/bin/env python3
"""E-mail executivo diário do dashboard Magnificent 7 (SMTP/Gmail, via GitHub Actions).

Regras de envio (nesta ordem):
  1. Commit com "[skip-email]" na mensagem  -> NÃO envia (manutenção / etapas intermediárias).
  2. workflow_dispatch ou MAG7_FORCE_SEND=1 -> envia sempre (teste/reenvio manual).
  3. Trava diária: se history/email_log.json registra envio na data de hoje
     (fuso America/Sao_Paulo) -> NÃO envia. A própria Action grava e commita o
     arquivo depois do envio (enviar-dashboard.yml, MAG7_WRITE_LOG=1).

Assunto: "🔴 NOVO ALERTA" quando há fato novo (ver new_alerts); "⚠️ ALERTA" quando só
persiste CDS acima de 100 bps. É o canal de aviso da rotina: não depende de push.

Conteúdo: novos alertas, CDS acima de 100 bps, briefing do dia, o que mudou desde o snapshot
anterior (preço e CDS), tabela de indicadores-chave recalculados, CDS com data da
cotação, próximos catalisadores e itens de auditoria de severidade alta.

Antes de enviar, roda src/validate.py: erro de validação BLOQUEIA o envio (exit 1).
Uso local: python src/send_email.py --dry-run   (gera preview.html, não envia)

Secrets: MAG7_SMTP_USER, MAG7_SMTP_APP_PASSWORD, MAG7_EMAIL_DEST, MAG7_EMAIL_BCC (opcional).
"""
import json
import os
import re
import smtplib
import ssl
import sys
import time
from datetime import date, datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from html import escape as esc
from zoneinfo import ZoneInfo

from common import (
    CDS_ALERT,
    CDS_EVENT_PCT,
    CDS_STALE_DAYS,
    NAMES,
    PRICE_EVENT_PCT,
    cds_quality,
    glossary,
    load_data,
    pd5,
)

URL = "https://jmagomez.github.io/mag7-financial-dashboard/"
REPO = "https://github.com/jmagomez/mag7-financial-dashboard"
LOG = "history/email_log.json"


def today_br():
    return datetime.now(ZoneInfo("America/Sao_Paulo")).date()


def fmt(v, d=0, suf=""):
    if v is None:
        return "n/d"
    s = f"{v:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    if s.startswith("-") and not s.strip("-0,."):
        s = s[1:]  # arredondou a zero: "-0,0%" anunciaria uma queda que não aparece
    return s + suf


def commit_message():
    ev = os.environ.get("GITHUB_EVENT_PATH")
    if ev and os.path.exists(ev):
        try:
            return ((json.load(open(ev, encoding="utf-8")).get("head_commit") or {}).get("message")) or ""
        except Exception:
            return ""
    return ""


def write_log(note="Gravado pela Action de envio logo após o e-mail (MAG7_WRITE_LOG=1)."):
    """Trava de 1 e-mail/dia gravada pelo próprio envio (E1/E2). Só roda com MAG7_WRITE_LOG=1, que o
    enviar-dashboard.yml liga; é ele também que faz o commit [skip-email]."""
    with open(LOG, "w", encoding="utf-8") as f:
        json.dump({"lastSent": today_br().isoformat(), "note": note}, f, ensure_ascii=False)
        f.write("\n")


def already_sent_today():
    try:
        return json.load(open(LOG, encoding="utf-8")).get("lastSent") == today_br().isoformat()
    except Exception:
        return False


def load_snapshots():
    try:
        return json.load(open("history/snapshots.json", encoding="utf-8"))["snapshots"]
    except Exception:
        return []


def last_two(snaps, key):
    s = [x for x in snaps if x.get(key)]
    return (s[-2], s[-1]) if len(s) >= 2 else (None, s[-1] if s else None)


def chg(a, b):
    return None if a in (None, 0) or b is None else (b / a - 1) * 100


def dbr(iso):
    """"2026-12-25" vira "25/12/2026"; o que não é data volta como veio."""
    p = str(iso or "").split("-")
    return "/".join(reversed(p)) if len(p) == 3 else str(iso or "")


def cut(text, limit=80):
    """Corta em palavra inteira. O corte seco deixava "Nvidia sobe 4," no assunto."""
    if len(text) <= limit:
        return text
    return text[:limit + 1].rsplit(" ", 1)[0].rstrip(" ,;:—") + "…"


def _pregao_novo(m, snap):
    """O snapshot é do dia útil anterior ao e-mail? Sem isso, um feriado repetiria o alerta do pregão já avisado."""
    try:
        ref = date.fromisoformat(m["generated"]) - timedelta(days=1)
    except (KeyError, ValueError):
        return False
    while ref.weekday() > 4:
        ref -= timedelta(days=1)
    return snap.get("date", "") >= ref.isoformat()


def new_alerts(m, snap, price_rows, cds_moves):
    """Fatos novos do dia: preço ±5%, CDS ±15% ou que cruzou 100 bps, e o que a rotina declarou (rating, resultado)."""
    out = []
    if snap and _pregao_novo(m, snap):
        big = [(t, v) for t, v in price_rows.items() if v is not None and abs(v) >= PRICE_EVENT_PCT]
        for t, v in sorted(big, key=lambda x: -abs(x[1])):
            out.append(f"{NAMES[t]} {'+' if v > 0 else ''}{fmt(v, 1, '%')}")
        for t, a, b, obs in cds_moves:
            crossed = t in NAMES and a <= CDS_ALERT < b
            if crossed or (not obs and abs(chg(a, b) or 0) >= CDS_EVENT_PCT):
                out.append(f"CDS {t} {a:g}→{b:g} bps" + (" (fonte nova)" if obs else ""))
    brief = m.get("dailyBrief") or {}
    if brief.get("date") == m.get("generated"):
        out += brief.get("alerts") or []
    return out


def _variacoes(comps, snaps):
    """({ticker: variação % do preço}, [(ticker, antes, depois, observação) do CDS], último snapshot com preços)."""
    p0, p1 = last_two(snaps, "prices")
    c0, c1 = last_two(snaps, "cds")
    precos, cds = {}, []
    if p0 and p1:
        for c in comps:
            t = c["ticker"]
            # preço repetido por falta de fechamento não é variação zero, nem serve de base no dia seguinte
            repeated = t in (*p0.get("carried", ()), *p1.get("carried", ()))
            precos[t] = None if repeated else chg(p0["prices"].get(t), p1["prices"].get(t))
    if c0 and c1:
        for t in list(c1["cds"]):
            a, b = c0["cds"].get(t), c1["cds"].get(t)
            if a is not None and b is not None and a != b:
                cds.append((t, a, b, " — fonte nova: não é variação de um dia" if t in c1.get("cdsRebased", ()) else ""))
    return precos, cds, p1


def _indicadores(comps, der, precos):
    """Uma linha por empresa, com os múltiplos recalculados como no front-end."""
    out = []
    for c in comps:
        t, mc = c["ticker"], c["marketCapB"]
        ttm = sum(c["niHistory"][-4:])
        oo = der.get("oneOffTTM", {}).get(t)
        fcf = der.get("fcfTTM", {}).get(t)
        b = der.get("balanceQ2_2026", {}).get(t)
        out.append({
            "ticker": t, "nome": c["name"], "preco": c["price"], "cap": mc, "cds": c.get("cds"), "var": precos.get(t),
            "pe": mc / ttm if ttm > 0 else None,
            "pe_core": mc / (ttm - oo) if oo is not None and (ttm - oo) > 0 else None,
            "fcf_yield": fcf / mc * 100 if fcf is not None else None,
            "caixa_liq": (b["cash"] - b["debt"]) if b else None,
        })
    return out


def _td(x, left=False, color=None):
    st = "padding:7px 8px;border-bottom:1px solid #eee;" + ("text-align:left;" if left else "text-align:right;")
    if color:
        st += f"color:{color};"
    return f'<td style="{st}">{x}</td>'


def _th(x, left=False):
    return (f'<th style="padding:7px 8px;border-bottom:2px solid #e2e8f0;background:#f1f4f9;'
            f'text-align:{"left" if left else "right"}">{x}</th>')


def _tabela(cabecalho, linhas):
    return ('<table style="border-collapse:collapse;width:100%;font-size:12.5px"><thead><tr>' + cabecalho
            + "</tr></thead><tbody>" + "".join(linhas) + "</tbody></table>")


def _tabela_indicadores(rows):
    linhas = []
    for r in rows:
        v = r["var"]
        cor = None if v is None else ("#0a7d3b" if v >= 0 else "#b3261e")
        linhas.append("<tr>" + _td(f"{esc(r['nome'])} <span style='color:#888'>{r['ticker']}</span>", True) + _td(fmt(r["preco"], 2))
                      + _td("n/d" if v is None else fmt(v, 1, "%"), color=cor) + _td(fmt(r["cap"]))
                      + _td(fmt(r["pe"], 1, "x")) + _td(fmt(r["pe_core"], 1, "x")) + _td(fmt(r["fcf_yield"], 1, "%"))
                      + _td(fmt(r["caixa_liq"], 0)) + "</tr>")
    return _tabela(_th("Empresa", True) + _th("Preço") + _th("Δ vs snap.") + _th("Mkt cap (US$ bi)") + _th("P/E TTM")
                   + _th("P/E core") + _th("FCF yield") + _th("Caixa líq. (bi)"), linhas)


def _data_do_cds(iso, ref_day):
    """Célula com a data da cotação; ⚠ quando passa de CDS_STALE_DAYS (a legenda do rodapé vale para a tabela inteira)."""
    if not iso:
        return _td("—")
    velha = (ref_day - date.fromisoformat(iso)).days > CDS_STALE_DAYS
    return _td(dbr(iso) + (" ⚠" if velha else ""), color="#a15c00" if velha else None)


def _tabela_cds(rows, refs, asof, ref_day):
    linhas = []
    for r in rows:
        pd = pd5(r["cds"])
        linhas.append("<tr>" + _td(f"{esc(r['nome'])} <span style='color:#888'>{r['ticker']}</span>", True)
                      + _td(fmt(r["cds"]) if r["cds"] is not None else "n/d", color="#b3261e" if (r["cds"] or 0) > CDS_ALERT else None)
                      + _data_do_cds(asof.get(r["ticker"]), ref_day)
                      + _td("n/d" if pd is None else "~" + fmt(pd, 1, "%")) + "</tr>")
    for rf in refs:
        pd = pd5(rf.get("cds"))
        linhas.append("<tr>" + _td(f"{esc(rf['name'])} <span style='color:#888'>{rf['ticker']} (ref.)</span>", True)
                      + _td(fmt(rf.get("cds"))) + _data_do_cds(asof.get(rf["ticker"]), ref_day)
                      + _td("n/d" if pd is None else "~" + fmt(pd, 1, "%")) + "</tr>")
    return _tabela(_th("Emissor", True) + _th("CDS 5a (bps)") + _th("Cotação de") + _th("PD 5a impl."), linhas)


def _qualidade(m, comps, ref_day):
    """Mesma medida do rodapé do painel: nível dos preços e idade dos CDS das Mag 7 na data do envio."""
    tier_pt = {"primary": "primário (emissor, bolsa ou SEC)", "secondary": "secundário (agregador ou imprensa)", "derived": "derivado (calculado)"}
    ptier = ((m.get("provenance") or {}).get("prices") or {}).get("tier")
    cq = cds_quality(m, comps, ref_day.isoformat())
    parts = []
    if ptier in tier_pt:
        parts.append(f"preços de nível {tier_pt[ptier]}")
    if cq:
        parts.append(f"CDS: {cq['cdsCount']} cotações, idade média {fmt(cq['cdsAvgAgeDays'], 1)} d (máx. {cq['cdsMaxAgeDays']} d), "
                     f"{cq['cdsStale']} com mais de {CDS_STALE_DAYS} d")
    return "; ".join(parts)


def _alertas_html(news, breaches, asof):
    html = ""
    if breaches:
        items = ", ".join(f"{t} {v:g} bps" + (f" (cotação de {dbr(asof[t])})" if asof.get(t) else "") for t, v in breaches)
        html = ('<div style="background:#fdecea;border:1px solid #f5c2c0;border-radius:10px;padding:12px 16px;'
                f'margin:0 0 16px;color:#a11;font-size:14px"><b>⚠️ ALERTA:</b> CDS acima de {CDS_ALERT} bps — {items}.</div>')
    if news:
        html = ('<div style="background:#a11;border-radius:10px;padding:12px 16px;margin:0 0 10px;color:#fff;font-size:14px">'
                f'<b>🔴 NOVO ALERTA:</b> {esc("; ".join(news))}.</div>') + html
    return html


def _briefing_html(brief):
    if not brief:
        return ""
    lis = "".join(f"<li style='margin:0 0 6px'>{esc(b)}</li>" for b in brief.get("bullets", []))
    src = " · ".join(f"<a href='{esc(s['url'])}' style='color:#4a5bd6'>{esc(s['label'])}</a>" for s in brief.get("sources", []))
    return (f"<h3 style='margin:18px 0 6px'>Briefing de {esc(dbr(brief.get('date')))}</h3>"
            f"<p style='margin:0 0 8px;font-weight:600'>{esc(brief.get('headline',''))}</p>"
            f"<ul style='margin:0 0 6px;padding-left:20px;font-size:13px'>{lis}</ul>"
            f"<p style='font-size:11.5px;color:#777;margin:0'>Fontes: {src}</p>")


def _siglas(brief):
    """Siglas do glossário usadas no briefing (glossary.json é a fonte única, a mesma do dashboard): {sigla: texto}."""
    if not brief:
        return {}
    blob = brief.get("headline", "") + " " + " ".join(brief.get("bullets", []))
    return {k: v for k, v in glossary().items() if re.search(r"(?<![A-Za-z0-9])" + re.escape(k) + r"(?![A-Za-z0-9])", blob)}


def _lista(titulo, itens, estilo="font-size:13px"):
    if not itens:
        return ""
    return (f"<h3 style='margin:18px 0 6px'>{titulo}</h3><ul style='margin:0;padding-left:20px;{estilo}'>"
            + "".join(f"<li>{i}</li>" for i in itens) + "</ul>")


def _catalisadores(m, ref_day):
    prox = sorted([e for e in m.get("catalysts", []) if e["date"] >= ref_day.isoformat() and not e.get("done")],
                  key=lambda e: e["date"])[:5]
    return [f"{e['date'][8:]}/{e['date'][5:7]} — {e['ticker']}: {esc(e['event'])}"
            + ("" if e.get("confirmed") else " <i style='color:#a15c00'>(data não confirmada)</i>") for e in prox]


def _texto(gen, news, breaches, brief, cds_moves, qualidade, siglas):
    lines = [f"Magnificent 7 - Briefing diário ({dbr(gen)})", URL]
    if news:
        lines.append("NOVO ALERTA: " + "; ".join(news))
    if breaches:
        lines.append("ALERTA: " + ", ".join(f"{t} {v:g} bps" for t, v in breaches))
    if brief:
        lines += ["", brief.get("headline", "")] + ["- " + b for b in brief.get("bullets", [])]
    for t, a, b, obs in cds_moves:
        lines.append(f"CDS {t}: {a:g} -> {b:g} bps{obs}")
    if qualidade:
        lines += ["", f"Qualidade dos dados: {qualidade}."]
    if siglas:
        lines += ["", "Siglas neste briefing:"] + [f"- {k}: {v}" for k, v in siglas.items()]
    return "\n".join(lines) + "\n"


def build(d, snaps):
    """(assunto, texto, html, há alerta?)."""
    m, comps, der = d["meta"], d["companies"], d.get("derived", {})
    gen, asof, ref_day = m.get("generated", ""), m.get("cdsAsOf", {}), today_br()
    brief = m.get("dailyBrief") or {}

    breaches = [(c["ticker"], c["cds"]) for c in comps if c.get("cds") is not None and c["cds"] > CDS_ALERT]
    precos, cds_moves, ultimo = _variacoes(comps, snaps)
    news = new_alerts(m, ultimo, precos, cds_moves)
    rows = _indicadores(comps, der, precos)
    qualidade = _qualidade(m, comps, ref_day)
    siglas = _siglas(brief)

    auditoria = [f"<b>{esc(a['area'])}:</b> {esc(a['finding'])}" for a in m.get("audit", []) if a.get("sev") == "alta"]
    html = (
        '<div style="font-family:-apple-system,Segoe UI,Roboto,Arial,sans-serif;color:#1a1a1a;max-width:760px">'
        '<h2 style="margin:0 0 4px">Magnificent 7 — Briefing diário</h2>'
        f'<p style="color:#555;margin:0 0 14px">Dados de {esc(dbr(gen))} · preços de {esc(dbr(m.get("marketSnapshot")))}</p>'
        + _alertas_html(news, breaches, asof)
        + f'<p style="margin:0 0 6px"><a href="{URL}" style="background:#6c7cff;color:#fff;padding:10px 18px;border-radius:10px;'
          'text-decoration:none;font-weight:600;display:inline-block">Abrir dashboard</a></p>'
        + _briefing_html(brief)
        + ("<p style='font-size:11.5px;color:#666;margin:10px 0 0'><b>Siglas neste briefing:</b> "
           + " · ".join(f"<b>{esc(k)}</b> — {esc(v)}" for k, v in siglas.items()) + "</p>" if siglas else "")
        + _lista("O que mudou no crédito", [f"{t}: {a:g} → {b:g} bps ({b-a:+g}){obs}" for t, a, b, obs in cds_moves])
        + '<h3 style="margin:18px 0 6px">Indicadores-chave</h3>' + _tabela_indicadores(rows)
        + '<h3 style="margin:18px 0 6px">CDS 5 anos</h3>' + _tabela_cds(rows, m.get("cdsRef", []), asof, ref_day)
        + (f"<p style='font-size:11.5px;color:#666;margin:10px 0 0'><b>Qualidade dos dados:</b> {esc(qualidade)}.</p>" if qualidade else "")
        + _lista("Próximos catalisadores", _catalisadores(m, ref_day))
        + _lista("Ressalvas de dados (auditoria)", auditoria, "font-size:12.5px;color:#444")
        + '<p style="font-size:11.5px;color:#999;margin-top:18px">CDS são cotações pontuais de imprensa (dado proprietário); '
          f'⚠ = cotação com mais de {CDS_STALE_DAYS} dias. '
          'P/E, FCF yield e caixa líquido recalculados do data.json. Conteúdo informativo, sem recomendação de investimento. '
          f'<a href="{REPO}" style="color:#999">Repositório</a></p></div>')

    prefix = f"🔴 NOVO ALERTA: {cut('; '.join(news), 60)} — " if news else "⚠️ ALERTA — " if breaches else ""
    head = brief.get("headline")
    subject = f"{prefix}Mag 7 · {dbr(gen)}" + (f" — {cut(head)}" if head else "")
    return subject, _texto(gen, news, breaches, brief, cds_moves, qualidade, siglas), html, bool(breaches or news)


RETRY_WAIT_S = 60


def _transitorio(exc, enviando):
    """Vale tentar de novo sem risco de mandar o e-mail duas vezes? 4.x.x é "tente de novo" por definição do SMTP;
    queda de rede só conta antes do envio (depois, não dá para saber se o Gmail já aceitou a mensagem)."""
    if isinstance(exc, smtplib.SMTPResponseException):
        return 400 <= exc.smtp_code < 500
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return all(400 <= cod < 500 for cod, _ in exc.recipients.values())
    return not enviando


def deliver(user, pwd, rcpt, raw):
    """Duas tentativas: a Action só dispara no push de data.json, então um 451 passageiro do Gmail custaria o e-mail do dia."""
    for tentativa in (1, 2):
        enviando = False
        try:
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=60) as s:
                s.login(user, pwd)
                enviando = True
                s.sendmail(user, rcpt, raw)
            return
        except OSError as exc:  # SMTPException é OSError
            if tentativa == 2 or not _transitorio(exc, enviando):
                raise
            print(f"Recusa transitória ({type(exc).__name__}: {exc}); nova tentativa em {RETRY_WAIT_S} s.")
            time.sleep(RETRY_WAIT_S)


def main():
    force = os.environ.get("MAG7_FORCE_SEND") == "1" or os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    if "--dry-run" in sys.argv:
        d = load_data()
        subj, text, html, al = build(d, load_snapshots())
        print(subj + "\n\n" + text)
        open(os.environ.get("MAG7_PREVIEW", "preview.html"), "w", encoding="utf-8").write(html)
        return
    if not force and "[skip-email]" in commit_message():
        print("Commit marcado com [skip-email]: e-mail NAO enviado.")
        return
    if not force and already_sent_today():
        print("Trava diária: já houve envio hoje (America/Sao_Paulo). E-mail NAO enviado.")
        return

    # Portão de qualidade: dados inválidos bloqueiam o envio (mesmas regras do CI)
    import subprocess
    here = os.path.dirname(os.path.abspath(__file__))
    v = subprocess.run([sys.executable, os.path.join(here, "validate.py")], capture_output=True, text=True)
    print(v.stdout + v.stderr)
    if v.returncode != 0:
        print("VALIDAÇÃO FALHOU: e-mail NAO enviado. Corrija o data.json e faça novo commit.")
        sys.exit(1)

    user = os.environ["MAG7_SMTP_USER"]
    pwd = os.environ["MAG7_SMTP_APP_PASSWORD"]
    dest = [x.strip() for x in os.environ.get("MAG7_EMAIL_DEST", user).split(",") if x.strip()]
    bcc = [x.strip() for x in os.environ.get("MAG7_EMAIL_BCC", "").split(",") if x.strip()]

    d = load_data()
    subject, text, html, alerted = build(d, load_snapshots())

    msg = MIMEMultipart("alternative")
    msg["Subject"], msg["From"], msg["To"] = subject, user, ", ".join(dest)
    msg.attach(MIMEText(text, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    deliver(user, pwd, dest + bcc, msg.as_string())
    print(f"E-mail enviado para {dest} | alerta: {alerted}")
    if os.environ.get("MAG7_WRITE_LOG") == "1":
        write_log()
        print(f"{LOG} atualizado (lastSent = {today_br().isoformat()}).")


if __name__ == "__main__":
    main()
