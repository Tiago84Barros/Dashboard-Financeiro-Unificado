import type { ArquivoJson } from "@/kit/BaixarJson"
import type { GrupoSetor } from "@/kit/GradeSetores"
import type { PontoCurva, SerieCurva } from "@/kit/GraficoCurvaCapital"
import type { Tom } from "@/types"

/** Contrato de `/api/empresas-americanas/setores` (api/empresas_americanas_payload.py). */
export type { CardEmpresa, GrupoSetor } from "@/kit/GradeSetores"

export interface SetoresEua {
  titulo: string
  subtitulo: string
  nota: string
  metadados: { rotulo: string; valor: string }[]
  avisos: string[]
  detalhes: string[]
  vazio: string | null
  busca: string
  nota_busca: string | null
  abrir: string | null
  nota_abrir: string | null
  total: number
  mostradas: number
  restantes: number
  limite: number
  pagina: number
  setores: GrupoSetor[]
}

/** Contrato de `/api/empresas-americanas/empresa?busca=` (botão Analisar). */
export interface Candidato { ticker: string; nome: string; rotulo: string }

export interface BuscaEmpresa {
  busca: string
  candidatos: Candidato[]
  abrir: string | null
  aviso: string | null
  vazio: string | null
  detalhes: string[]
}

/** Card de indicador: valor e legenda já formatados; o tom vem do core. */
export interface CardAnalise { rotulo: string; valor: string; legenda: string; tom: Tom }

/** Série com seletor: opções, escolha padrão e uma linha por ano fiscal. */
export interface SerieAnual {
  opcoes: { chave: string; rotulo: string }[]
  padrao: string[]
  linhas: Record<string, number | null>[]
}

export interface ScoreEmpresa {
  selo: { rotulo: string; tipo: string; tom: Tom }
  principais: { rotulo: string; valor: string }[]
  acionista: { rotulo: string; valor: string }[]
  diluicao: string | null
  radar: { rotulo: string; nota: number }[]
}

/** Contrato de `/api/empresas-americanas/empresa/{symbol}`. */
export interface AnaliseEmpresa {
  symbol: string
  encontrada: boolean
  vazio: string | null
  avisos: string[]
  detalhes: string[]
  nota_streamlit: string
  aviso_escala: string
  nome?: string
  setor?: string
  industria?: string
  logo?: string
  preco_texto?: string
  precos?: { data: string; preco: number }[]
  periodos?: { rotulo: string; inicio: string | null }[]
  periodo_padrao?: string
  retornos?: { ano: string; retorno: number; texto: string; alta: number | null; queda: number | null }[]
  cagr?: CardAnalise[]
  ultimo?: CardAnalise[]
  demonstracoes?: SerieAnual | null
  dividendos?: { ano: number; valor: number }[]
  multiplos?: SerieAnual | null
  caixa?: CardAnalise[]
  fluxo?: SerieAnual | null
  capital?: CardAnalise[]
  capital_grafico?: SerieAnual | null
  rentabilidade?: CardAnalise[]
  valuation?: CardAnalise[]
  estrutura?: CardAnalise[]
  score?: ScoreEmpresa
}

// Espelha api/empresas_americanas_criacao.py (aba Criação de Portfólio). Os
// textos e números chegam prontos; o front só exibe.
/** Contrato de `/api/empresas-americanas/empresa/{symbol}/dossie` (api/empresas_americanas_dossie.py). */
export interface DossieEua {
  symbol: string
  disponivel: boolean
  vazio: string | null
  avisos: string[]
  detalhes: string[]
  selo: { rotulo: string; tom: Tom } | null
  classificacao: string
  flags: { risco: string[]; contexto: string[] }
  tese: string[]
  invalidacao: string[]
}

export type ValorControle = string | number | boolean

export interface ParametroCriacao {
  chave: string
  rotulo: string
  tipo: "opcao" | "numero" | "booleano"
  padrao: ValorControle
  ajuda: string | null
  opcoes?: { valor: string; rotulo: string }[]
  min?: number | null
  max?: number | null
  passo?: number
  inteiro?: boolean
  depende_de?: string
  exige_historico?: boolean
}

export interface PerfilMedido {
  nome: string
  resumo: string
  valores: Record<string, ValorControle>
  evidencias: string[]
  ressalva: string | null
}

export interface EstadoPerfil {
  ativo: string
  selo: string
  tom: Tom
  alertas: string[]
  personalizado: string | null
}

export interface CriacaoSpec {
  titulo: string
  metadados: { rotulo: string; valor: string }[]
  avisos: string[]
  detalhes: string[]
  vazio: string | null
  parametros: ParametroCriacao[]
  perfis: PerfilMedido[]
  valores: Record<string, ValorControle>
  perfil: EstadoPerfil
  historico_disponivel: boolean
  textos: {
    intro: string
    duas_etapas: string
    universo_acoes: string
    sem_execucao: string
    parametros_alterados: string
    titulo_perfil: string
    ajuda_perfil: string
    titulo_evidencias: string
    legenda_parametros: string
    legenda_tetos: string
    titulos: Record<string, string>
    rotulos_dispersao: Record<string, string>
    rank_ic_ajuda: string
    rank_ic_legenda: string
    metodologia: string
    nota_streamlit: string
    nota_demora: string
    macro_ajuda: string
    salvar_botao: string
    salvar_ajuda: string
  }
}

export interface KpiCriacao {
  id: string
  rotulo: string
  valor: string
  ajuda?: string | null
  alerta?: boolean | null
  detalhe?: string | null
  tom?: Tom
}

export interface CardRevisao {
  ticker: string
  categoria: string
  peso: string
  score: string
  score_valor: number | null
  tom: Tom
  situacao: string | null
  aprovado: boolean | null
  grupo: string | null
}

export interface RevisaoCriacao {
  titulo: string
  legenda: string
  kpis: KpiCriacao[]
  alocado: number
  livre: number
  cards: CardRevisao[]
  tabela: Record<string, string | number | null>[]
  sem_ativo: string | null
  metas: Record<string, string>[]
  alocacao: DadosAlocacao | null
  /** "Baixar composição para revisão": nome e conteúdo montados pela API. */
  exportacao: ArquivoJson
}

export interface DadosAlocacao {
  ativos: { nome: string; valor: number }[]
  setores: { nome: string; valor: number }[]
}

export interface LinhaAuditoria {
  industria: string
  setor: string
  status: string
  empresas: string
  lideres: string
  score_lideres: string
  vantagem: string
  cobertura: string
  spread: string
  rank_ic: string
  motivo: string
}

export interface CardSelecionada {
  symbol: string
  nome: string
  setor: string
  industria: string
  peso: string
  score: string
  capital: string
  impacto_macro: string
  giro: string
}

export interface PisoQualidade {
  legenda: string
  reprovados: { ticker: string; industria: string; motivo: string }[]
  substituicoes: { entrou: string; saiu: string; industria: string }[]
  sem_substituto: string | null
  afrouxado: { texto: string; linhas: { ticker: string; industria: string; motivo: string; cessao: string }[] } | null
  preservada: string | null
}

export interface LinhaPortao { tipo: string; texto: string; detalhe?: string }

export type ValorTabela = string | number | null

export interface CicloTravessia {
  medido: boolean
  cards: { id: string; rotulo: string; valor: string; detalhe: string | null }[]
  legenda: string | null
  linhas: Record<string, ValorTabela>[]
  ordem: string | null
}

export interface Travessia {
  titulo_ciclo: string
  ciclo: CicloTravessia
  colunas_ciclo: { chave: string; rotulo: string; pct: boolean }[]
  estilos: { titulo: string; colunas: string[]; numericas: string[]; linhas: Record<string, ValorTabela>[]; legenda: string } | null
}

export interface LinhaTrajetoria {
  ativo: string
  peso_fundamental: number | null
  peso_contextual: number | null
  delta_peso: number | null
  impacto_macro: number | null
  cobertura: number | null
}

/** Sensibilidade dos pesos ao histórico macro (rota /criacao/trajetoria). */
export interface TrajetoriaMacro {
  titulo: string
  legenda: string
  detalhes: string[]
  botao: string
  rotulo_ano: string
  colunas: { chave: keyof LinhaTrajetoria; rotulo: string }[]
  anos: number[]
  por_ano: Record<string, LinhaTrajetoria[]>
  avisos: string[]
  erro: string | null
}

export interface CriacaoResultado {
  valores: Record<string, ValorControle>
  assinatura: Record<string, unknown>
  vazio: string | null
  erro: string | null
  avisos: string[]
  detalhes: string[]
  revisao: RevisaoCriacao | null
  macro: { contexto: string | null; trajetoria: { titulo: string; legenda: string; botao: string } | null } | null
  composicao: KpiCriacao[] | null
  filtros: { resumo: { legenda: string; linhas: { criterio: string; removidas: number }[] } | null; tratamento: string } | null
  auditoria: { linhas: LinhaAuditoria[]; legenda: string } | null
  sem_carteira: string | null
  selecionadas: { legenda: string; cards: CardSelecionada[] } | null
  piso: PisoQualidade | null
  portao: { titulo: string; aberto: boolean; legenda: string; linhas: LinhaPortao[] } | null
  travessia: Travessia | null
  resumo: { kpis: KpiCriacao[]; bloqueio_publicacao: string | null; carteira_salva: string | null; info: string | null } | null
  alocacao: DadosAlocacao | null
  dispersao: { x: number; y: number; nome: string; setor: string; peso: number }[] | null
  validacao: { disponivel: boolean; texto: string; aviso: string | null } | null
  /** Id desta execução: volta no pedido de gravação. */
  execucao: string | null
}

// ── Validação histórica (etapa 5c2b): backtest PIT, só leitura ─────────────
export interface CartaoValidacao { rotulo: string; valor: string; ajuda: string | null; delta: string | null }

export interface ControlesValidacao {
  top_n: { rotulo: string; min: number; max: number; padrao: number; valor: number }
  ponderacao: { rotulo: string; valor: string; opcoes: { valor: string; rotulo: string }[] }
  benchmark: { rotulo: string; valor: string; opcoes: string[] }
}


export interface ValidacaoHistorica {
  titulo: string
  legenda: string
  controles: ControlesValidacao
  vazio: string | null
  rank_ic: { titulo: string; legenda: string; cartoes: CartaoValidacao[]; leitura: string; escala: string } | null
  liquido: { ok: boolean; aviso: string | null; titulo: string | null; cartoes: CartaoValidacao[]; cartoes_indice: CartaoValidacao[]; legenda: string | null } | null
  bruto: { titulo: string; legenda: string; cartoes: CartaoValidacao[] } | null
  benchmark: { modo: "indice" | "erro" | "sem_indice" | null; titulo: string | null; cartoes: CartaoValidacao[]; detalhe: string | null; aviso: string | null; legenda: string | null } | null
  alerta: string | null
  curva: { series: SerieCurva[]; pontos: PontoCurva[]; legenda: string; detalhe: string | null } | null
  avisos: string[]
  detalhes: string[]
}

// ── Avaliação de Portfólio (etapa 5d): carteira salva, só leitura ─────────
/** Card com a faixa decidida no core: pos (verde), neg (vermelho), neu. */
export interface CardFaixa { rotulo: string; valor: string; sub: string; mod: "pos" | "neg" | "neu" }
/** Card do macro: `cor` true sobe (favorável), false desce (adverso), null neutro. */
export interface CardMacro { rotulo: string; valor: string; sub: string; cor: boolean | null }
export interface ItemAvaliacao { ticker: string; nome: string; setor: string; industria: string; peso: string; logo: string | null }
export interface CampoMacro { chave: string; rotulo: string; minimo: number; maximo: number; passo: number; valor: number; atual: number }
export interface PortaoSalvo { titulo: string; aberto: boolean; nota: string | null; legenda: string | null; linhas: LinhaPortao[] }

export interface AvaliacaoEua {
  titulo: string
  intro: string
  estado: "ok" | "sem_carteira" | "defasada" | "falha"
  mensagem: string | null
  nota: string
  avisos: string[]
  detalhes: string[]
  carteira: { nome: string; cards: CardFaixa[]; itens: ItemAvaliacao[] } | null
  portao: PortaoSalvo | null
  cambio: { titulo: string; texto: string; referencia: string } | null
  macro: {
    titulo: string
    selo: { observado: boolean; texto: string }
    cards: CardMacro[]
    legenda_setores: string
    impulsos: { setor: string; valor: number; texto: string }[]
    controles: { titulo: string; texto: string; campos: CampoMacro[] }
    ajustado: boolean
  } | null
  quantitativa: { titulo: string; cards: CardFaixa[]; sem_pontuacao: string | null } | null
}

// 🚀 Executar Análise LLM (api/empresas_americanas_analise_llm.py): o mesmo contrato
// da B3, com `balanco_quebrado` preenchido por empresa.
export type { AnaliseLlmB3 as AnaliseLlmEua } from "@/telas/empresas_b3/tipos"
