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
