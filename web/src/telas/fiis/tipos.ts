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

// ---- 💼 Carteira-modelo ----

export interface CarteiraSpec {
  estudo: { metodo_nome: string; subtitulo: string }
  /** Método e limites da carteira: só no "Detalhe técnico", recolhido. */
  detalhes: string[]
  limites: Record<string, [number, number]>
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

export interface FalhaMontagem { titulo: string; texto: string }

export interface CompraAporte {
  ticker: string
  valor: number
  posicao_atual: number
  preco_da_posicao: string
  peso_atual: number
  peso_depois: number
  peso_alvo: number
}

/** Um fundo da carteira de até 10 fundos: a regra da divisão 30/20/40/10. */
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
/** Resposta de /api/fiis/carteira/estudo/montar. */
export interface MontagemEstudo {
  falha: FalhaMontagem | null
  detalhes: string[]
  avisos: string[]
  nota_salvar: string
  gravacao: GravacaoFii | null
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

/** Card pronto da API: rótulo, valor, linha de apoio e as cores do Streamlit. */
export interface CardIntegrada {
  label: string
  value: string
  sub: string | null
  sub_color: string
  accent: string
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
