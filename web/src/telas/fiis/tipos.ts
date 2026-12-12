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
