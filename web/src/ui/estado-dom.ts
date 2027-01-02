/**
 * A renderização troca o DOM inteiro. Sem guardar e devolver este estado, ordenar uma tabela fechava as outras, levava a
 * rolagem horizontal de volta ao início e tirava o foco de quem navega pelo teclado; a atualização ao voltar à aba, também.
 */
export interface EstadoDom {
  abertos: Map<string, boolean>;
  rolagem: Map<string, number>;
  /** Seletor do elemento com foco, ou null. */
  foco: string | null;
}

/** Chave estável de um <details>: bloco com id mais próximo + título. */
const chave = (d: Element): string => `${d.parentElement?.closest("[id]")?.id ?? ""}|${d.querySelector("summary")?.textContent ?? ""}`;
const legenda = (t: Element): string => t.querySelector("caption")?.textContent ?? "";

export function guardaEstado(root: HTMLElement): EstadoDom {
  const a = document.activeElement;
  const marca = a instanceof HTMLElement && root.contains(a) ? a.dataset.foco : undefined;
  return {
    abertos: new Map([...root.querySelectorAll("details")].map((d) => [chave(d), d.open])),
    rolagem: new Map([...root.querySelectorAll(".tw")].filter((t) => t.scrollLeft > 0).map((t) => [legenda(t), t.scrollLeft])),
    foco: marca ? `[data-foco="${CSS.escape(marca)}"]` : a?.id && root.contains(a) ? `#${CSS.escape(a.id)}` : null,
  };
}

export function devolveEstado(root: HTMLElement, e: EstadoDom): void {
  for (const d of root.querySelectorAll("details")) d.open = e.abertos.get(chave(d)) ?? d.open;
  for (const t of root.querySelectorAll(".tw")) t.scrollLeft = e.rolagem.get(legenda(t)) ?? 0;
  if (e.foco) root.querySelector<HTMLElement>(e.foco)?.focus({ preventScroll: true });
}
