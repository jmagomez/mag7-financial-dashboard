/**
 * Largura do desenho dos gráficos, em unidades do SVG. Encolher um desenho de 760 para os 290 px de um celular
 * deixava o texto com 4 a 7 px; com uma largura por faixa de tela, a letra sai com tamanho próximo do pedido no CSS.
 */
export const LARGURA_CHEIA = 760;
const FAIXAS: readonly (readonly [string, number])[] = [
  ["(max-width: 480px)", 330],
  ["(max-width: 700px)", 460],
];

export const tela = { largura: LARGURA_CHEIA };

/** Ajusta a largura ao dispositivo e avisa quando ele muda de faixa (girar o celular, redimensionar a janela). */
export function acompanhaTela(aoMudar: () => void): void {
  const listas = FAIXAS.map(([consulta, largura]) => ({ mq: matchMedia(consulta), largura }));
  const atualiza = (): void => {
    tela.largura = listas.find((l) => l.mq.matches)?.largura ?? LARGURA_CHEIA;
  };
  atualiza();
  for (const { mq } of listas) {
    mq.addEventListener("change", () => {
      atualiza();
      aoMudar();
    });
  }
}

/** De quantos em quantos rótulos do eixo cabem sem encostar um no outro (≈6,5 px por caractere em 11 px). */
export function passoDosRotulos(rotulos: readonly string[], largura: number): number {
  const maior = Math.max(0, ...rotulos.map((r) => r.length)) * 6.5 + 8;
  return Math.max(1, Math.ceil((rotulos.length * maior) / largura));
}
