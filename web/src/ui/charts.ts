/** Montagem dos gráficos a partir do modelo. Nenhum número é calculado aqui: tudo vem de `finance.ts` ou dos dados. */
import { CDS_ALERT, pd5, trailing } from "../lib/finance.ts";
import { dot, fmtDateFull, fmtNum, fmtUnit } from "../lib/format.ts";
import { growthTtm, netOverOperating, rule40 } from "../lib/indicators.ts";
import { CAPEX_OCF_WARN } from "../lib/signals.ts";
import { ageChip, CDS_STALE_AFTER_DAYS } from "../lib/freshness.ts";
import type { BarDatum, ChartSpec } from "./chart-frame.ts";
import { ranked } from "./chart-frame.ts";
import type { ViewModel } from "./model.ts";

function leader(data: BarDatum[], unit: string, digits: number, what: string): string {
  const top = ranked(data).find((d) => d.value !== null && !d.dim);
  return top && top.value !== null ? dot(`${what}: ${top.label}, ${fmtUnit(top.value, digits, unit)}`) : "Sem dados válidos.";
}

/** Cor fixa por empresa: posição do ticker em `m.companies`. */
export function slotOf(m: ViewModel, ticker: string): number | undefined {
  const i = m.companies.findIndex((c) => c.ticker === ticker);
  return i < 0 ? undefined : i % 7;
}

function byCompany(m: ViewModel, pick: (t: ViewModel["companies"][number]) => number | null): BarDatum[] {
  return m.companies.map((c, i) => ({ label: m.names[c.ticker] ?? c.ticker, value: pick(c), slot: i % 7 }));
}

export function marketCapChart(m: ViewModel): ChartSpec {
  const data = byCompany(m, (c) => c.marketCapB);
  return { id: "c-mcap", title: "Capitalização de mercado", unit: "US$ bi", digits: 0, data, summary: `${leader(data, "US$ bi", 0, "Maior")} Preços de fechamento de ${fmtDateFull(m.marketSnapshot)}.` };
}

export function peChart(m: ViewModel): ChartSpec {
  const data = byCompany(m, (c) => m.derived[c.ticker].valuation.pe);
  return { id: "c-pe", title: "P/E (lucro líquido, 4 trimestres)", unit: "x", data, summary: `${leader(data, "x", 1, "Maior múltiplo")} Empresas com lucro ≤ 0 aparecem como n/d.` };
}

export function evEbitdaChart(m: ViewModel): ChartSpec {
  const data = byCompany(m, (c) => m.derived[c.ticker].valuation.evEbitda);
  return { id: "c-evebitda", title: "EV/EBITDA (EBITDA dos últimos 12 meses)", unit: "x", data, summary: leader(data, "x", 1, "Maior múltiplo") };
}

export function fcfYieldChart(m: ViewModel): ChartSpec {
  const data = byCompany(m, (c) => m.derived[c.ticker].valuation.fcfYield);
  return { id: "c-fcfy", title: "FCF yield (fluxo de caixa livre ÷ valor de mercado)", unit: "%", data, summary: leader(data, "%", 1, "Maior rendimento") };
}

export function divYieldChart(m: ViewModel): ChartSpec {
  // 0 ou ausente = não paga dividendo: aparece como n/d, não como barra de zero.
  const data = byCompany(m, (c) => {
    const v = m.valuationExtras[c.ticker]?.divYield ?? null;
    return v !== null && v > 0 ? v : null;
  });
  return { id: "c-divy", title: "Dividend yield", unit: "%", digits: 2, data, summary: `${leader(data, "%", 2, "Maior rendimento")} Último dividendo trimestral × 4, sobre o preço de ${fmtDateFull(m.marketSnapshot)}. Empresas sem dividendo aparecem como n/d.` };
}

export { CAPEX_OCF_WARN };

export function capexIntensityChart(m: ViewModel): ChartSpec {
  const data = byCompany(m, (c) => m.capexIntensity[c.ticker] ?? null);
  return { id: "c-capexint", title: "Intensidade de CapEx (CapEx ÷ receita, últimos 12 meses)", unit: "%", data, summary: leader(data, "%", 1, "Maior intensidade") };
}

export function capexOcfChart(m: ViewModel): ChartSpec {
  const data = byCompany(m, (c) => m.derived[c.ticker].capexOcf);
  const high = data.filter((d) => d.value !== null && d.value >= CAPEX_OCF_WARN).map((d) => d.label);
  const warn = high.length ? `Em ${CAPEX_OCF_WARN}% ou mais (CapEx absorve quase todo o caixa operacional): ${high.join(", ")}.` : `Nenhuma com ${CAPEX_OCF_WARN}% ou mais.`;
  return { id: "c-capex", title: "CapEx ÷ caixa operacional (últimos 12 meses)", unit: "%", data, summary: `${leader(data, "%", 1, "Maior intensidade")} ${warn}` };
}

export function cdsChart(m: ViewModel): ChartSpec {
  const data: BarDatum[] = m.cds.map((r) => {
    const chip = ageChip(r.asOf, m.generated, CDS_STALE_AFTER_DAYS);
    const p = pd5(r.bps);
    return {
      label: r.ref ? `${r.name} (ref.)` : r.name,
      value: r.bps,
      chip: r.bps === null ? undefined : chip,
      dim: r.bps !== null && chip.level === "stale",
      cells: [p === null ? "n/d" : `${fmtNum(p, 1)}%`],
    };
  });
  const stale = data.filter((d) => d.dim).length;
  const alerts = data.filter((d) => !d.dim && d.value !== null && d.value > CDS_ALERT).map((d) => d.label);
  const parts = [
    leader(data, "bps", 0, "Maior CDS atual"),
    alerts.length ? `Acima de ${CDS_ALERT} bps: ${alerts.join(", ")}.` : `Nenhum acima de ${CDS_ALERT} bps entre os níveis atuais.`,
    stale ? `${stale} ${stale === 1 ? "nível" : "níveis"} com mais de ${CDS_STALE_AFTER_DAYS} dias, em cinza e fora do ranking.` : "",
  ];
  return { id: "c-cds", title: "CDS de 5 anos", unit: "bps", digits: 0, data, columns: ["PD 5a implícita (R = 40%)"], summary: parts.filter(Boolean).join(" ") };
}

export function rule40Chart(m: ViewModel): ChartSpec {
  // Mesma janela de 12 meses do P/E e do FCF yield: o ano fiscal de 2025 da Nvidia terminou em jan/2025.
  const data = byCompany(m, (c) => rule40(growthTtm(c.revHistory) ?? undefined, m.derived[c.ticker].valuation.fcfB ?? undefined, trailing(c.revHistory) ?? undefined));
  const above = data.filter((d) => d.value !== null && d.value >= 40).map((d) => d.label);
  const where = above.length ? `Em 40% ou mais: ${above.join(", ")}.` : "Nenhuma chega a 40%.";
  return {
    id: "c-rule40",
    title: "Regra dos 40 (crescimento de receita + margem de FCF)",
    unit: "%",
    data,
    summary: `${leader(data, "%", 1, "Maior")} ${where} Heurística de software/tech: receita dos últimos 12 meses contra os 12 anteriores, mais FCF ÷ receita dos últimos 12 meses; 40% é o limiar.`,
  };
}

export function netCashChart(m: ViewModel): ChartSpec {
  const data: BarDatum[] = m.companies.map((c) => {
    const b = m.balance[c.ticker];
    return {
      label: m.names[c.ticker] ?? c.ticker,
      value: m.derived[c.ticker].valuation.net,
      slot: slotOf(m, c.ticker),
      cells: b ? [fmtNum(b.cash, 0), fmtNum(b.debt, 0)] : ["n/d", "n/d"],
    };
  });
  const neg = data.filter((d) => d.value !== null && d.value < 0).map((d) => d.label);
  const eq = m.companies
    .map((c) => ({ name: m.names[c.ticker] ?? c.ticker, e: m.balance[c.ticker]?.equityB ?? 0 }))
    .filter((x) => x.e > 0)
    .sort((a, b) => b.e - a.e)
    .map((x) => `${x.name} US$ ${fmtNum(x.e, 1)} bi`);
  const stakes = eq.length ? ` O caixa inclui ações de outras empresas, que oscilam com a bolsa: ${eq.join(", ")}.` : "";
  const where = neg.length ? `Dívida líquida (barra à esquerda do zero): ${neg.join(", ")}.` : "Nenhuma em dívida líquida.";
  return {
    id: "c-netcash",
    title: "Caixa líquido (+) ou dívida líquida (−)",
    unit: "US$ bi",
    digits: 1,
    data,
    columns: ["Caixa + títulos", "Dívida financiada"],
    summary: `${leader(data, "US$ bi", 1, "Maior caixa líquido")} ${where}${stakes} Balanços do trimestre mais recente de cada empresa (datas no rodapé).`,
  };
}

function waccText(m: ViewModel): string {
  if (m.wacc.length === 0) return "WACC 9%";
  const ws = m.wacc.map((w) => w.waccPct);
  return `WACC por empresa (${fmtNum(Math.min(...ws), 1)}% a ${fmtNum(Math.max(...ws), 1)}%)`;
}

export function impliedGrowthChart(m: ViewModel): ChartSpec {
  const data = byCompany(m, (c) => m.derived[c.ticker].valuation.impliedG);
  return {
    id: "c-implied",
    title: "O que está no preço: crescimento de FCF implícito (DCF reverso)",
    unit: "% a.a.",
    data,
    summary: `${leader(data, "% a.a.", 1, "Maior crescimento embutido")} CAGR de FCF em 10 anos que o EV atual embute, com ${waccText(m)} e crescimento terminal 3%. n/d: FCF negativo ou crescimento exigido acima de 30% a.a.`,
  };
}

export function peForwardChart(m: ViewModel): ChartSpec {
  const data = byCompany(m, (c) => m.derived[c.ticker].valuation.peFwd);
  return { id: "c-pefwd", title: "P/E forward (consenso)", unit: "x", digits: 1, data, summary: `${leader(data, "x", 1, "Maior múltiplo")} Consenso de analistas para os próximos 12 meses, reescalado ao preço atual. O lucro projetado é ajustado (não GAAP); o P/E TTM usa lucro GAAP.` };
}

export function earningsQualityChart(m: ViewModel): ChartSpec {
  const q = new Map(m.rows.map((r) => [r.ticker, r.quarter]));
  const data: BarDatum[] = m.companies.map((c) => {
    const p = q.get(c.ticker);
    return {
      label: m.names[c.ticker] ?? c.ticker,
      value: netOverOperating(p?.operatingIncomeB, p?.netIncomeB),
      slot: slotOf(m, c.ticker),
      cells: [p?.operatingIncomeB === undefined ? "n/d" : fmtNum(p.operatingIncomeB, 1), p?.netIncomeB === undefined ? "n/d" : fmtNum(p.netIncomeB, 1)],
    };
  });
  const high = data.filter((d) => d.value !== null && d.value >= 1.5).map((d) => `${d.label} (${fmtNum(d.value, 1)}x)`);
  const where = high.length ? `Líquido muito acima do operacional (excesso provavelmente não operacional, sem caixa): ${high.join(", ")}.` : "Nenhuma com o líquido 1,5x ou mais acima do operacional.";
  return {
    id: "c-quality",
    title: "Qualidade do lucro: lucro líquido ÷ lucro operacional (GAAP)",
    unit: "x",
    digits: 2,
    data,
    columns: ["Operacional (US$ bi)", "Líquido (US$ bi)"],
    summary: `${where} Abaixo de 1x o líquido é menor que o operacional (impostos): lucro de alta qualidade. Trimestre de referência; sem operacional positivo, n/d.`,
  };
}

export function cloudChart(m: ViewModel): ChartSpec {
  const data: BarDatum[] = m.cloudSegments.map((s) => ({ label: s.n, value: s.v, cells: [`${s.g > 0 ? "+" : ""}${fmtNum(s.g, 0)}%`] }));
  const fastest = [...m.cloudSegments].sort((a, b) => b.g - a.g)[0];
  const grow = fastest ? ` Maior crescimento a/a: ${fastest.n}, ${fastest.g > 0 ? "+" : ""}${fmtNum(fastest.g, 0)}%.` : "";
  return {
    id: "c-cloud",
    title: "Motor de nuvem/IA: receita do trimestre por segmento",
    unit: "US$ bi",
    digits: 1,
    data,
    columns: ["Crescimento a/a"],
    summary: `${leader(data, "US$ bi", 1, "Maior")}${grow} Meta, Apple e Tesla não têm segmento de nuvem; a Microsoft não divulga um segmento comparável.`,
  };
}
