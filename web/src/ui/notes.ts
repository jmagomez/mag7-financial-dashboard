/**
 * Notas editoriais da aba Histórico, portadas sem alteração de conteúdo do painel atual (index.html).
 * São texto fixo escrito por pessoas, não dado calculado: ao mudarem, devem ser revistas junto com os dados trimestrais.
 */
import { h, type Child } from "../lib/vdom.ts";

export type Note = Child[];

export const HIST_NOTES: Note[] = [
  ["Séries por trimestre-calendário; Nvidia tem trimestres fiscais deslocados ~1 mês (aproximados)."],
  ["Lucro GAAP: Apple Q3'24 (imposto UE ~US$ 10 bi) e Meta Q3'25 (imposto ~US$ 15,9 bi) reduzem pontualmente o resultado, assim como o encargo jurídico de US$ 9,9 bi da Meta no Q3'26; ganhos de investimento elevam Amazon/Alphabet em 2025–26."],
  [h("b", {}, "2T'26 e 3T'26:"), " os picos de lucro de Alphabet (US$ 112 bi) e Amazon (US$ 63 bi) no 2T'26 vêm de ganhos NÃO realizados com participações (~US$ 77 bi e ~US$ 53 bi, sem caixa); nesses trimestres a margem não reflete a operação — compare pelo lucro operacional. No 3T'26 a Alphabet teve perda não realizada de ~US$ 8,7 bi com ações e o lucro voltou ao nível da operação."],
];

export const FCF_NOTES: Note[] = [
  ["FCF por ano fiscal (real). O FCF de um único trimestre é sazonal e reportado de forma inconsistente entre fontes; por isso a granularidade anual."],
  ["Amazon caiu de US$ 38 bi (FY24) para ~US$ 11 bi (FY25) por CapEx de IA; Nvidia saltou de US$ 3,8 bi (FY23) a US$ 60,9 bi (FY25)."],
];

export const CAPEX_NOTES: Note[] = [
  ["CapEx = compras de imobilizado (caixa), por ano fiscal de cada empresa. Microsoft exclui arrendamentos financeiros (incluindo-os, o total do FY2025 é bem maior, ~US$ 88 bi)."],
  [h("b", {}, "Nvidia é fabless"), ": não possui fábricas — quem carrega o CapEx pesado de manufatura são a TSMC (wafers e empacotamento CoWoS) e SK Hynix/Samsung/Micron (memória HBM). Esse custo entra no CMV/estoque, não no CapEx. Por isso o CapEx próprio da Nvidia (escritórios, laboratórios de P&D, servidores internos/DGX Cloud) é minúsculo: FY2025 US$ 3,2 bi e FY2026 (enc. jan/2026) US$ 6,0 bi — quase o dobro, mas ~3% da receita, contra 27–43% nos hyperscalers (12 meses até o 3T'26)."],
  [h("b", {}, "O investimento econômico real da Nvidia é bem maior"), " do que a linha de CapEx sugere: pré-pagamentos e compromissos de compra à TSMC (dezenas de bilhões, contabilizados como estoque/compromissos), arrendamentos de capacidade (DGX Cloud, ~US$ 2,9 bi em ativos de lease) e participações estratégicas (ex.: ~US$ 13 bi ligados à Groq, além de CoreWeave) — nenhum entra no CapEx. Obs.: o ano fiscal da Nvidia é ~11 meses adiantado; a coluna FY2025 do gráfico é o exercício encerrado em jan/2025."],
  [h("b", {}, "Do outro lado:"), " o CapEx dos hyperscalers é, em boa parte, a receita da Nvidia. Amazon US$ 132 bi (FY2025), Alphabet US$ 91 bi, Meta US$ 70 bi, Microsoft US$ 65 bi (caixa). Projeções das empresas para 2026, atualizadas em out/2026: Amazon ~US$ 220 bi, Alphabet US$ 195–205 bi, Microsoft ~US$ 170 bi (ano-calendário) e Meta US$ 135–145 bi (inclui principal de arrendamentos financeiros). As definições diferem: não some."],
];

export const CAPEX_INT_NOTES: Note[] = [
  ["CapEx ÷ receita, 12 meses até o 3T'26. Mede a intensidade de capital: Meta (~43%), Microsoft (~39%), Alphabet (~34%) e Amazon (~27%) reinvestem pesado em data centers de IA; Nvidia (~3%) e Apple (~2%) são leves em capital (modelo fabless / manufatura terceirizada)."],
];

export const CAPEX_OCF_NOTES: Note[] = [
  ["Fluxo de caixa operacional e CapEx dos 12 meses até o 3T'26. Acima de ~80% (vermelho) o CapEx absorve quase todo o caixa operacional; ", h("b", {}, "acima de 100%"), ", como na Amazon, o investimento supera o caixa gerado e o crescimento passa a depender de dívida ou caixa acumulado — a ponte entre a tese de IA e o risco de crédito/CDS."],
  ["CapEx bruto, sem arrendamentos financeiros. A definição pesa em dois casos: na Amazon, descontando vendas de imobilizado e incentivos, a razão seria ~125%; na Meta, somando o principal dos arrendamentos financeiros, ~81%, acima do limiar."],
];

export const PD_NOTES: Note[] = [
  [h("b", {}, "PD 5a implícita"), " ≈ 1 − exp(−5·s/(1−R)), com recuperação R = 40% e taxa de risco constante. É uma leitura ", h("b", {}, "neutra ao risco"), ": inclui prêmio de risco e liquidez, então tende a ", h("b", {}, "superestimar"), " a probabilidade real de default. Use para comparar empresas, não como previsão."],
];

export const TREND_NOTE: Note = ["Cada ponto é a cotação vigente naquele dia; um ponto que não muda indica ", h("b", {}, "ausência de cotação nova"), ", não estabilidade do crédito (ver data da cotação na tabela de ratings)."];

const MESES = ["Jan–Mar", "Abr–Jun", "Jul–Set", "Out–Dez"];

/** Legenda do período, a partir dos rótulos do arquivo: escrita à mão, ficava no trimestre anterior até alguém lembrar. */
export function periodCaption(period: "annual" | "quarter", annualLabel: string, quarterLabel: string): string {
  if (period === "annual") return `Último ano fiscal de cada empresa (${annualLabel}).`;
  const m = /^Q([1-4]) (\d{4})$/.exec(quarterLabel);
  const quando = m ? `${MESES[Number(m[1]) - 1]} ${m[2]}` : quarterLabel;
  return `Trimestre-calendário ${quando}, alinhado entre as empresas.`;
}

export const TABLE_NOTE: Note = ["Valores GAAP salvo indicação."];

/** Texto editorial do 3T'26 (reescrito em nov/2026 a partir dos releases e 10-Q); os números de lucro (operacional → líquido) são conferidos contra `fundamentals.json` em `valuation.test.ts`. Revisar a cada trimestre. */
export const VAL_NOTES: Note[] = [
  [h("b", {}, "A leitura decisiva de qualidade do lucro."), " Quando o lucro líquido e o operacional (GAAP, trimestre) são próximos, o líquido reflete a operação. Quando o ", h("b", {}, "líquido"), " supera muito o ", h("b", {}, "operacional"), ", o excesso é NÃO operacional — tipicamente ganhos não realizados (mark-to-market) com participações, sem caixa; nesses casos o P/E e a margem GAAP do trimestre enganam."],
  [h("b", {}, "O que mudou no 3T'26:"), " ", h("b", {}, "Alphabet"), " (op 40,6 → líq 26,5) e ", h("b", {}, "Amazon"), " (op 28,1 → líq 20,7) voltaram a ter líquido MENOR que o operacional: a Alphabet absorveu perda não realizada de ~US$ 8,7 bi com ações (≈ −US$ 6,7 bi líquido de impostos) e a Amazon não teve ganho relevante com a Anthropic. Atenção ao P/E TTM: os ganhos do 2T'26 (~US$ 77 bi na Alphabet e ~US$ 53 bi na Amazon) ainda estão na janela de 12 meses, assim como ~US$ 31 bi de ganhos com participações da Nvidia (antes de impostos); o P/E GAAP dessas empresas continua enganoso — use o P/E core."],
  [h("b", {}, "O outro lado:"), " em ", h("b", {}, "Apple"), " (op 35,6 → líq 30,7), ", h("b", {}, "Microsoft"), " (45,9 → 36,6) e ", h("b", {}, "Nvidia"), " (77,5 → 65,3) o líquido é MENOR que o operacional (impostos) — lucro de alta qualidade. Ressalvas: o líquido da Nvidia embute ~US$ 1,8 bi de ganhos com participações (antes de impostos) e o da Microsoft ~US$ 0,2 bi com a OpenAI. ", h("b", {}, "Meta"), " (op 13,0 → líq 9,9): o operacional carrega encargo jurídico de US$ 9,9 bi (acordo com 52 procuradores-gerais); sem ele seria ~US$ 22,9 bi. ", h("b", {}, "Tesla"), " (op 0,7 → líq 0,8): lucros pequenos nos dois níveis e perda de ~US$ 0,14 bi com a SpaceX no trimestre."],
  [h("b", {}, "Regra dos 40"), " = crescimento da receita (últimos 12 meses contra os 12 anteriores) + margem de FCF (FCF ÷ receita, 12 meses). Acima de 40% indica equilíbrio entre crescer e gerar caixa."],
  [h("b", {}, "Caixa líquido"), " = caixa + títulos negociáveis (curto e longo prazo) menos dívida financiada (bonds/commercial paper), sem arrendamentos nem participações não negociáveis. Inclui ações de outras empresas com cotação em bolsa: US$ 90,4 bi na Alphabet, US$ 44,2 bi na Nvidia, US$ 4,1 bi na Amazon e US$ 3,1 bi na Meta. Sem elas, o caixa líquido seria de US$ 48,6 bi na Alphabet e US$ 21,1 bi na Nvidia, e o maior seria o da Apple. A Microsoft não inclui US$ 10,2 bi de títulos de dívida de longo prazo. A Meta vendeu US$ 12,5 bi em ações preferenciais conversíveis em 29/10/2026, depois deste balanço: caixa e preferenciais entram juntos no próximo, quase sem efeito no EV. Fonte: balanços do 3T 2026 (SEC e releases; a data de cada empresa está no rodapé); Tesla aproximado. Para megacaps é só ±1–4% do valor de mercado, então EV ≈ valor de mercado."],
  [h("b", {}, "Nuvem/IA e dispersão:"), " os segmentos de nuvem/IA são os divulgados nos releases do trimestre (a Microsoft deixou de divulgar o Intelligent Cloud no FY27 e não informa o Azure em US$, então fica fora do gráfico; o Azure cresceu +48%). Na dispersão, EV ≈ valor de mercado para megacaps e o crescimento é o da receita dos últimos 12 meses contra os 12 anteriores; empresas com crescimento ou EV/EBITDA indisponível ficam fora do gráfico e aparecem só na tabela."],
  [h("b", {}, "DCF reverso:"), " crescimento de FCF em 10 anos que o EV atual embute (WACC por empresa, calculado no rodapé, e crescimento terminal 3%). É uma leitura do que o preço pressupõe, não uma projeção."],
];
