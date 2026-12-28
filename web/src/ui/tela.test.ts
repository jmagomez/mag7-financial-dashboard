import assert from "node:assert/strict";
import { afterEach, test } from "node:test";
import { toHtml } from "../lib/vdom.ts";
import { chartFrame } from "./chart-frame.ts";
import { lineFrame } from "./line-frame.ts";
import { rotulosDaDispersao } from "./scatter.ts";
import { LARGURA_CHEIA, passoDosRotulos, tela } from "./tela.ts";

afterEach(() => {
  tela.largura = LARGURA_CHEIA;
});

test("celular: barras e linhas são desenhadas na largura da tela, não encolhidas", () => {
  const barras = { id: "b", title: "t", summary: "s", unit: "US$ bi", data: [{ label: "Nvidia Data Center", value: 107.6 }] };
  const linhas = { id: "l", title: "t", subtitle: "s", summary: "r", suffix: "", periods: ["Q1", "Q2"], series: [{ label: "AAA", values: [1, 2] }] };
  assert.ok(toHtml(chartFrame(barras)).includes('viewBox="0 0 640 '));
  assert.ok(toHtml(lineFrame(linhas)).includes('viewBox="0 0 760 '));
  tela.largura = 330;
  assert.ok(toHtml(chartFrame(barras)).includes('viewBox="0 0 330 '));
  assert.ok(toHtml(lineFrame(linhas)).includes('viewBox="0 0 330 '));
});

test("eixo do tempo: rótulos que não cabem são pulados e o último sempre aparece", () => {
  assert.equal(passoDosRotulos(["Q1'25", "Q2'25"], 640), 1);
  const dias = Array.from({ length: 45 }, (_, i) => `d${String(i).padStart(4, "0")}`);
  assert.ok(passoDosRotulos(dias, 642) > 1);
  const html = toHtml(lineFrame({ id: "l", title: "t", subtitle: "s", summary: "r", suffix: "", periods: dias, series: [{ label: "AAA", values: dias.map((_, i) => i) }] }));
  const eixo = [...html.matchAll(/class="tick mid">([^<]*)</g)].map((m) => m[1]);
  assert.equal(eixo.at(-1), "d0044");
  assert.ok(eixo.length < 20);
});

test("dispersão: nomes de bolhas vizinhas não se cobrem nem saem do desenho", () => {
  const pts = [
    { x: 100, y: 200, r: 10, texto: "Microsoft" },
    { x: 102, y: 203, r: 10, texto: "Amazon" },
    { x: 320, y: 100, r: 10, texto: "Nvidia" },
  ];
  const caixas = rotulosDaDispersao(pts, 330).map((c, i) => ({ ...c, w: (pts[i]?.texto.length ?? 0) * 7.5 }));
  for (const c of caixas) assert.ok(c.x >= 0 && c.x + c.w <= 330);
  const [a, b] = caixas;
  assert.ok(a && b && (Math.abs(a.y - b.y) >= 13 || a.x + a.w <= b.x || b.x + b.w <= a.x));
});

test("barra de valor negativo sai para a esquerda do zero, no mesmo tamanho relativo", () => {
  const data = [{ label: "A", value: 139 }, { label: "B", value: -65.8 }, { label: "C", value: null }];
  for (const largura of [LARGURA_CHEIA, 330]) {
    tela.largura = largura;
    const html = toHtml(chartFrame({ id: "b", title: "t", summary: "s", unit: "US$ bi", data }));
    const zero = Number(/<line x1="([\d.]+)"/.exec(html)?.[1]);
    const barras = [...html.matchAll(/<rect x="([\d.]+)" y="[\d.]+" width="([\d.]+)"/g)].map((m) => ({ x: Number(m[1]), w: Number(m[2]) }));
    const [a, b] = barras;
    assert.ok(a && b && barras.length === 2);
    assert.ok(Math.abs(a.x - zero) < 0.01 && Math.abs(b.x + b.w - zero) < 0.11);
    assert.ok(Math.abs(a.w / b.w - 139 / 65.8) < 0.05);
  }
  // Sem negativo, nada muda: sem linha de zero e barras a partir da borda.
  tela.largura = LARGURA_CHEIA;
  const so = toHtml(chartFrame({ id: "b", title: "t", summary: "s", unit: "x", data: [{ label: "A", value: 2 }] }));
  assert.ok(!so.includes("<line") && so.includes('<rect x="170" y="4" width="360"'));
});
