import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import { buscarJson, postarJson } from "@/lib/api"
import type {
  Analises, Base, Cartao, CategorizacaoCartaoCorpo, Conciliacao, ConfirmacaoMovimentoCorpo, Dashboard, EdicaoCartaoCorpo, EdicaoLancamentoCorpo, EdicaoMovimentoCorpo,
  Extratos, GruposCestaIpca, IpcaPessoalV2, NovaCestaGruposCorpo, NovaCestaIpcaCorpo, NovoLancamentoCorpo, OpcoesCartao, OpcoesCestaIpca, OpcoesExtrato, OpcoesLancamento, RespostaLancamento, RetrospectivaIpca, Tabelas,
} from "./tipos"

const RAIZ = "/api/controle-financeiro"

export const buscarBase = () => buscarJson<Base>(`${RAIZ}/base`)
export const buscarDashboard = (ano: number, mes: number) =>
  buscarJson<Dashboard>(`${RAIZ}/dashboard?ano=${ano}&mes=${mes}`)

/** Anos opcionais: ausentes, a API escolhe o padrão de cada seção. */
export function buscarAnalises(ano: number, mes: number, anoCategorias?: number, anoCartao?: number) {
  const params = new URLSearchParams({ ano: String(ano), mes: String(mes) })
  if (anoCategorias !== undefined) params.set("ano_categorias", String(anoCategorias))
  if (anoCartao !== undefined) params.set("ano_cartao", String(anoCartao))
  return buscarJson<Analises>(`${RAIZ}/analises?${params.toString()}`)
}

/** Monta a query só com o que foi informado: vazio, `undefined`, `false` e os padrões "Todos"/"Todas" não vão. */
function montarQuery(params: Record<string, string | number | boolean | undefined>): string {
  const q = new URLSearchParams()
  for (const [chave, valor] of Object.entries(params)) {
    if (valor === undefined || valor === "" || valor === false || valor === "Todos" || valor === "Todas") continue
    q.set(chave, String(valor))
  }
  const texto = q.toString()
  return texto ? `?${texto}` : ""
}

/** Filtros da consulta de lançamentos. Ausente = padrão da API (ano: o mais recente; `"todos"` = sem filtro). */
export interface ParamsTabelas {
  tipo?: string
  categoria?: string
  ano?: number | "todos"
  mes?: number
  dia?: number
  texto?: string
  incluir_fatura?: boolean
}

export const buscarTabelas = (p: ParamsTabelas) =>
  buscarJson<Tabelas>(`${RAIZ}/tabelas${montarQuery({ ...p })}`)

export const buscarConciliacao = (ano: number, mes: number) =>
  buscarJson<Conciliacao>(`${RAIZ}/conciliacao?ano=${ano}&mes=${mes}`)

/** `ano` e `mes` são os da consulta (ausente = sem filtro); status/banco/direção/categoria ausentes = Todos. */
export interface ParamsExtratos {
  status?: string
  ano?: number
  mes?: number
  banco?: string
  direcao?: string
  categoria?: string
}

export const buscarExtratos = (p: ParamsExtratos) =>
  buscarJson<Extratos>(`${RAIZ}/extratos${montarQuery({ ...p })}`)

/**
 * Filtros da aba Cartão. `ref_ano`/`ref_mes` são o mês do topo da tela (só dão o padrão dos filtros).
 * `ano`/`mes` ausentes = o padrão da API; `"todos"` = sem filtro. Ausente, vazio ou `false` não vão na query; o front só manda `valor_minimo` acima de zero (ver `cartaoParams`).
 */
export interface ParamsCartao {
  ref_ano: number
  ref_mes: number
  ano?: number | "todos"
  mes?: number | "todos"
  final?: string
  categoria?: string
  tipo?: string
  texto?: string
  parceladas?: boolean
  valor_minimo?: number
}

export const buscarCartao = (p: ParamsCartao) =>
  buscarJson<Cartao>(`${RAIZ}/cartao${montarQuery({ ...p })}`)

export const buscarIpcaPessoalV2 = () => buscarJson<IpcaPessoalV2>(`${RAIZ}/ipca-pessoal-v2`)

// Chats da tela (rotas em /api/chat): a conversa fica gravada no servidor, nunca no navegador.
const CHAT_PESSOAL = "/api/chat/controle-financeiro"
const CHAT_CARTAO = "/api/chat/cartao-credito"

/** "Analista Financeiro Pessoal" (aba Análises): fala do mês do topo da tela. */
export const buscarChatPessoal = (ano: number, mes: number) =>
  buscarJson<ChatInfo>(`${CHAT_PESSOAL}?ano=${ano}&mes=${mes}`)
export const enviarChatPessoal = (pergunta: string, ano: number, mes: number) =>
  postarJson<RespostaChat>(`${CHAT_PESSOAL}/mensagem`, { pergunta, ano, mes })
export const limparChatPessoal = (ano: number, mes: number) =>
  postarJson<{ ok: boolean }>(`${CHAT_PESSOAL}/limpar`, { ano, mes })

/** Os filtros da aba no corpo do POST: só o que foi informado (o resto é o padrão da API, como na query). */
function filtrosNoCorpo(p: ParamsCartao): Record<string, string | number | boolean> {
  const corpo: Record<string, string | number | boolean> = {}
  for (const [chave, valor] of Object.entries(p)) {
    if (valor === undefined || valor === "" || valor === false) continue
    corpo[chave] = valor
  }
  return corpo
}

/** "Analista Financeiro do Cartão" (aba Cartão): fala dos lançamentos dos filtros da aba. */
export const buscarChatCartao = (p: ParamsCartao) =>
  buscarJson<ChatInfo>(`${CHAT_CARTAO}${montarQuery({ ...p })}`)
export const enviarChatCartao = (pergunta: string, p: ParamsCartao) =>
  postarJson<RespostaChat>(`${CHAT_CARTAO}/mensagem`, { ...filtrosNoCorpo(p), pergunta })
export const limparChatCartao = (p: ParamsCartao) =>
  postarJson<{ ok: boolean }>(`${CHAT_CARTAO}/limpar`, filtrosNoCorpo(p))

// Lançamento manual e edição: gravam como o dono deste computador, com o token de escrita.
const RAIZ_LANC = "/api/configuracoes/controle-financeiro/lancamento"

/** O que o formulário oferece; `ano`/`mes` (o mês do topo) só dão a data sugerida. */
export const buscarOpcoesLancamento = (ano: number, mes: number) =>
  buscarJson<OpcoesLancamento>(`${RAIZ_LANC}/opcoes?ano=${ano}&mes=${mes}`)
export const criarLancamento = (corpo: NovoLancamentoCorpo) =>
  postarJson<RespostaLancamento>(`${RAIZ_LANC}/criar`, corpo)
export const atualizarLancamento = (corpo: EdicaoLancamentoCorpo) =>
  postarJson<RespostaLancamento>(`${RAIZ_LANC}/atualizar`, corpo)

// Revisão dos extratos importados: edita ou confirma um movimento, como o dono, com o token de escrita.
const RAIZ_EXT = "/api/configuracoes/controle-financeiro/extrato"

export const buscarOpcoesExtrato = () => buscarJson<OpcoesExtrato>(`${RAIZ_EXT}/opcoes`)
export const editarMovimento = (corpo: EdicaoMovimentoCorpo) =>
  postarJson<RespostaLancamento>(`${RAIZ_EXT}/editar`, corpo)
export const confirmarMovimento = (corpo: ConfirmacaoMovimentoCorpo) =>
  postarJson<RespostaLancamento>(`${RAIZ_EXT}/confirmar`, corpo)

// Edição da fatura do cartão: edita um lançamento ou categoriza os "A revisar", como o dono, com o token de escrita.
const RAIZ_CARTAO = "/api/configuracoes/controle-financeiro/cartao"

export const buscarOpcoesCartao = () => buscarJson<OpcoesCartao>(`${RAIZ_CARTAO}/opcoes`)
export const editarLancamentoCartao = (corpo: EdicaoCartaoCorpo) =>
  postarJson<RespostaLancamento>(`${RAIZ_CARTAO}/editar`, corpo)
export const categorizarCartao = (corpo: CategorizacaoCartaoCorpo) =>
  postarJson<RespostaLancamento>(`${RAIZ_CARTAO}/categorizar`, corpo)

// Cesta do IPCA Pessoal v2: grava uma cesta nova (só acréscimo), como o dono, com o token de escrita.
const RAIZ_IPCA = "/api/configuracoes/controle-financeiro/ipca-v2"

export const buscarOpcoesCestaIpca = () => buscarJson<OpcoesCestaIpca>(`${RAIZ_IPCA}/opcoes`)
export const buscarRetrospectivaIpca = () => buscarJson<RetrospectivaIpca>(`${RAIZ_IPCA}/retrospectiva`)
export const buscarGruposCestaIpca = () => buscarJson<GruposCestaIpca>(`${RAIZ_IPCA}/grupos`)
export const criarCestaGruposIpca = (corpo: NovaCestaGruposCorpo) =>
  postarJson<RespostaLancamento>(`${RAIZ_IPCA}/cesta-grupos`, corpo)
export const criarCestaIpca = (corpo: NovaCestaIpcaCorpo) =>
  postarJson<RespostaLancamento>(`${RAIZ_IPCA}/cesta`, corpo)
