/** Modelo de visão: junta os dois JSON, calcula os derivados (núcleo da Fase 1) e resolve nomes e datas. */
import { deriveAll, trailing, waccOf } from "../lib/finance.ts";
import { unwrapDerived } from "../lib/valor.ts";
import { derivedDateRows, type DateRow } from "../lib/datas.ts";
import { capexIntensity, parseSnapshots, type Snapshot } from "../lib/credit.ts";
import { dividendYield } from "../lib/indicators.ts";
import { type IndRow } from "../lib/indicators.ts";
import { type AuditInput, type Finding } from "../lib/signals.ts";
import { parseGlossary, type Glossary } from "../lib/glossary.ts";
import { parseProvenance, type Provenance } from "../lib/provenance.ts";
import { parseSharesOut, type SharesOut } from "../lib/shares.ts";
import { evAdjRows, parseEvAdjust, type EvAdjRow, type EvAdjust } from "../lib/evadj.ts";
import { parseSbc, sbcRows, type SbcRow, type SbcTtm } from "../lib/sbc.ts";
import { sensitivityRows, type SensRow } from "../lib/sensibilidade.ts";
import { parseWaccInputs, type WaccInputs, type WaccRow } from "../lib/wacc.ts";
import { mergeCompanies, type DailyFile, type FundamentalsFile } from "../lib/merge.ts";
import type { CompanyInput, DerivedResult, Ticker } from "../types.ts";

export interface CdsRow {
  ticker: string;
  name: string;
  bps: number | null;
  asOf: string | null;
  ref: boolean; // referência fora das Mag 7 (ORCL, CRWV)
  rating: { sp: string; moody: string } | null;
}
export interface Brief {
  headline: string;
  bullets: string[];
  sources: { label: string; url: string }[];
  date: string;
}
export interface ViewModel {
  generated: string;
  marketSnapshot: string;
  names: Record<string, string>;
  companies: CompanyInput[];
  derived: Record<Ticker, DerivedResult>;
  cds: CdsRow[];
  /** Rótulos dos trimestres (receita, lucro, margem) e dos anos fiscais (FCF). */
  periods: string[];
  fcfPeriods: string[];
  /** Siglas e definições (`glossary.json`); vazio se o arquivo falhar (o painel segue sem dicas). */
  glossary: Glossary;
  brief: Brief | null;
  /** null = data.json sem `meta.provenance` (ou malformada): a seção do rodapé some. */
  provenance: Provenance | null;
  /** null = fundamentals.json sem `derived.sharesOut` (ou malformado): a seção do rodapé some. */
  sharesOut: SharesOut | null;
  /** null = fundamentals.json sem `derived.waccInputs` (ou malformado): o DCF reverso usa o WACC único e a seção do rodapé some. */
  waccInputs: WaccInputs | null;
  /** WACC por empresa (vazio sem `waccInputs`). */
  wacc: WaccRow[];
  /** Crescimento implícito do DCF reverso com o WACC deslocado (±1 e ±2 p.p.); só empresas com balanço. */
  sensitivity: SensRow[];
  /** null = fundamentals.json sem `derived.sbcTTM` válido: a seção "FCF após SBC" some. */
  sbcTtm: SbcTtm | null;
  /** Linhas de FCF após SBC (só empresas com FCF TTM e SBC válidos). */
  sbc: SbcRow[];
  sbcNote: string;
  /** null = fundamentals.json sem `derived.evAdjust` válido: a seção "EV ajustado" some. */
  evAdjust: EvAdjust | null;
  /** Linhas de EV ajustado (só empresas com os três itens confirmados). */
  evAdj: EvAdjRow[];
  evAdjNote: string;
  /** Data, nível e fonte dos números de entrada trimestrais já no formato v2 (vazio se nenhum bloco migrou). */
  derivedDates: DateRow[];
  capexLabels: string[];
  /** CapEx ÷ receita dos últimos 12 meses (%), por ticker; null sem receita válida. */
  capexIntensity: Record<string, number | null>;
  creditNotes: string[];
  methodNotes: string[];
  sources: { label: string; url: string }[];
  cdsLog: { date: string; text: string }[];
  /** null = snapshots indisponíveis (a tendência mostra aviso; o resto do painel segue). */
  snapshots: Snapshot[] | null;
  audit: AuditInput;
  findings: Finding[];
  /** Linhas da aba Indicadores (dados do ano fiscal e do trimestre de cada empresa). */
  rows: IndRow[];
  annualLabel: string;
  quarterLabel: string;
  /** Dividend yield (dividendo por ação ÷ preço do dia; sem `dividendPS`, o declarado) e margem bruta (%) de 12 meses. */
  valuationExtras: Record<string, { divYield: number | null; grossMargin: number | null }>;
  /** Balanço do trimestre mais recente de cada empresa (caixa + títulos e dívida financiada), US$ bi; datas em `asOf`. */
  balance: Record<string, { cash: number; debt: number } | undefined>;
  /** Segmentos de nuvem/IA do trimestre (vazio se a fonte não traz). */
  cloudSegments: { n: string; v: number; g: number }[];
}

function labelsFor(given: string[] | undefined, n: number): string[] {
  return given && given.length > 0 ? given : Array.from({ length: n }, (_, i) => `#${i + 1}`);
}

export function buildModel(daily: DailyFile, fund: FundamentalsFile, snapshotsRaw?: unknown, glossaryRaw?: unknown): ViewModel {
  const companies = mergeCompanies(daily, fund);
  const names: Record<string, string> = Object.fromEntries(fund.companies.map((c) => [c.ticker, c.name ?? c.ticker]));
  const asOf = daily.meta.cdsAsOf ?? {};
  const ratings = Object.fromEntries(fund.companies.map((c) => [c.ticker, c.rating ?? null]));
  const cds: CdsRow[] = [
    ...companies.map((c) => ({ ticker: c.ticker, name: names[c.ticker] ?? c.ticker, bps: c.cds, asOf: asOf[c.ticker] ?? null, ref: false, rating: ratings[c.ticker] ?? null })),
    ...(daily.meta.cdsRef ?? []).map((r) => ({ ticker: r.ticker, name: r.name, bps: r.cds, asOf: asOf[r.ticker] ?? null, ref: true, rating: r.rating ?? null })),
  ];
  const first = companies[0];
  const periods = labelsFor(fund.meta?.historyLabels, first?.revHistory.length ?? 0);
  const fcfPeriods = labelsFor(fund.meta?.fcfLabels, first?.fcfAnnual.length ?? 0);
  const capexLabels = labelsFor(fund.meta?.capexLabels, first?.capex.length ?? 0);
  // Falha alto: série de tamanho diferente dos rótulos deslocaria colunas sem aviso.
  for (const c of companies) {
    for (const [what, len, want] of [
      ["receita", c.revHistory.length, periods.length],
      ["lucro líquido", c.niHistory.length, periods.length],
      ["FCF anual", c.fcfAnnual.length, fcfPeriods.length],
      ["CapEx", c.capex.length, capexLabels.length],
    ] as const) {
      if (len !== want) throw new Error(`${c.ticker}: ${what} tem ${len} pontos, os rótulos têm ${want}`);
    }
  }
  const waccInputs = parseWaccInputs((fund.derived as { waccInputs?: unknown }).waccInputs);
  const dv = unwrapDerived(fund.derived); // leitor duplo (Fase 3): número simples ou {value,…}
  const fd = { ...dv, waccInputs: waccInputs ?? undefined };
  const derived = deriveAll(companies, fd);
  const wacc = companies.map((c) => waccOf(c, fd)).filter((w): w is WaccRow => w !== null);
  const sbcTtm = parseSbc((fund.derived as { sbcTTM?: unknown }).sbcTTM);
  const evAdjust = parseEvAdjust((fund.derived as { evAdjust?: unknown }).evAdjust);
  // EV exato por ticker: mesma conta de deriveCompany (market cap − caixa líquido arredondado a 1 casa).
  const evExact: Record<string, number | undefined> = Object.fromEntries(
    companies.flatMap((c) => {
      const bal = fund.derived.balanceQ2_2026[c.ticker];
      return bal ? [[c.ticker, c.marketCapB - Math.round((bal.cash - bal.debt) * 10) / 10]] : [];
    }),
  );
  const dailyByTicker = new Map(daily.companies.map((c) => [c.ticker, c]));
  const snaps = snapshotsRaw === undefined || snapshotsRaw === null ? null : parseSnapshots(snapshotsRaw);
  const audit: AuditInput = {
    generated: daily.meta.generated,
    marketSnapshot: daily.meta.marketSnapshot,
    totalMarketCapT: daily.meta.totalMarketCapT,
    companies: fund.companies.map((f) => {
      const d = dailyByTicker.get(f.ticker);
      const r = derived[f.ticker];
      return {
        ticker: f.ticker,
        marketCapB: d?.marketCapB ?? 0,
        weight: d?.weight ?? 0,
        cds: d?.cds ?? null,
        pd5: r?.pd5 ?? null,
        annual: f.annual,
        quarter: f.quarter,
        netCashB: r?.valuation.net ?? null,
        capexOcf: r?.capexOcf ?? null,
        fcfRecalc: dv.fcfTTM[f.ticker] !== undefined,
        fcfYield: r?.valuation.fcfYield ?? null,
        fcfYieldSrc: f.valuation.fcfYield ?? null,
      };
    }),
    catalysts: daily.meta.catalysts ?? [],
    cdsAsOf: asOf,
    snapshotCount: snaps === null ? null : snaps.length,
    snapshotLast: snaps && snaps.length ? (snaps[snaps.length - 1] as Snapshot).date : null,
  };
  const b = daily.meta.dailyBrief;
  return {
    generated: daily.meta.generated,
    marketSnapshot: daily.meta.marketSnapshot,
    names,
    companies,
    derived,
    waccInputs,
    wacc,
    sensitivity: sensitivityRows(companies, fd),
    sbcTtm,
    sbc: sbcTtm ? sbcRows(companies, dv.fcfTTM, sbcTtm) : [],
    sbcNote: (fund.derived as { sbcTTMNote?: string }).sbcTTMNote ?? "",
    evAdjust,
    evAdj: evAdjust ? evAdjRows(companies.map((c) => String(c.ticker)), evExact, evAdjust) : [],
    evAdjNote: (fund.derived as { evAdjustNote?: string }).evAdjustNote ?? "",
    derivedDates: derivedDateRows(fund.derived),
    cds,
    periods,
    fcfPeriods,
    capexLabels,
    capexIntensity: Object.fromEntries(fund.companies.map((c) => [c.ticker, dv.capexTTM ? capexIntensity([dv.capexTTM[c.ticker] ?? NaN], trailing(c.revHistory) ?? undefined) : capexIntensity(c.capex, c.annual?.revenueB)])),
    creditNotes: fund.meta?.creditNotes ?? [],
    methodNotes: fund.meta?.notes ?? [],
    sources: fund.sources ?? [],
    cdsLog: daily.meta.cdsLog ?? [],
    snapshots: snaps,
    audit,
    findings: daily.meta.audit ?? [],
    rows: fund.companies.map((f) => ({
      ticker: f.ticker,
      name: f.name ?? f.ticker,
      color: f.color ?? null,
      price: dailyByTicker.get(f.ticker)?.price ?? 0,
      marketCapB: dailyByTicker.get(f.ticker)?.marketCapB ?? 0,
      annual: f.annual ?? {},
      quarter: f.quarter ?? {},
    })),
    valuationExtras: Object.fromEntries(fund.companies.map((f) => [f.ticker, { divYield: dividendYield(dv.dividendPS?.[f.ticker], dailyByTicker.get(f.ticker)?.price ?? 0) ?? f.valuation.divYield ?? null, grossMargin: dv.grossMarginTTM?.[f.ticker] ?? null }])),
    balance: fund.derived.balanceQ2_2026,
    cloudSegments: (fund.derived.cloudSegmentsQ2_2026 ?? []).map((s) => ({ n: s.n, v: s.v, g: s.g })),
    annualLabel: fund.meta?.annualLabel ?? "ano fiscal",
    quarterLabel: fund.meta?.quarterLabel ?? "trimestre",
    glossary: parseGlossary(glossaryRaw),
    provenance: parseProvenance(daily.meta.provenance),
    sharesOut: parseSharesOut((fund.derived as { sharesOut?: unknown }).sharesOut),
    brief: b ? { headline: b.headline, bullets: b.bullets ?? [], sources: b.sources ?? [], date: b.date } : null,
  };
}
