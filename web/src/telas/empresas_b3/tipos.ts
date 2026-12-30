import type { GrupoSetor } from "@/kit/GradeSetores"
import type { Tom } from "@/types"

/** Contrato de `/api/empresas-b3/setores` (api/empresas_b3_payload.py). */
export interface SetoresB3 {
  titulo: string
  subtitulo: string
  nota: string
  metadados: { rotulo: string; valor: string }[]
  avisos: string[]
  detalhes: string[]
  vazio: string | null
  total: number
  mostradas: number
  restantes: number
  limite: number
  pagina: number
  setores: GrupoSetor[]
}

/** Um cartão da análise: valor e legenda já formatados pela API. */
export interface CardB3 { rotulo: string; valor: string; legenda: string; tom: Tom }

/** Série por data (`data` = AAAA-MM-DD): opções do seletor, escolha padrão e linhas. */
export interface SerieB3 {
  opcoes: { chave: string; rotulo: string }[]
  padrao: string[]
  linhas: Record<string, string | number | null>[]
}

/** Contrato de `/api/empresas-b3/empresa?busca=` (api/empresas_b3_payload.py::buscar_empresa). */
export interface BuscaEmpresaB3 {
  busca: string
  candidatos: { ticker: string; nome: string; rotulo: string }[]
  legenda: string | null
  abrir: string | null
  aviso: string | null
  detalhes: string[]
}

/** Contrato de `/api/empresas-b3/empresa/{ticker}/score` (api/empresas_b3_score.py::montar_score). */
export interface ScoreB3 {
  ticker: string
  vazio: string | null
  avisos: string[]
  detalhes: string[]
  aviso_escala: string
  selo?: { rotulo: string; tipo: string; tom: Tom }
  cards?: { rotulo: string; valor: string }[]
  radar?: { rotulo: string; nota: number }[]
  referencia?: string
  dossie?: {
    classificacao: string
    erro: string | null
    flags: { risco: string[]; contexto: string[]; cobertura: string[] }
    pontos_fortes: string[]
    invalidacao: string[]
    criterios: { trilha: string; pontuacao: number | null; cobertura: number; indicadores: string }[]
    juros: string | null
    eventos: { data: string; categoria: string; titulo: string }[]
  }
}

/** Contrato de `/api/empresas-b3/empresa/{ticker}` (api/empresas_b3_payload.py::montar_empresa). */
export interface AnaliseEmpresaB3 {
  ticker: string
  encontrada: boolean
  vazio: string | null
  fora: { erro: string; sugestoes: string[]; varredura: string } | null
  avisos: string[]
  detalhes: string[]
  nome?: string
  setor?: string
  subsetor?: string
  logo?: string
  cotacao?: { texto: string; legenda: string }
  legenda_indicadores?: string | null
  precos?: { data: string; preco: number }[]
  periodos?: { rotulo: string; inicio: string | null }[]
  periodo_padrao?: string
  retornos?: { ano: string; retorno: number; texto: string; alta: number | null; queda: number | null }[]
  sem_precos?: { info: string; varredura: string } | null
  fundamentos?: boolean
  cagr?: CardB3[]
  ultimo?: CardB3[]
  titulo_dre?: boolean
  dre?: SerieB3 | null
  dividendos?: { data: string; valor: number }[]
  titulo_multiplos?: boolean
  multiplos?: SerieB3 | null
  fluxo?: { cards: CardB3[]; serie: SerieB3 | null } | null
  capital?: { cards: CardB3[]; serie: SerieB3 | null } | null
  indicadores?: { grupo: string; titulo: string; colunas: number; cards: CardB3[]; legenda: string | null }[]
}

/** Valor de um controle da Criação de Portfólio: o que a API devolve e recebe. */
export type ValorControleB3 = string | number | boolean

/** Um controle da aba 🚀 Criação de Portfólio (core/criacao_portfolio_b3.PARAMETROS). */
export interface ParametroCriacaoB3 {
  chave: string
  rotulo: string
  tipo: "opcao" | "numero" | "booleano"
  padrao: ValorControleB3
  ajuda: string | null
  grupo: string | null
  opcoes?: { valor: string; rotulo: string }[]
  min?: number | null
  max?: number | null
  passo?: number
  inteiro?: boolean
  deslizante?: boolean
  depende_de?: string
}

export interface PerfilMedidoB3 {
  nome: string
  resumo: string
  valores: Record<string, ValorControleB3>
  evidencias: string[]
  ressalva: string | null
}

/** Selo do perfil para os controles atuais e o quadro de aprovação que eles pedem. */
export interface EstadoCriacaoB3 {
  perfil: { ativo: string; selo: string; tom: Tom; alertas: string[]; personalizado: string | null }
  aprovacao: { legendas: string[]; detalhes: string[] }
}

export interface ComparacaoB3 {
  titulo: string
  nota: string
  colunas: { chave: string; rotulo: string; casas: number | null; ajuda: string | null }[]
  linhas: Record<string, CelulaB3>[]
}

/** Contrato de `/api/empresas-b3/criacao` (api/empresas_b3_criacao.py). */
export interface CriacaoSpecB3 extends EstadoCriacaoB3 {
  titulo: string
  metadados: { rotulo: string; valor: string }[]
  avisos: string[]
  detalhes: string[]
  vazio: string | null
  grupos: string[]
  parametros: ParametroCriacaoB3[]
  gate_quali: { chave: string; rotulo: string; ajuda: string; grupo: string; disponivel: boolean; aviso: string }
  /** A caixa do filtro nota + fatores da Líder (desligada por padrão) e a frase da medição gravada. */
  filtro_nf: { chave: string; rotulo: string; ajuda: string; grupo: string; medicao: string }
  perfis: PerfilMedidoB3[]
  valores: Record<string, ValorControleB3>
  /** As estratégias lado a lado (core/b3_veredito_estrategias.py); nulo sem medição gravada. */
  comparacao: ComparacaoB3 | null
  textos: {
    intro: string
    titulo_parametros: string
    legenda_parametros: string
    titulo_aprovacao: string
    rotulo_botao: string
    titulo_perfil: string
    ajuda_perfil: string
    rotulo_aplicar: string
    nota_streamlit: string
    nota_demora: string
    sem_execucao: string
    /** Seletor de estratégia, na ordem do Streamlit; a primeira é a padrão. */
    estrategias: { chave: string; rotulo: string }[]
    ajuda_estrategia: string
  }
}

/** Cartão da evidência gravada da rota de valor (core/b3_rota_valor.cartoes_evidencia). */
export interface CartaoRotaB3 { titulo: string; valor: string; delta: string | null; positivo: boolean | null; ajuda: string }
export type CelulaB3 = string | number | null

/** Seção "Carteira padrão: rota de valor", a mesma do Streamlit. */
/** Lista de até 20 empresas do estudo (core/b3_lista_estudo), com gravação própria. */
export interface ListaEstudoB3 {
  titulo: string
  legenda: string
  lista: string
  limites: string[]
  sem_volume: string | null
  tabela: RotaValorB3["tabela"]
  salvar: SalvarLiderB3 | null
}

export interface RotaValorB3 {
  estudo?: ListaEstudoB3 | null
  salvar?: SalvarLiderB3 | null
  painel?: import("./Paineis").PainelB3 | null
  titulo: string
  legenda: string
  avisos: string[]
  cartoes: CartaoRotaB3[]
  leitura: string | null
  ressalva: string | null
  renda: Record<string, CelulaB3>[]
  rodape: string | null
  previa: string | null
  safra: string | null
  vazio: string | null
  tabela: {
    colunas: { chave: string; rotulo: string; casas: number | null; ajuda: string | null }[]
    linhas: Record<string, CelulaB3>[]
  } | null
}

/** Seção "Carteira nota + fatores" (core/b3_nota_fatores_tela), a mesma do Streamlit. */
export interface NotaFatoresB3 {
  salvar?: SalvarLiderB3 | null
  titulo: string
  legenda: string
  avisos: string[]
  cartoes: CartaoRotaB3[]
  acumulado: { cartoes: CartaoRotaB3[] } | null
  previa: string | null
  safra: string | null
  vazio: string | null
  tabela: RotaValorB3["tabela"]
}

/** Contrato de `/api/empresas-b3/criacao/rodar`: nada é gravado. */
/** Topo da seção safra a safra para uma estratégia (api/empresas_b3_safras). */
export interface TopoSafrasB3 {
  medido: boolean
  aviso: string | null
  legenda: string
  cartoes: CartaoRotaB3[]
  tabela: RotaValorB3["tabela"]
  rodape: string[]
  detalhe: string | null
  com_grafico: boolean
  detalhe_peso: string | null
  aviso_peso: string | null
}

export interface GraficoSafrasB3 {
  rotulo_ano: string
  rotulo_acumulado: string
  barras: {
    medidas: boolean
    pontos: { safra: number; serie: string; valor: number }[]
    ordem: string[]
    cores: Record<string, string>
    legenda: string
  }
  acumulado: {
    pontos: { data: string; serie: string; valor: number }[]
    ordem: string[]
    cores: Record<string, string>
    legenda_linha: string
    cartoes: CartaoRotaB3[]
    legenda: string
  } | null
  avisos: string[]
}

/** Bloco 3, "🎯 O que esperar da safra vigente" (core/b3_safras_expectativa). */
export interface ExpectativaSafrasB3 {
  titulo: string
  cartoes: CartaoRotaB3[]
  legenda: string
  fonte: string
  leitura: string | null
  ic_medio: number | null
  detalhes: { codigo: string; texto: string }[]
}

/** Seção "🗂️ Desempenho safra a safra": os Blocos 1 e 3 do Streamlit. */
export interface SafrasB3 {
  titulo: string
  vazio: string | null
  aviso_base?: string | null
  topo_lider: TopoSafrasB3 | null
  topo_rota: TopoSafrasB3 | null
  grafico: GraficoSafrasB3 | null
  expectativa?: ExpectativaSafrasB3 | null
}

/** Seção "Empresas líderes para o próximo ano" (api/empresas_b3_criacao._lider). */
export interface SalvarLiderB3 {
  /** O id da carteira que a API guardou desta geração; o botão só reenvia este id. */
  execucao: string
  pode_salvar: boolean
  /** Por que o botão está desligado (carteira inviável ou limites relaxados). */
  motivo: string | null
  titulo: string
  legenda: string
  rotulo: string
  cartoes: CartaoRotaB3[]
}

export interface LiderB3 {
  painel?: import("./Paineis").PainelB3 | null
  titulo: string
  legenda: string
  ano: number
  avisos: string[]
  cartoes: {
    ticker: string; nome: string; logo?: string | null; setor: string | null; segmento: string | null; peso: number | null
    /** O peso antes do ajuste pela economia; igual a `peso` sem a camada macro. */
    peso_fundamental: number | null
    /** null quando a camada macro não rodou. */
    impacto_macro: number | null
    motivos: string[]
    /** O parecer da IA sobre o cartão; null quando o filtro por IA não rodou. */
    quali?: { classificacao: string; motivo: string } | null
  }[]
  /** A camada macro aplicada aos pesos (a mesma regra da tela antiga); null quando não rodou. */
  macro: {
    contexto: string; modo: string
    /** O expander da trajetória macro: textos e o id da carteira mostrada (rota /criacao/trajetoria). */
    trajetoria: { titulo: string; legenda: string; botao: string; execucao: string } | null
  } | null
  /** O filtro nota + fatores; null quando a caixa está desligada ou não havia a carteira nota + fatores. */
  filtro_nf: {
    medicao: string
    titulo: string | null
    sem_trocas: string | null
    /** `entra` null: o segmento ficou sem representante. */
    trocas: { sai: string; entra: string | null; segmento: string | null }[]
  } | null
  /** O filtro por IA (parecer qualitativo); null quando a geração rodou sem ele. */
  quali?: {
    titulo: string
    legenda: string
    aviso_nao_avaliados: string | null
    sem_veto: string | null
    vetados: { ticker: string; segmento: string | null; motivo: string }[]
    substituicoes: { sai: string; entra: string; segmento: string | null }[]
    titulo_ressalvas: string | null
    ressalvas: { ticker: string; motivo: string }[]
    nao_avaliados: string[]
  } | null
  /** Troca de classe da mesma empresa: um par de cartões (saiu, entrou) por troca. */
  liquidez: { titulo: string; legenda: string; cartoes: CartaoRotaB3[]; rodape: string } | null
  /** null quando a diversificação por correlação está desligada. */
  correlacao: {
    titulo: string
    legenda: string | null
    /** Por que a diversificação não foi aplicada (então o resto vem vazio). */
    aviso: string | null
    cartoes: CartaoRotaB3[]
    detalhes: string[]
    trocas: string[]
    sem_trocas: string | null
    pares: { titulo: string; legenda: string; linhas: string[] } | null
  } | null
  vazio: string | null
  /** O botão 💾 Salvar portfólio padrão; null sem carteira. */
  salvar: SalvarLiderB3 | null
}

export interface ResultadoCriacaoB3 {
  avisos: string[]
  detalhes: string[]
  erro: string | null
  vazio: string | null
  n_segmentos: number
  rota_valor: RotaValorB3 | null
  nota_fatores: NotaFatoresB3 | null
  lider?: LiderB3 | null
  safras?: SafrasB3 | null
  execucao: string
  gerado_em: string
}

// ── Avaliação de Portfólio (etapa 6d1): carteira salva, portão e macro, só leitura ──

export interface CardCarteiraB3 { rotulo: string; valor: string; sub: string; mod: "pos" | "neg" | "neu" }
export interface CardMacroB3 { rotulo: string; valor: string; delta: string; cor: boolean | null }
export interface ItemAvaliacaoB3 { ticker: string; nome: string; setor: string; segmento: string; peso: string; logo: string | null }
export interface LinhaPortaoB3 { tipo: string; texto: string }
export interface PortaoSalvoB3 { titulo: string; aberto: boolean; nota: string | null; legenda: string | null; linhas: LinhaPortaoB3[] }

/** Contrato de `/api/empresas-b3/avaliacao` (api/empresas_b3_avaliacao.py). */
export interface AvaliacaoB3 {
  titulo: string
  intro: string
  estado: "ok" | "sem_carteira" | "defasada" | "falha"
  mensagem: string | null
  nota: string
  avisos: string[]
  detalhes: string[]
  carteira: { nome: string; cards: CardCarteiraB3[]; itens: ItemAvaliacaoB3[] } | null
  portao: PortaoSalvoB3 | null
  macro: { ano: number; titulo: string; cards: CardMacroB3[] } | null
}

// ── Avaliação de Portfólio: 🚀 Executar Análise LLM (api/empresas_b3_analise_llm.py) ──

/** Bloco de texto do relatório; `titulo` nulo quando o texto vem sem rótulo. */
export interface SecaoAnaliseB3 { titulo: string | null; texto: string }
export interface CardAlocacaoB3 {
  ticker: string; nome: string; peso: string; delta: string; delta_tom: "pos" | "neg" | "neu"
  forca: string; perspectiva: string; logo: string | null
}
export interface ConsolidadoAnaliseB3 {
  kpis: CardCarteiraB3[]
  resumo: SecaoAnaliseB3[]
  fortes: string[]
  fracos: string[]
  estrategico: SecaoAnaliseB3[]
  riscos: { titulo: string; texto: string; expostos: string; monitorar: string }[]
  catalisadores: { titulo: string; texto: string; expostos: string }[]
  adequacao: string | null
}
export interface EmpresaAnaliseB3 {
  ticker: string
  cabecalho: string
  veto: string | null
  ressalva: string | null
  /** Só a análise americana: patrimônio ou EBITDA que travam os múltiplos. */
  balanco_quebrado?: string | null
  sintese: string | null
  kpis_dossie: CardCarteiraB3[]
  secoes: SecaoAnaliseB3[]
  flags: { titulo: string; icone: string; itens: string[] }[]
  riscos: { titulo: string; texto: string; monitorar: string }[]
  sensibilidade: string[]
  catalisadores: { titulo: string; texto: string; gatilho: string }[]
  monitoramento: string | null
  cenarios: { cenario: string; probabilidade: string; impacto: string; fundamentacao: string }[]
  score_detalhado: { criterio: string; nota: string; peso: string; justificativa: string; evidencia: string }[]
  adequacao: string | null
  alerta: string | null
  conclusao: { linhas: { rotulo: string; texto: string }[]; tese: string | null } | null
  metricas: CardCarteiraB3[]
}
/** Contrato de POST `/api/chat/portfolio-b3/analise`. */
export interface AnaliseLlmB3 {
  avisos: string[]
  detalhes: string[]
  falha: string | null
  consolidado: ConsolidadoAnaliseB3 | null
  alocacao: { nota: string; cards: CardAlocacaoB3[] } | null
  empresas: EmpresaAnaliseB3[]
  conclusao: string | null
}

/** Aba 📒 Carteira 20: tudo pronto na API, a tela só exibe. Títulos de seção são (título, ícone, subtítulo). */
export type TituloSecaoC20 = [string, string, string]
export interface CardTopoC20 { rotulo: string; valor: string; delta: string | null; ajuda: string | null }
export interface MetricaC20 { rotulo: string; valor: string; tom: "pos" | "neg" | "nd" | "" }
export interface CardAtivoC20 { ticker: string; nome: string; setor: string; rank: number; logo: string | null; metricas: MetricaC20[] }
export interface CardDesempenhoC20 { chave: string; rotulo: string; valor: string; delta: string | null; positivo: boolean | null; ajuda: string | null }
export interface SerieC20 { chave: string; rotulo: string; cor: string; largura: number; traco: "solid" | "dot" | "dash"; valores: (number | null)[] }
export interface GraficoC20 { datas: string[]; marcadores: boolean; series: SerieC20[] }
export type CelulaC20 = string | number | null
export interface TabelaC20 { colunas: string[]; linhas: CelulaC20[][] }
export interface CurvaMedicaoC20 { chave: string; rotulo: string; nominal: TabelaC20; real: TabelaC20; legenda: string }
export interface Carteira20B3 {
  estado: "ok" | "sem_registro"
  titulo: TituloSecaoC20
  titulos: { carteira: TituloSecaoC20; desempenho: TituloSecaoC20; medicao: string; expectativa: TituloSecaoC20; historico: TituloSecaoC20 }
  mensagem: string | null
  avisos: string[]
  cadeia?: { integra: boolean; erros: string[]; texto: string }
  cards?: CardTopoC20[]
  carteira?: { cards: CardAtivoC20[]; legenda: string; correcoes: string | null } | null
  sem_revisao?: string
  desempenho?: {
    periodo_curto: string; estado: string; alerta: string | null; vazio: string | null
    cards: CardDesempenhoC20[]; grafico: GraficoC20 | null; legenda: string | null; avisos: string[]
  }
  medicao?: {
    estado: string; alerta: string | null; vazio: string | null; regras: string[]
    curvas: CurvaMedicaoC20[] | null; ajuda_curva: string; rotulo_real: string; ipca_pendente: string | null
    posicoes: (TabelaC20 & { titulo: string }) | null; avisos: string[]
  }
  expectativa?: {
    resumo: string; nota_rank_ic: string; contra_o_indice: string | null; criterio: string[]
    tabela: TabelaC20; ajuda_rank_ic: string
  } | null
  historico?: TabelaC20 & { legenda: string }
}
