import { buscarJson, postarJson } from "@/lib/api"

// Estratégia de investimentos (api/configuracoes_estrategia.py): o payload chega pronto da API, que usa as
// mesmas funções do Streamlit (core.estrategia). Nenhuma regra de validação, progresso ou alerta mora aqui.

export type TipoCampo = "escolha" | "multi" | "numero" | "bool" | "texto" | "alocacao" | "limites"
export type ValorCampo = boolean | number | string | string[] | Record<string, number | null> | null

export interface CampoEstrategia {
  chave: string
  rotulo: string
  tipo: TipoCampo
  grupo: string
  obrigatorio: boolean
  opcoes: { valor: string; rotulo: string }[]
  minimo: number | null
  maximo: number | null
  unidade: string | null
  valor: ValorCampo
}

export interface MensagemEstrategia {
  papel: "assistant" | "user"
  texto: string
}

export interface EntrevistaEstrategia {
  llm_disponivel: boolean
  /** O que a pessoa conta pode ir a uma IA gratuita; null quando não vai. */
  aviso_ia?: string | null
  mensagens: MensagemEstrategia[]
  turnos: number
  max_turnos: number
  limite_atingido: boolean
  perfil: string
  perfil_legenda: string
}

export interface RascunhoEstrategia {
  id: string
  /** Marca do rascunho que a tela mostra; muda a cada gravação. */
  revisao: string | null
  versao: number
  minimos_completos: boolean
  faltantes: string[]
  alertas: string[]
  campos: CampoEstrategia[]
  classes: { chave: string; nome: string }[]
  max_texto: number
  entrevista: EntrevistaEstrategia
  rotulo_descartar: string
}

export interface LinhaResposta {
  Grupo: string
  Campo: string
  Resposta: string
  Origem: string
}

export interface VigenteEstrategia {
  versao: number
  status: string
  precisa_revisao: boolean
  motivos: string[]
  alertas: string[]
  respostas: LinhaResposta[]
}

export interface SituacaoEstrategia {
  status: string
  rotulo: string
  icone: string
  versao: number | null
  concluida_em: string | null
  editando_versao: number | null
  pct: number
  rotulo_progresso: string
  contagem: string | null
}

export interface EstrategiaPayload {
  titulo: string
  tabela_ausente: boolean
  info?: string
  situacao?: SituacaoEstrategia
  rascunho?: RascunhoEstrategia | null
  vigente?: VigenteEstrategia | null
  texto_ia?: { rascunho: boolean; texto: string } | null
  avisos: string[]
  detalhes: string[]
}

/** Recado da API: os mesmos tipos do flash do Streamlit (st.success / st.warning / st.info). */
export interface RecadoEstrategia {
  tipo: "success" | "warning" | "info"
  texto: string
}

export interface RespostaGravacao {
  ok: boolean
  erros?: string[]
  recado?: RecadoEstrategia | null
}

const RAIZ = "/api/configuracoes/estrategia"

export const buscarEstrategia = () => buscarJson<EstrategiaPayload>(RAIZ)
export const iniciarEstrategia = () => postarJson<{ ok: boolean; rascunho_id: string | null }>(`${RAIZ}/iniciar`, {})
export const enviarMensagemEstrategia = (rascunhoId: string, texto: string) =>
  postarJson<RespostaGravacao>(`${RAIZ}/mensagem`, { rascunho_id: rascunhoId, texto })
export const salvarRespostasEstrategia = (rascunhoId: string, revisao: string | null,
                                          valores: Record<string, ValorCampo>) =>
  postarJson<RespostaGravacao>(`${RAIZ}/respostas`, { rascunho_id: rascunhoId, revisao, valores })
export const concluirEstrategia = (rascunhoId: string) =>
  postarJson<RespostaGravacao>(`${RAIZ}/concluir`, { rascunho_id: rascunhoId })
export const descartarEstrategia = (rascunhoId: string) =>
  postarJson<RespostaGravacao>(`${RAIZ}/descartar`, { rascunho_id: rascunhoId, confirmar: true })

// Quanto de bolsa combina com a queda que a pessoa aguenta (api/encaixe_queda.py).

export interface LinhaQueda { oscila_pct: number; brasil_pct: number; outros_paises_pct: number }

export interface EncaixeInicial {
  valor_carteira: number
  exemplo: boolean
  queda_salva_pct: number | null
  rascunho: { id: string; revisao: string | null } | null
  tabela: LinhaQueda[]
  avisos_fixos: string[]
  legenda: string
  origem: string
  avisos: string[]
}

export interface ResultadoEncaixe {
  situacao: "CABE" | "PASSA" | "INDEFINIDO" | "FALTA_RESPOSTA"
  motivo: string
  teto_pct: number | null
  oscila_pct: number | null
  oscila_max_pct: number | null
  incompleto: boolean
  passado: string | null
  avisos: string[]
}

export interface CalculoEncaixe {
  teto: string | null
  plano: ResultadoEncaixe
  carteira: ResultadoEncaixe | null
  avisos: string[]
}

export const buscarEncaixe = () => buscarJson<EncaixeInicial>(`${RAIZ}/encaixe`)
export const calcularEncaixe = (queda: number | null, rfOscila: number | null) =>
  postarJson<CalculoEncaixe>(`${RAIZ}/encaixe`, { queda_pct: queda, rf_oscila_pct: rfOscila })

// Quanto o aporte e o tempo pesam (api/aporte_tempo.py). Tudo em dinheiro de hoje.

export interface AporteInicial {
  inicial: number | null
  aporte: number | null
  anos: number | null
  /** O prazo escolhido na estratégia, por extenso. */
  prazo: string | null
  rascunho: { id: string; revisao: string | null } | null
  avisos: string[]
  avisos_fixos: string[]
  origem: string
}

export interface CenarioAporte {
  taxa_pct: number
  final: number
  colocado: number
  rendimento: number
  virada: number | null
  virada_texto: string
}

export interface AlavancaAporte {
  chave: string
  texto: string
  /** true: a pessoa controla (aporte, tempo, custo). */
  controla: boolean
  final: number
  diferenca: number
  diferenca_pct: number | null
}

export interface CalculoAporte {
  falta: string[]
  pergunta: string | null
  resumo: string | null
  cenarios: CenarioAporte[]
  alavancas: AlavancaAporte[]
  queda: string | null
  sobra: { alerta: boolean; texto: string } | null
  /** As respostas que mudaram, prontas para salvar no rascunho. */
  mudou: Record<string, ValorCampo>
}

export const buscarAporte = () => buscarJson<AporteInicial>(`${RAIZ}/aporte-tempo`)
export const calcularAporte = (inicial: number | null, aporte: number | null, anos: number | null) =>
  postarJson<CalculoAporte>(`${RAIZ}/aporte-tempo`, { inicial, aporte, anos })

/** Uma classe da carteira contra o alvo. Percentuais do patrimônio todo. */
export interface LinhaDivisao {
  classe: string
  rotulo: string
  valor: number
  atual_pct: number
  alvo_pct: number
  diferenca_pp: number
  aportar: number
  falta: number | null // null: só com aporte não chega no alvo
}

export interface ReferenciaDivisao {
  chave: string
  rotulo: string
  divisao: string
  no_lugar_pct: number
  falta_aportar: number | null // null: só com aporte não chega no alvo
  meses: number | null
  resumo: string[]
  linhas: LinhaDivisao[]
}

export interface PainelDivisao {
  avisos: string[]
  vazio: string | null
  sem_divisao: string | null
  aporte: number | null
  padrao: string
  referencias: ReferenciaDivisao[]
  por_dentro: string[]
  estudo: string
  origem: string
  limites: string[]
  /** A divisão dos estudos, pronta para o rascunho; nula quando já é a do usuário. */
  adotar: Record<string, ValorCampo> | null
  /** Só na tela da estratégia: o rascunho que o "usar esta divisão" altera. */
  rascunho?: { id: string; revisao: string | null } | null
}

export interface NotaCriacao {
  texto: string
  hoje: string | null
  etfs: { ticker: string; nome: string; pct_total: number }[]
  aviso: string | null
  detalhes: string[]
}

export const buscarDivisao = (edicao: boolean) =>
  buscarJson<PainelDivisao>(`${RAIZ}/divisao${edicao ? "/edicao" : ""}`)
export const buscarNotaCriacao = (mercado: "b3" | "fii" | "us") =>
  buscarJson<NotaCriacao>(`${RAIZ}/divisao/criacao/${mercado}`)
