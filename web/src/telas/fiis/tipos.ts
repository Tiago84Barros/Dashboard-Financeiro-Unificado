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
/** Uma razão do fundo. `posicao` e `marca` vão de 0 a 1 numa trilha; sem `posicao`, é só texto. */
export interface RazaoFundo {
  chave: string
  rotulo: string
  valor: string
  texto: string
  posicao: number | null
  marca: number | null
  marca_rotulo: string | null
}
export interface FundoExplicado {
  posicao: number
  ticker: string
  nome: string | null
  tipo_rotulo: string
  resumo: string
  razoes: RazaoFundo[]
}
/** Por que cada fundo entrou, pronto para desenhar (core/fii_lista_explicacao.py). */
export interface ExplicacaoFii {
  caminho: { titulo: string; texto: string; restam: number; sairam: number }[]
  mapa: { ticker: string; nome: string | null; dy_12m: number; pvp: number; tipo_rotulo: string; escolhido: boolean }[]
  fundos: FundoExplicado[]
  tipos: { tipo: string; rotulo: string; texto: string; fundos: number; tickers: string[] }[]
  quase: { ticker: string; nome: string | null; dy_12m: number; pvp: number; tipo_rotulo: string; motivo: string; texto: string }[]
  como_ler_o_mapa: string
  peneira_rigorosa: string
  dividendo_comum: number | null
  dividendo_limite: number | null
  preco_limite: number
}
/** Resposta de /api/fiis/carteira/estudo/montar. */
export interface MontagemEstudo {
  falha: FalhaMontagem | null
  detalhes: string[]
  avisos: string[]
  nota_salvar: string
  gravacao: GravacaoFii | null
  resultado: { carteira: FundoEstudo[]; pesos: Record<string, number>; explicacao?: ExplicacaoFii } | null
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
