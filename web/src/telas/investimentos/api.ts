import { buscarJson, postarJson } from "@/lib/api"
import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import type { AnaliseAlertasPayload, AnaliseClassePayload, AnaliseExteriorPayload, AnaliseTesouroPayload, AtribuicaoInvest, BaseInvest, CorrelacaoDados, DashboardInvest, DependenciasInvest, DesempenhoInvest, FiltrosProventosAtivo, HistoricoInvest, ImpostoRendaPayload, InteligenciaPayload, MacroInvest, ProventosAtivo, RiscoInvest, PosicoesInvest, StressInvest, ValuationPortfolioPayload, VisaoGeralInvest } from "./tipos"

const RAIZ = "/api/investimentos"

export const buscarBase = () => buscarJson<BaseInvest>(`${RAIZ}/base`)
export const buscarDashboard = () => buscarJson<DashboardInvest>(`${RAIZ}/dashboard`)
export const buscarMacro = () => buscarJson<MacroInvest>(`${RAIZ}/macro`)
export const buscarDependencias = () => buscarJson<DependenciasInvest>(`${RAIZ}/dependencias`)
export const buscarCorrelacao = () => buscarJson<CorrelacaoDados>(`${RAIZ}/correlacao`)
export const buscarHistorico = () => buscarJson<HistoricoInvest>(`${RAIZ}/historico`)
export const buscarRisco = () => buscarJson<RiscoInvest>(`${RAIZ}/risco`)
export const buscarAtribuicao = () => buscarJson<AtribuicaoInvest>(`${RAIZ}/atribuicao`)
export const buscarAnaliseVisaoGeral = () => buscarJson<VisaoGeralInvest>(`${RAIZ}/analise/visao-geral`)
export const buscarAnaliseDesempenho = (periodo: string) =>
  buscarJson<DesempenhoInvest>(`${RAIZ}/analise/desempenho?${new URLSearchParams({ periodo })}`)
export const buscarAnalisePosicoes = () => buscarJson<PosicoesInvest>(`${RAIZ}/analise/posicoes`)
export const buscarAnaliseExterior = () => buscarJson<AnaliseExteriorPayload>(`${RAIZ}/analise/exterior`)
export const buscarAnaliseAcoes = () => buscarJson<AnaliseClassePayload>(`${RAIZ}/analise/acoes`)
export const buscarAnaliseFiis = () => buscarJson<AnaliseClassePayload>(`${RAIZ}/analise/fiis`)
export const buscarAnaliseAlertas = () => buscarJson<AnaliseAlertasPayload>(`${RAIZ}/analise/alertas`)
export const buscarValuationPortfolio = () => buscarJson<ValuationPortfolioPayload>(`${RAIZ}/analise/valuation-portfolio`)
export const buscarAnaliseTesouro = () => buscarJson<AnaliseTesouroPayload>(`${RAIZ}/analise/tesouro`)
export const buscarAnaliseStress = () => buscarJson<StressInvest>(`${RAIZ}/analise/stress`)

/** `ano` nulo = o ano que a API sugere (o último ano fechado com dado). */
export function buscarImpostoRenda(ano: string | null) {
  const q = ano ? `?${new URLSearchParams({ ano }).toString()}` : ""
  return buscarJson<ImpostoRendaPayload>(`${RAIZ}/ir${q}`)
}

/** `ativos` ausente = padrão da API (5 maiores); vazio (`ativos=`) = seleção limpa pelo usuário. */
export function buscarProventosAtivo(f: FiltrosProventosAtivo) {
  const q = new URLSearchParams({ situacao: f.situacao, periodo: f.periodo, agrup: f.agrup })
  if (f.ativos !== null) q.set("ativos", f.ativos.join(","))
  return buscarJson<ProventosAtivo>(`${RAIZ}/historico/proventos-ativo?${q.toString()}`)
}

/** Aba 🧠 Inteligência dos Ativos: só leitura (onboarding ou página resumida). */
export const buscarInteligencia = () => buscarJson<InteligenciaPayload>(`${RAIZ}/inteligencia`)

// Chat da Visão Geral: a única escrita da API (histórico), com token de partida.
const CHAT_GERAL = "/api/chat/carteira/geral"
export const buscarChatGeral = () => buscarJson<ChatInfo>(CHAT_GERAL)
export const enviarChatGeral = (pergunta: string, valoresReais: boolean) =>
  postarJson<RespostaChat>(`${CHAT_GERAL}/mensagem`, { pergunta, valores_reais: valoresReais })
export const limparChatGeral = () => postarJson<{ ok: boolean }>(`${CHAT_GERAL}/limpar`)
