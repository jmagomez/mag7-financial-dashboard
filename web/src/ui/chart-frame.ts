/**
 * ChartFrame: todo gráfico sai com (1) título, (2) resumo em texto, (3) SVG com rótulo acessível e
 * (4) tabela alternativa com os mesmos números. Linhas `dim` (dado defasado) ficam esmaecidas e FORA do ranking.
 */
import { fmtNum, fmtUnit } from "../lib/format.ts";
import type { Chip } from "../lib/freshness.ts";
import { h, type VNode } from "../lib/vdom.ts";
import { LARGURA_CHEIA, tela } from "./tela.ts";

export interface BarDatum {
  label: string;
  value: number | null;
  chip?: Chip;
  /** Esmaecida e excluída do ranking e do resumo. */
  dim?: boolean;
  /** Cor fixa da empresa (0–6, mesma ordem de `m.companies`); sem ela a barra usa a cor de destaque. */
  slot?: number;
  /** Células extras da tabela alternativa (mesma ordem de `ChartSpec.columns`). */
  cells?: string[];
}
export interface ChartSpec {
  id: string;
  title: string;
  /** Resumo em texto, lido por leitores de tela e visível. */
  summary: string;
  unit: string;
  digits?: number;
  data: BarDatum[];
  /** Cabeçalhos das colunas extras da tabela. */
  columns?: string[];
}

/** Ordem de exibição: ranking (desc) dos válidos; depois os defasados (desc); por fim os sem valor. */
export function ranked(data: readonly BarDatum[]): BarDatum[] {
  const val = (d: BarDatum): number => d.value ?? -Infinity;
  const live = data.filter((d) => d.value !== null && !d.dim).sort((a, b) => val(b) - val(a));
  const stale = data.filter((d) => d.value !== null && d.dim).sort((a, b) => val(b) - val(a));
  const none = data.filter((d) => d.value === null);
  return [...live, ...stale, ...none];
}

const ROW = 30;
const LABEL_W = 170;
const BAR_MAX = 360;
const VALUE_W = 110;
/** No celular o nome sobe para uma linha própria e a barra usa a largura toda. */
const ROW_CEL = 48;
const r1 = (v: number): number => Math.round(v * 10) / 10;

export function chartFrame(spec: ChartSpec): VNode {
  const rows = ranked(spec.data);
  const digits = spec.digits ?? 1;
  const max = Math.max(0, ...rows.map((r) => r.value ?? 0));
  const min = Math.min(0, ...rows.map((r) => r.value ?? 0));
  const cel = tela.largura < LARGURA_CHEIA;
  const row = cel ? ROW_CEL : ROW;
  const barX = cel ? 0 : LABEL_W;
  const barMax = cel ? tela.largura - VALUE_W : BAR_MAX;
  const width = barX + barMax + VALUE_W;
  const height = rows.length * row + 8;
  // Com valor negativo, o zero anda para dentro do desenho e a barra dele sai para a esquerda.
  const escala = barMax / (max - min || 1);
  const zero = r1(barX - min * escala);

  const bars = rows.map((r, i) => {
    const y = i * row + 4;
    const by = cel ? y + 22 : y;
    const w = r.value ? Math.max(1, r1(Math.abs(r.value) * escala)) : 0;
    const neg = r.value !== null && r.value < 0;
    return h(
      "g",
      {},
      h("text", { x: 0, y: y + 17, class: "lbl" }, r.label),
      // Linha do zero por trecho: no celular ela não pode riscar o nome, que fica acima da barra.
      min < 0 && r.value !== null ? h("line", { x1: zero, x2: zero, y1: by - (cel ? 1 : 5), y2: by + (cel ? 21 : 25), class: "axis0" }) : null,
      w > 0 ? h("rect", { x: neg ? r1(Math.max(0, zero - w)) : zero, y: by, width: w, height: ROW - 10, rx: 3, class: r.dim ? "bar dim" : r.slot !== undefined ? `bar c${r.slot}` : "bar" }) : null,
      // O número do negativo fica à direita do zero, onde não há barra.
      h("text", { x: r.value === null && cel ? 0 : r1(zero + (neg ? 0 : w) + 8), y: by + 17, class: r.dim ? "val dim" : "val" }, fmtUnit(r.value, digits, spec.unit)),
    );
  });

  const head = ["Item", `Valor (${spec.unit})`, ...(spec.columns ?? []), ...(rows.some((r) => r.chip) ? ["Idade do dado"] : [])];
  const table = h(
    "table",
    {},
    h("caption", {}, spec.title),
    h("thead", {}, h("tr", {}, ...head.map((c) => h("th", { scope: "col" }, c)))),
    h(
      "tbody",
      {},
      ...rows.map((r) =>
        h(
          "tr",
          { class: r.dim ? "dim" : undefined },
          h("th", { scope: "row" }, r.label),
          h("td", { class: "num" }, fmtNum(r.value, digits)),
          ...(r.cells ?? []).map((c) => h("td", {}, c)),
          rows.some((x) => x.chip) ? h("td", {}, r.chip ? h("span", { class: `chip chip-${r.chip.level}` }, r.chip.text) : "") : null,
        ),
      ),
    ),
  );

  return h(
    "figure",
    { class: "chart", id: spec.id },
    h("figcaption", {}, spec.title),
    h("p", { class: "summary" }, spec.summary),
    h(
      "svg",
      { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": `${spec.title}. ${spec.summary}`, preserveAspectRatio: "xMinYMin meet" },
      ...bars,
    ),
    h("details", { class: "alt" }, h("summary", {}, "Ver como tabela"), h("div", { class: "tw" }, table)),
  );
}
