/**
 * LineFrame: gráfico de linhas (várias empresas × períodos) em SVG próprio, com resumo em texto, rótulo direto no fim
 * de cada linha (a cor nunca é o único sinal: séries 5–7 também mudam o tracejado) e tabela alternativa completa.
 */
import { fmtNum } from "../lib/format.ts";
import { logAxis, niceTicks, spreadLabels } from "../lib/history.ts";
import { h, type VNode } from "../lib/vdom.ts";
import { LARGURA_CHEIA, passoDosRotulos, tela } from "./tela.ts";

export interface Series {
  label: string;
  values: (number | null)[];
  /** Cor da paleta (0–6); sem ela, a ordem da série. */
  slot?: number;
  /** Força o traço; sem ele, o da cor (séries 5–7 tracejadas). */
  tracejada?: boolean;
}
export interface LineSpec {
  id: string;
  title: string;
  subtitle: string;
  summary: string;
  /** Sufixo exibido nas células ("%" ou ""). A unidade em palavras vai no `subtitle`. */
  suffix: string;
  /** "log": eixo logarítmico (só valores > 0; os demais viram lacuna). */
  scale?: "log";
  /** Casas decimais nas células da tabela (padrão 1). */
  digits?: number;
  periods: string[];
  series: Series[];
}

const H = 380;
const MT = 12;
const MB = 30;
export const PALETTE_SIZE = 7;

export function lineFrame(spec: LineSpec): VNode {
  const W = tela.largura;
  const cel = W < LARGURA_CHEIA;
  const ML = cel ? 40 : 48;
  const MR = cel ? 58 : 70;
  const log = spec.scale === "log";
  const series = spec.series.map((s) => ({ ...s, values: s.values.map((v) => (v === undefined || (log && v !== null && v <= 0) ? null : v)) }));
  const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
  const { ticks, min, max } = log ? logAxis(all) : niceTicks(Math.min(0, ...all), Math.max(0, ...all), 5);
  const n = spec.periods.length;
  const x = (i: number): number => (n <= 1 ? (ML + W - MR) / 2 : ML + (i / (n - 1)) * (W - ML - MR));
  const frac = (v: number): number => (log ? (Math.log10(v) - Math.log10(min)) / (Math.log10(max) - Math.log10(min)) : (v - min) / (max - min));
  const y = (v: number): number => MT + (1 - frac(v)) * (H - MT - MB);

  const grid = ticks.map((t) =>
    h(
      "g",
      {},
      h("line", { x1: ML, x2: W - MR, y1: y(t), y2: y(t), class: t === 0 && !log ? "axis0" : "gl" }),
      h("text", { x: ML - 6, y: y(t) + 4, class: "tick end" }, fmtNum(t, 0)),
    ),
  );
  // Conta do fim para o começo: o período mais recente sempre aparece.
  const passo = passoDosRotulos(spec.periods, W - ML - MR);
  const xl = spec.periods.map((p, i) => ((n - 1 - i) % passo === 0 ? h("text", { x: x(i), y: H - 8, class: "tick mid" }, p) : null));

  const ends = series.map((s) => {
    for (let i = s.values.length - 1; i >= 0; i--) if (s.values[i] !== null && s.values[i] !== undefined) return { i, v: s.values[i] as number };
    return null;
  });
  const labelY = spreadLabels(ends.map((e) => (e ? y(e.v) + 4 : 0)), 14, MT + 6, H - MB);

  const lines = series.map((s, k) => {
    const traco = s.tracejada === undefined ? "" : s.tracejada ? " tracejada" : " solida";
    const cls = `l${(s.slot ?? k) % PALETTE_SIZE}${traco}`;
    const segs: string[] = [];
    let cur: string[] = [];
    s.values.forEach((v, i) => {
      if (v === null || v === undefined) {
        if (cur.length) segs.push(cur.join(" "));
        cur = [];
      } else cur.push(`${cur.length ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`);
    });
    if (cur.length) segs.push(cur.join(" "));
    const e = ends[k];
    return h(
      "g",
      {},
      ...segs.map((d) => h("path", { d, class: `ln ${cls}` })),
      ...s.values.map((v, i) => (v === null || v === undefined ? null : h("circle", { cx: x(i).toFixed(1), cy: y(v).toFixed(1), r: 2.5, class: `pt ${cls}` }))),
      e ? h("text", { x: x(e.i) + 8, y: labelY[k] as number, class: "endl" }, s.label) : null,
    );
  });

  const table = h(
    "table",
    {},
    h("caption", {}, `${spec.title} (${spec.subtitle})`),
    h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Empresa"), ...spec.periods.map((p) => h("th", { scope: "col" }, p)))),
    h(
      "tbody",
      {},
      ...series.map((s) =>
        h("tr", {}, h("th", { scope: "row" }, s.label), ...s.values.map((v) => h("td", { class: "num" }, v === null || v === undefined ? "n/d" : `${fmtNum(v, spec.digits ?? 1)}${spec.suffix}`))),
      ),
    ),
  );

  return h(
    "figure",
    { class: "chart full", id: spec.id },
    h("figcaption", {}, spec.title),
    h("p", { class: "sub" }, spec.subtitle),
    h("p", { class: "summary" }, spec.summary),
    h("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${spec.title}. ${spec.summary}`, preserveAspectRatio: "xMinYMin meet" }, ...grid, ...xl, ...lines),
    h("details", { class: "alt", open: true }, h("summary", {}, "Tabela com todos os valores"), h("div", { class: "tw" }, table)),
  );
}
