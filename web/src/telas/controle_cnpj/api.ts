import { buscarJson } from "@/lib/api"
import type { Balanco, Base, Dre, Impostos, Lancamentos, Previstos, VisaoGeral } from "./tipos"

const RAIZ = "/api/controle-cnpj"

function rota(caminho: string, params: Record<string, string | number | undefined> = {}): string {
  const q = new URLSearchParams()
  for (const [chave, valor] of Object.entries(params)) {
    if (valor !== undefined && valor !== "") q.set(chave, String(valor))
  }
  const consulta = q.toString()
  return `${RAIZ}/${caminho}${consulta ? `?${consulta}` : ""}`
}

export interface MesAno { ano: number; mes: number }

export const buscarBase = () => buscarJson<Base>(rota("base"))
export const buscarVisaoGeral = () => buscarJson<VisaoGeral>(rota("visao-geral"))
export const buscarPrevistos = () => buscarJson<Previstos>(rota("previstos"))

/** `periodo` null = todos os meses (ano e mês saem juntos ou nenhum). `categorias`: códigos separados por vírgula. */
export const buscarLancamentos = (periodo: MesAno | null, categorias: string, busca: string) =>
  buscarJson<Lancamentos>(rota("lancamentos", { ano: periodo?.ano, mes: periodo?.mes, categorias, busca: busca.trim() ? busca : "" }))

export const buscarDre = (periodo: MesAno | null, tipo: string) =>
  buscarJson<Dre>(rota("dre", { ano: periodo?.ano, mes: periodo?.mes, periodo: tipo }))

/** `data` ISO; vazia = hoje (a API decide). */
export const buscarBalanco = (data: string) => buscarJson<Balanco>(rota("balanco", { data }))

export const buscarImpostos = (periodo: MesAno | null) =>
  buscarJson<Impostos>(rota("impostos", { ano: periodo?.ano, mes: periodo?.mes }))
