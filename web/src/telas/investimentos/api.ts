import { buscarJson, postarJson } from "@/lib/api"
import type { ChatInfo, RespostaChat } from "@/kit/Chat"
import type { AnaliseAlertasPayload, AnaliseClassePayload, AnaliseExteriorPayload, AnaliseTesouroPayload, BaseInvest, CorrelacaoDados, DashboardInvest, DependenciasInvest, DesempenhoInvest, FiltrosProventosAtivo, HistoricoInvest, ImpostoRendaPayload, InteligenciaPayload, LeituraFitIA, MacroInvest, ProventosAtivo, PosicoesInvest, ProventosRicoPayload, ResumoRelatoriosIA, StressInvest, SubabaClasse, ValuationPortfolioPayload, VisaoGeralInvest } from "./tipos"

const RAIZ = "/api/investimentos"

export const buscarBase = () => buscarJson<BaseInvest>(`${RAIZ}/base`)
export const buscarDashboard = () => buscarJson<DashboardInvest>(`${RAIZ}/dashboard`)
export const buscarMacro = () => buscarJson<MacroInvest>(`${RAIZ}/macro`)
export const buscarDependencias = () => buscarJson<DependenciasInvest>(`${RAIZ}/dependencias`)
export const buscarCorrelacao = () => buscarJson<CorrelacaoDados>(`${RAIZ}/correlacao`)
export const buscarHistorico = () => buscarJson<HistoricoInvest>(`${RAIZ}/historico`)
export const buscarProventosRico = () => buscarJson<ProventosRicoPayload>(`${RAIZ}/proventos-rico`)
export const buscarAnaliseVisaoGeral = () => buscarJson<VisaoGeralInvest>(`${RAIZ}/analise/visao-geral`)
export const buscarAnaliseDesempenho = (periodo: string, subaba?: SubabaClasse) =>
  buscarJson<DesempenhoInvest>(`${RAIZ}/analise/desempenho?${new URLSearchParams(subaba ? { periodo, subaba } : { periodo })}`)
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

// Chats da carteira (Visão Geral e uma sub-aba por classe): a única escrita da API
// (histórico), com token de partida. A classe vai na rota; fora da lista, a API dá 422.
export type ClasseChat = "geral" | "acoes" | "fiis" | "tesouro" | "exterior"
const chatDa = (classe: ClasseChat) => `/api/chat/carteira/${classe}`
export const buscarChat = (classe: ClasseChat) => buscarJson<ChatInfo>(chatDa(classe))
export const enviarChat = (classe: ClasseChat, pergunta: string, valoresReais: boolean) =>
  postarJson<RespostaChat>(`${chatDa(classe)}/mensagem`, { pergunta, valores_reais: valoresReais })
/** Dossiê de doze seções da classe (não existe para a Visão Geral). */
export const gerarDossie = (classe: Exclude<ClasseChat, "geral">, valoresReais: boolean) =>
  postarJson<RespostaChat>(`${chatDa(classe)}/dossie`, { valores_reais: valoresReais })
export const limparChat = (classe: ClasseChat) => postarJson<{ ok: boolean }>(`${chatDa(classe)}/limpar`)

/** 4g5: resumo dos relatórios por IA de um ativo. Chama a LLM paga; um pedido por vez.
 *  `versao` é a dos trechos na tela: a API recusa se eles mudaram desde então. */
export const resumirRelatoriosIA = (ticker: string, versao: string) =>
  postarJson<ResumoRelatoriosIA>(`/api/chat/inteligencia/relatorios/${encodeURIComponent(ticker)}/resumo`, { versao })

/** 4g6: leitura de Portfolio Fit por LLM de um ativo. Chama a LLM paga; um pedido por vez.
 *  `versao` é a do contexto na tela: a API recusa se a carteira ou a política mudaram. */
export const gerarLeituraFitIA = (ticker: string, versao: string) =>
  postarJson<LeituraFitIA>(`/api/chat/inteligencia/fit/${encodeURIComponent(ticker)}/leitura`, { versao })
