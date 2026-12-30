import type { ArquivoJson } from "@/kit/BaixarJson"
import type { EscalasMapa } from "@/lib/escala"
import type { Tom } from "@/types"

/** Payload de GET /api/fiis/disponiveis (api/fiis_payload.py::montar_disponiveis). */

export interface MetadadoFii { rotulo: string; valor: string }

/** Card de um FII como `core.fii_tela.card_disponivel`: os números já vêm formatados. */
export interface CardFii {
  ticker: string
  nome: string
  categoria: string
  score: string
  faixa: "alto" | "medio" | "baixo"
  dy: string
  pvp: string
  liquidez: string
  logo: string
}

/** Uma categoria: `total` conta a categoria inteira, `cards` só os visíveis. */
export interface GrupoFii { titulo: string; total: number; cards: CardFii[] }

export interface DisponiveisFii {
  titulo: string
  subtitulo: string
  nota: string
  metadados: MetadadoFii[]
  legenda: string
  avisos: string[]
  detalhes: string[]
  vazio: string | null
  aprovado: string | null
  filtros: { categorias: string[]; tipos: string[] }
  contagem: string | null
  total: number
  mostradas: number
  restantes: number
  limite: number
  pagina: number
  grupos: GrupoFii[]
  rodape: string | null
  aviso_escala: string
}

/** Payload de GET /api/fiis/busca (api/fiis_payload.py::montar_busca). */

export interface OpcaoFii { valor: string; rotulo: string }

/** KPI como `core.fii_tela.kpis_busca`: rótulo, valor e sub já vêm formatados. */
export interface KpiBusca { id: string; rotulo: string; valor: string; sub: string | null }

export interface PontoSerie { data: string; valor: number }

export interface HistoricoFii {
  vazio: string | null
  pvp: PontoSerie[]
  vpa: PontoSerie[]
  /** Texto no lugar do gráfico de P/VP quando a série não veio. */
  pvp_indisponivel: string | null
}

export interface LinhaImovel {
  id: number
  imovel: string
  area: string
  vacancia: string
  cidade: string
  uf: string
  regiao: string
  segmento: string
  receita: string
  fonte: string
}

export interface ImoveisFii {
  detem: boolean
  /** Papel/FoF: o aviso de que o fundo não detém imóveis diretamente. */
  texto: string | null
  /** `n` é "—" quando a leitura dos imóveis falhou e a ficha não traz o número. */
  resumo: { n: number | string; regioes: number | string; area: string } | null
  linhas: LinhaImovel[]
  por_regiao: { regiao: string; n: number }[]
}

export interface BuscaFii {
  titulo: string
  subtitulo: string
  nota: string
  legenda: string
  avisos: string[]
  detalhes: string[]
  vazio: string | null
  opcoes: OpcaoFii[]
  ticker: string | null
  cabecalho: string | null
  tags: string | null
  kpis: KpiBusca[]
  historico: HistoricoFii | null
  proventos: PontoSerie[]
  composicao: { classe: string; valor: number }[]
  imoveis: ImoveisFii | null
  rotulos: { pvp: string; vpa: string; proventos: string; composicao: string; por_regiao: string }
}

// ---- 💼 Carteira-modelo, modo "Diversificada por liquidez" (7c1). Só leitura. ----

export interface TetoCarteira { campo: string; rotulo: string }

export interface CarteiraSpec {
  nota: string
  nota_integrada: string
  modos: string[]
  modo_padrao: string
  metodo_nome: string
  texto_metodo: string
  o_que_nao_faz: string
  /** O modo "Lista do estudo (10 fundos)": uma regra só, sem critério para ajustar. */
  estudo: { metodo_nome: string; subtitulo: string; texto_metodo: string; limites: string[] }
  /** Padrões dos controles; tetos em % inteiro, liquidez em R$ milhões por dia. */
  padrao: Record<string, number>
  tetos: TetoCarteira[]
  limites: Record<string, [number, number]>
}

export interface FundoCarteira {
  posicao: number
  ticker: string
  nome: string | null
  tipo: string | null
  segmento: string | null
  administrador: string | null
  /** R$ por dia. */
  liquidez: number
  origem_liquidez: string | null
  /** Fração (0,05 = 5%). */
  peso: number
}

export interface ControleCarteira {
  chave: string
  rotulo: string
  teto: number | null
  situacao: string
  cobertura: number | null
  cobertura_carteira?: number | null
  motivo?: string | null
}

export interface PuladoPorTeto { ticker: string; motivo: string; liquidez: number }
export interface ExcluidoCarteira { ticker: string; motivo: string }

export interface ResultadoLiquidez {
  status: "completa" | "incompleta" | "inviavel"
  medida: string
  medida_rotulo: string
  carteira: FundoCarteira[]
  pesos: Record<string, number>
  controles: ControleCarteira[]
  pulados_por_teto: PuladoPorTeto[]
  excluidos: ExcluidoCarteira[]
  n_elegiveis: number
  n_universo: number
}

export interface TextosLiquidez {
  cabecalho: string
  aviso_medida: string | null
  status: string
  rotulo_status: string
  texto_status: string | null
  lista_status: string[]
  outros_avisos: string[]
  rodape_status?: string
  revisao: string | null
  proxima_revisao?: string
  sem_dados: string | null
}

/** O bloco `gravacao` da montagem: o id da carteira guardada para o botão 💾 Salvar
 *  carteira-modelo, os motivos de publicação e o resumo da carteira hoje salva. */
export interface GravacaoFii {
  execucao: string
  motivos: string[]
  textos: {
    titulo: string; texto: string;
    ciente: string; botao: string; ajuda_ciente: string
  }
}

export interface MontagemLiquidez {
  falha: { titulo: string; texto: string } | null
  detalhes: string[]
  avisos: string[]
  resultado: ResultadoLiquidez | null
  textos: TextosLiquidez | null
  nota_salvar: string
  gravacao: GravacaoFii | null
  data_formacao?: string
  snapshot_as_of?: string
}

export interface CompraAporte {
  ticker: string
  valor: number
  posicao_atual: number
  preco_da_posicao: string
  peso_atual: number
  peso_depois: number
  peso_alvo: number
}

/** Um fundo da "Lista do estudo (10 fundos)": a regra da divisão 30/20/40/10. */
export interface FundoEstudo {
  posicao: number
  ticker: string
  nome: string | null
  tipo: string
  segmento: string | null
  dy_12m: number
  pvp: number
  meses_com_renda: number
  peso: number
}
/** Resposta de /api/fiis/carteira/estudo/montar: o envelope é o mesmo da liquidez. */
export interface MontagemEstudo {
  falha: MontagemLiquidez["falha"]
  detalhes: string[]
  avisos: MontagemLiquidez["avisos"]
  nota_salvar: string
  gravacao: MontagemLiquidez["gravacao"]
  resultado: { carteira: FundoEstudo[]; pesos: Record<string, number> } | null
  textos: { cabecalho: string; status: string; rotulo_status: string; texto_status: string | null
            lista_status: string[]; revisao: string | null } | null
}

export interface AporteLiquidez {
  motivo: string | null
  avisos: string[]
  aviso_cotacao: string | null
  compras: CompraAporte[]
  mantidos_fora: string | null
}

// ---- Carteira-modelo, modo "Seleção integrada" (etapa 7c2) ----

export interface CampoIntegrada {
  chave: string
  rotulo: string
  min: number
  max: number
  passo: number
  padrao: number
  inteiro?: boolean
  ajuda?: string | null
}

export interface OpcaoIntegrada { chave: string; rotulo: string }

export interface SpecIntegrada {
  carteira: CampoIntegrada[]
  pvp: OpcaoIntegrada
  patrimoniais_titulo: string
  patrimoniais: OpcaoIntegrada[]
  patrimoniais_legenda: string
  incerteza: CampoIntegrada
  macro: CampoIntegrada[]
  macro_texto: { aviso: string | null; legenda: string; detalhe: string }
  titulo_carteira: string
  titulo_macro: string
  macro_modo_rotulo: string
  macro_modos: { valor: string; rotulo: string }[]
  macro_modo_padrao: string
  macro_modo_ajuda: string
  nota_fora_da_web: string
  nota_demora: string
}

/** Card pronto da API: rótulo, valor, linha de apoio e as cores do Streamlit. */
export interface CardIntegrada {
  label: string
  value: string
  sub: string | null
  sub_color: string
  accent: string
}

export type RegistroIntegrada = Record<string, string | number | null>

export interface ColunaIntegrada { chave: string; formato: string | null; ajuda: string | null }

export interface KpiRevisao { id: string; rotulo: string; valor: string; detalhe: string; tom: Tom }

export interface CardRevisao {
  ticker: string
  /** Endereço do logo; sem ele (ou com ele quebrado) fica a inicial do ticker. */
  logo?: string | null
  categoria: string
  peso: string
  score: string
  score_valor: number | null
  tom: Tom
  situacao: string | null
  aprovado: boolean
  grupo: string | null
}

export interface RevisaoIntegrada {
  titulo: string
  legenda: string
  kpis: KpiRevisao[]
  alocado: number
  livre: number
  cards: CardRevisao[]
  tabela: RegistroIntegrada[]
  sem_ativo: string | null
  metas_titulo: string
  metas: RegistroIntegrada[]
  motivos: string[]
  /** "Baixar composição para revisão": nome e conteúdo montados pela API. */
  exportacao: ArquivoJson
}

export interface ExplicacaoIntegrada {
  ticker: string
  posicao: string
  meta: string
  cor: string
  aberto: boolean
  fatos: string[]
  fortes: string[]
  operacao: string[]
  estrutura: string[]
  mercado: string[]
  papel: string
  ressalvas: string[]
  evidencia: string
}

export interface MontagemIntegrada {
  falha: { titulo: string; texto: string } | null
  erro: string | null
  avisos: string[]
  detalhes: string[]
  cedida: { titulo: string; texto: string } | null
  exclusao: { titulo: string; aberto: boolean; so_ausencia: string | null; linhas: RegistroIntegrada[] } | null
  aviso_estritos: string | null
  portao: {
    titulo: string; aberto: boolean; legenda: string
    linhas: { tipo: string; texto: string; detalhe?: string }[]
  } | null
  factibilidade: {
    titulo: string; subtitulo: string; info: string
    legenda_categorias: string; categorias: RegistroIntegrada[]
    legenda_controles: string; controles: RegistroIntegrada[]
    notas: string[]
  } | null
  revisao: RevisaoIntegrada | null
  concentracao: { titulo: string; texto: string } | null
  alocacao: CardIntegrada[] | null
  gate: CardIntegrada[] | null
  kpis: CardIntegrada[] | null
  publicavel: { ok: boolean; texto: string } | null
  macro: { legenda: string | null; info: string | null } | null
  tabela: { colunas: ColunaIntegrada[]; linhas: RegistroIntegrada[] } | null
  nota_parcial: string | null
  cenarios: { titulo: string; texto: string; itens: { nome: string; impacto: number }[] } | null
  composicao: { titulo: string; linhas: { tipo: string; valor: number; texto: string }[] } | null
  criterio: { titulo_secao: string; titulo: string; texto: string } | null
  explicacoes: ExplicacaoIntegrada[] | null
  nota_fora_da_web: string
  /** A seleção montada (`fii_port` no Streamlit): a aba 📈 Retrospectiva a devolve à API. */
  selecao: { ticker: string; peso: number }[] | null
  /** Chave da conversa do chat sobre a seleção mostrada; o chat a reenvia ao servidor. */
  conversa: string | null
  gravacao: GravacaoFii | null
  /** "Correlação entre os FIIs selecionados" (`_render_portfolio_correlation`). */
  correlacao: CorrelacaoIntegrada | null
  /** "Retrospectiva da seleção vs. mercado" e "Risco × número de fundos". */
  diagnosticos: DiagnosticosIntegrada | null
}

/** Diagnósticos do histórico da seleção (`_render_portfolio_history_diagnostics`). */
export interface DiagnosticosIntegrada {
  /** Null quando a seleção não tem 6 meses em comum: a tela não mostra os cartões. */
  retrospectiva: { titulo: string; cards: CardIntegrada[] } | null
  curva: {
    titulo: string
    /** Lacuna quando não há dois pontos na janela comum. */
    vazio: string | null
    eixo_x: string
    eixo_y: string
    /** Volatilidade anual em %, por número de fundos. */
    pontos: { n: number; vol: number }[]
    referencia: { valor: number; rotulo: string } | null
  }
}

/** O mapa de correlação da seleção. `vazio` traz a lacuna quando não há dois fundos com 12 meses. */
export interface CorrelacaoIntegrada {
  titulo: string
  escala: EscalasMapa
  vazio: string | null
  ativos: string[]
  valores: (number | null)[][]
  legenda: string | null
  detalhe: string | null
}

/** Texto de detalhe técnico com o código da lacuna que o Streamlit registra ao mostrá-lo. */
export interface DetalheRetro { texto: string; codigo: string }

/** Aba 📈 Retrospectiva: a validação point-in-time da metodologia (`GET /api/fiis/retrospectiva`). */
export interface ValidacaoFii {
  titulo: string
  cards: CardIntegrada[]
  saida_de_campo: DetalheRetro | null
  liquido: {
    pre_liquido: DetalheRetro | null
    titulo: string | null
    cards: CardIntegrada[]
    legenda: string | null
    premissas: DetalheRetro | null
  } | null
  coortes: {
    cabecalho: string
    coortes: { titulo: string; cards: CardIntegrada[]; vazio: string | null }[]
    detalhe: DetalheRetro | null
    sensibilidade: DetalheRetro | null
  }[]
  bloqueada: boolean
  bloqueada_texto: string | null
  bloqueios: DetalheRetro | null
  gates_atendidos: string | null
  alerta: { tipo: "error" | "warning"; texto: string } | null
  retrospectiva: { titulo: string; sem_carteira: string }
}

/** Retrospectiva buy-and-hold da seleção (`GET /api/fiis/retrospectiva/selecao`). */
export interface RetrospectivaFii {
  titulo: string
  legenda: string
  detalhes: DetalheRetro[]
  bench_nome: string
  sem_serie: string | null
  avisos: string[]
  kpis: CardIntegrada[]
  serie: { data: string; carteira: number; bench: number | null }[]
  legenda_grafico: string | null
}
