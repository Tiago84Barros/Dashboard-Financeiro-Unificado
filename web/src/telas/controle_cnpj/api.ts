import { buscarJson, postarJson } from "@/lib/api"
import type { RespostaLancamento } from "@/telas/controle_financeiro/tipos"
import type { Balanco, Base, Dre, Impostos, Lancamentos, NovoLancamentoCnpj, OpcoesCnpj, Previstos, VisaoGeral } from "./tipos"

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

// ── Gravação (token de escrita; a identidade vem do servidor) ────────────────────────────────────────────
const RAIZ_GRAVACAO = "/api/configuracoes/controle-cnpj"
const gravar = (caminho: string, corpo: unknown) => postarJson<RespostaLancamento>(`${RAIZ_GRAVACAO}/${caminho}`, corpo)

export const buscarOpcoesCnpj = () => buscarJson<OpcoesCnpj>(`${RAIZ_GRAVACAO}/opcoes`)
export const criarLancamentoCnpj = (corpo: NovoLancamentoCnpj) => gravar("lancamento/criar", corpo)
export const classificarLancamentos = (escolhas: { id: string; categoria: string }[]) =>
  gravar("lancamento/classificar", { escolhas })
export const corrigirCategoria = (id: string, categoria: string | null, lembrar: boolean) =>
  gravar("lancamento/corrigir", { id, categoria, lembrar })
export const excluirLancamento = (id: string) => gravar("lancamento/excluir", { id, confirmar: true })
export const darBaixa = (id: string, data_pagamento: string, valor_pago: number) =>
  gravar("previsto/baixa", { id, data_pagamento, valor_pago })
export const excluirPrevisto = (id: string) => gravar("previsto/excluir", { id, confirmar: true })
export const criarCategoria = (nome: string, grupo: string) => gravar("categoria/criar", { nome, grupo })
export const renomearCategoria = (codigo: string, novo_nome: string) => gravar("categoria/renomear", { codigo, novo_nome })
export const excluirCategoria = (codigo: string) => gravar("categoria/excluir", { codigo, confirmar: true })
export const salvarEmpresa = (cnpj: string, razao_social: string, anexo: string) =>
  gravar("empresa/salvar", { cnpj, razao_social, anexo })
