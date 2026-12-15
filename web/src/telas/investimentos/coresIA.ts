import type { TomConfrontoIA } from "./tipos"

/** Cor de cada tom que a API manda nas telas da Inteligência dos Ativos. */
export const COR_TOM_IA: Record<TomConfrontoIA, string> = {
  bom: "var(--cor-positivo)", normal: "var(--texto)", atencao: "var(--cor-alerta)",
  ruim: "var(--cor-negativo)", mudo: "var(--texto-suave)", info: "var(--cor-info)",
}
