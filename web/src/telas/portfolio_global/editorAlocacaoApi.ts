import { buscarJson, postarJson } from "@/lib/api"
import type { RespostaEditor } from "@/telas/investimentos/editoresApi"

// Editor da alocação-alvo (api/editor_alocacao.py): a API grava com a mesma função do Streamlit
// (core.portfolio.repository.save_allocation_targets), que normaliza os pesos. Nenhuma regra mora aqui.

const BASE = "/api/configuracoes/portfolio-global/alocacao"

export interface ClasseAlocacao { id: string; rotulo: string; valor: number }

export interface EditorAlocacaoPayload {
  titulo: string
  /** Peso salvo de cada classe, em % (0 quando não há alocação salva). */
  classes: ClasseAlocacao[]
  renda_fixa: number
  total: number
  salva: boolean
  textos: { renda_fixa: string; ajuda_renda_fixa: string; total: string; ajuda_total: string; botao: string }
  /** Divisão do estudo, em %: o botão só preenche os campos, sem gravar. */
  estudo: { botao: string; texto: string; classes: Record<string, number>; renda_fixa: number }
  limites: { peso: number; renda_fixa: number }
}

export const buscarEditorAlocacao = () => buscarJson<EditorAlocacaoPayload>(BASE)
export const salvarAlocacao = (pesos: Record<string, number>, renda_fixa_pct: number, total_brl: number) =>
  postarJson<RespostaEditor>(`${BASE}/salvar`, { pesos, renda_fixa_pct, total_brl })

/** Muda quando a releitura traz outra alocação salva: o formulário volta aos valores gravados. */
export const chaveDoFormularioAlocacao = (d: EditorAlocacaoPayload) =>
  JSON.stringify([d.classes.map((c) => [c.id, c.valor]), d.renda_fixa, d.total])
