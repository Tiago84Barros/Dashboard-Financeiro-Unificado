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
  nota_relatorio: string
  rotulos: { pvp: string; vpa: string; proventos: string; composicao: string; por_regiao: string }
}
