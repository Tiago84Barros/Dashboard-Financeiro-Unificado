import { buscarJson, postarJson } from "@/lib/api"
import type { PosicaoAnterior } from "./tipos"

// Editores de preço médio e de posição anterior (api/editores_investimentos.py): a API grava com as
// mesmas funções do Streamlit (core.precos_medios_manuais e core.posicao_anterior). Nenhuma regra mora aqui.

const BASE = "/api/configuracoes/investimentos"

export interface AtivoPrecoMedio {
  ticker: string
  preco_medio: number | null
  /** De onde vem o preço médio hoje; null quando já é o informado por você. */
  fonte: string | null
  declarado: { preco_medio: number | null; nota: string } | null
}

export interface EditorPrecoMedioPayload {
  titulo: string
  explicacao: string
  ativos: AtivoPrecoMedio[]
  declarados: { ticker: string; preco_medio: number | null; nota: string }[]
}

export interface AtivoPosicaoAnterior {
  ticker: string
  quantidade_sugerida: number | null
  declarado: { quantidade: number | null; custo_total: number | null; nota: string } | null
}

export interface EditorPosicaoAnteriorPayload {
  bloco: PosicaoAnterior | null
  ativos: AtivoPosicaoAnterior[]
}

export interface RespostaEditor { mensagem: string }

export const buscarEditorPrecoMedio = () => buscarJson<EditorPrecoMedioPayload>(`${BASE}/preco-medio`)
export const salvarPrecoMedio = (ticker: string, preco_medio: number, nota: string) =>
  postarJson<RespostaEditor>(`${BASE}/preco-medio/salvar`, { ticker, preco_medio, nota })
export const apagarPrecoMedio = (ticker: string) =>
  postarJson<RespostaEditor>(`${BASE}/preco-medio/apagar`, { ticker, confirmar: true })

export const buscarEditorPosicaoAnterior = () => buscarJson<EditorPosicaoAnteriorPayload>(`${BASE}/posicao-anterior`)
export const salvarPosicaoAnterior = (ticker: string, quantidade: number, custo_total: number, nota: string) =>
  postarJson<RespostaEditor>(`${BASE}/posicao-anterior/salvar`, { ticker, quantidade, custo_total, nota })
export const apagarPosicaoAnterior = (ticker: string) =>
  postarJson<RespostaEditor>(`${BASE}/posicao-anterior/apagar`, { ticker, confirmar: true })

/** Texto do campo numérico → número, ou null se vazio ou inválido (a regra do valor fica na API). */
export function numeroDoCampo(texto: string): number | null {
  const limpo = texto.trim().replace(",", ".")
  if (!limpo) return null
  const n = Number(limpo)
  return Number.isFinite(n) ? n : null
}

/** Chave do formulário de um ativo: muda com o ticker e com a declaração gravada. */
export function chaveDoFormulario(ativo: { ticker: string; declarado: unknown }): string {
  return `${ativo.ticker}|${JSON.stringify(ativo.declarado ?? null)}`
}
