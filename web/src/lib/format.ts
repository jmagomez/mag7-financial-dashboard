const cache = new Map<number, Intl.NumberFormat>();

/** Número em pt-BR com `digits` casas; null/NaN/∞ viram "n/d" (nunca um zero que pareça dado). O que arredonda a zero sai sem "-". */
export function fmtNum(n: number | null | undefined, digits = 1): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return "n/d";
  let f = cache.get(digits);
  if (!f) {
    f = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
    cache.set(digits, f);
  }
  return f.format(n).replace(/^-(?=[0.,]+$)/, "");
}

/** Número com a unidade como se escreve em português: "43,2%", "36,7x", "US$ 131,8 bi", "1.294 bps". */
export function fmtUnit(n: number | null | undefined, digits: number, unit: string): string {
  const v = fmtNum(n, digits);
  if (v === "n/d") return v;
  if (unit.startsWith("US$ ")) return `US$ ${v} ${unit.slice(4)}`;
  return /^[%x]/.test(unit) ? `${v}${unit}` : `${v} ${unit}`.trim();
}

/** Ponto final sem duplicar o de uma abreviação ("25,8% a.a." não vira "a.a.."). */
export const dot = (s: string): string => (s.endsWith(".") ? s : `${s}.`);

/** "2026-11-06" → "06/11". */
export function fmtDate(iso: string): string {
  const [, m, d] = iso.split("-");
  return `${d}/${m}`;
}

/** "2026-11-09" → "09/11/2026". */
export const fmtDateFull = (iso: string): string => iso.split("-").reverse().join("/");
