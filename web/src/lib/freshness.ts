/**
 * Idade dos dados. A referência é `meta.generated` (data do arquivo); só a etiqueta de preços do cabeçalho usa também a
 * data do leitor (`refDate`), para acusar a rotina que parou. Os limites são DECISÕES DE DESIGN da v2, não regra de mercado.
 */
const DAY = 86_400_000;
export const FRESH_MAX_DAYS = 7;
export const CDS_STALE_AFTER_DAYS = 30;

export type Level = "fresh" | "aging" | "stale";
export interface Chip {
  level: Level;
  text: string;
}

const WORD: Record<Level, string> = { fresh: "atual", aging: "atenção", stale: "defasado" };

function toUtc(iso: string): number {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) throw new Error(`data inválida: ${iso}`);
  return Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3]));
}

export const ageDays = (asOf: string, ref: string): number => Math.round((toUtc(ref) - toUtc(asOf)) / DAY);

/** Feriados da NYSE em dias de semana (https://www.nyse.com/markets/hours-calendars, lido em 27/12/2026). Acrescentar 2030 até o fim de 2029. */
const NYSE_CLOSED = new Set([
  "2026-11-26", "2026-12-25",
  "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
  "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19", "2028-07-04", "2028-09-04", "2028-11-23", "2028-12-25",
  "2029-01-01", "2029-01-15", "2029-02-19", "2029-03-30", "2029-05-28", "2029-06-19", "2029-07-04", "2029-09-03", "2029-11-22", "2029-12-25",
]);

/** Data usada para a idade dos preços: a mais recente entre a do arquivo e a do leitor (relógio atrasado não rejuvenesce o dado). */
export const refDate = (generated: string, today?: string): string => (today && today > generated ? today : generated);

function isTradingTime(t: number): boolean {
  const wd = new Date(t).getUTCDay();
  return wd !== 0 && wd !== 6 && !NYSE_CLOSED.has(new Date(t).toISOString().slice(0, 10));
}

/** Há pregão da NYSE nesta data? */
export const isTradingDay = (iso: string): boolean => isTradingTime(toUtc(iso));

/** Pregões da NYSE em (from, to]: dias de semana menos os feriados de NYSE_CLOSED. Inclui o de `to`, mesmo que ainda não tenha fechado. */
export function tradingDays(from: string, to: string): number {
  let n = 0;
  for (let t = toUtc(from) + DAY; t <= toUtc(to); t += DAY) if (isTradingTime(t)) n++;
  return n;
}

export function levelOf(age: number, staleAfter: number = CDS_STALE_AFTER_DAYS): Level {
  if (age <= FRESH_MAX_DAYS) return "fresh";
  return age <= staleAfter ? "aging" : "stale";
}

/** Chip de idade para um dado com data própria. O nível também vai em palavra: a cor nunca é o único sinal. */
export function ageChip(asOf: string | null | undefined, ref: string, staleAfter: number = CDS_STALE_AFTER_DAYS): Chip {
  if (!asOf) return { level: "stale", text: "defasado · sem data" };
  const age = ageDays(asOf, ref);
  const level = levelOf(age, staleAfter);
  const [, m, d] = asOf.split("-");
  return { level, text: `${WORD[level]} · ${d}/${m} · ${age} d` };
}

/** Resultados trimestrais: DECISÃO DE DESIGN da v2. Até 91 d após o fim do trimestre ainda não há trimestre mais novo;
 * até 135 d o seguinte já fechou e a divulgação está pendente; depois disso o dado está defasado. */
export const QUARTER_FRESH_MAX_DAYS = 91;
export const QUARTER_STALE_AFTER_DAYS = 135;

/** "Q2 2026" → "2026-06-30" (último dia do trimestre-calendário); rótulo fora do formato → null. */
export function quarterEnd(label: string | null | undefined): string | null {
  const m = /^Q([1-4]) (\d{4})$/.exec(label ?? "");
  if (!m) return null;
  const q = Number(m[1]);
  const last = new Date(Date.UTC(Number(m[2]), q * 3, 0));
  return last.toISOString().slice(0, 10);
}

/** Chip para os dados trimestrais (resultados, valuation, histórico). Sem rótulo válido: defasado, nunca "atual" por omissão. */
export function quarterChip(label: string | null | undefined, ref: string): Chip {
  const end = quarterEnd(label);
  if (!end) return { level: "stale", text: "defasado · resultados sem trimestre válido" };
  const age = ageDays(end, ref);
  const level: Level = age <= QUARTER_FRESH_MAX_DAYS ? "fresh" : age <= QUARTER_STALE_AFTER_DAYS ? "aging" : "stale";
  return { level, text: `${WORD[level]} · resultados de ${label} · ${age} d após o fim do trimestre` };
}
