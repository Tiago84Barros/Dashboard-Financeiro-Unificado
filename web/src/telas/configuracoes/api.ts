import { buscarJson } from "@/lib/api"
import type {
  Banco, Confianca, DadosMercado, Documentacao, FiltroRestricoes, Mapa, Restricoes, VisaoGeralDoc,
} from "./tipos"

export const buscarMapa = () => buscarJson<Mapa>("/api/configuracoes/mapa")
export const buscarConfianca = () => buscarJson<Confianca>("/api/configuracoes/confianca")

/** Sem filtro, a API aplica o padrão do Streamlit (fila em aberto de Restrição e Erro). */
export function buscarRestricoes(filtro?: FiltroRestricoes, recarregar = false) {
  const q = new URLSearchParams(filtro ? { ...filtro } : {})
  if (recarregar) q.set("recarregar", "true")
  const s = q.toString()
  return buscarJson<Restricoes>(`/api/configuracoes/restricoes${s ? `?${s}` : ""}`)
}

export const buscarDocumentacao = () => buscarJson<Documentacao>("/api/configuracoes/documentacao")

/** O HTML da Visão geral no tema da tela (`dark` | `light`, os temas do Streamlit). */
export const buscarVisaoGeral = (tema: VisaoGeralDoc["tema"]) =>
  buscarJson<VisaoGeralDoc>(`/api/configuracoes/documentacao/visao-geral?tema=${tema}`)

export const buscarDadosMercado = () => buscarJson<DadosMercado>("/api/configuracoes/dados-mercado")
export const buscarBanco = () => buscarJson<Banco>("/api/configuracoes/banco")
