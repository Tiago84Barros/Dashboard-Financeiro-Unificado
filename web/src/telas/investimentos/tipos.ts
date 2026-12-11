import type { Tom } from "@/types"

// Espelha api/investimentos_payload.py. Só números e textos crus: sem regra financeira no front.
export type FormatoKpi = "moeda" | "moeda_sinal" | "percentual" | "inteiro" | "cambio" | "milhares" | "pct_aa"
export interface KpiInvest { id: string; titulo: string; valor: number | null; formato: FormatoKpi; detalhe: string; tom: Tom }
export interface Selo { rotulo: string; tom: Tom | null }
export interface AbaInvest { id: string; rotulo: string; disponivel: boolean }
export interface BaseInvest {
  meta: { referencia: string | null; cotacoes: string; fonte_rotulo: string; fonte_tom: Tom }
  selos: Selo[]; abas: AbaInvest[]; avisos: string[]
}
export interface ItemEstado { tipo: "positivo" | "info" | "alerta" | "negativo"; titulo: string; texto: string }
export interface PontoSnapshot { rotulo: string; mercado: number; investido: number | null; proventos: number | null }
export interface PontoFluxo { rotulo: string; valor: number }
export type Evolucao =
  | { tipo: "snapshots"; nota: string; serie: PontoSnapshot[] }
  | { tipo: "fluxo"; nota: string; serie: PontoFluxo[] }
  | { tipo: "vazio"; nota: string; serie: [] }
export interface Acao { tag: string; titulo: string; texto: string; tom: Tom }
export interface DashboardInvest {
  kpis: KpiInvest[]
  estado: { itens: ItemEstado[]; aviso: string | null }
  evolucao: Evolucao
  radar: { eixos: { rotulo: string; nota: number }[]; legenda: string }
  acoes: Acao[]
  distribuicao: { nome: string; valor: number; cor: string | null }[]
  avisos: string[]
}

// ── Etapa 4b ──
export interface MacroInvest { titulo: string; subtitulo: string; kpis: KpiInvest[]; fontes: string; avisos: string[] }
export interface FatorDep { fator: string; exposicao: number; faixa: string; tom: Tom; texto: string }
export interface LinhaAtivoMacro {
  ticker: string | null; ativo: string; rotulo: string; classe: string | null
  peso: number; sensibilidade: number; contribuicao: number; tom: Tom
}
export interface AtivosMacro {
  titulo: string; subtitulo: string; fatores: string[]; fator_padrao: string
  por_fator: Record<string, { total: number; explicacao: string; linhas: LinhaAtivoMacro[] }>
  nota: string; ajuda: { peso: string; sensibilidade: string; contribuicao: string }
}
export interface DependenciasInvest {
  titulo: string; subtitulo: string
  fatores: FatorDep[]; soma: number; explicacao: string | null; alerta: string | null
  leitura: FatorDep[]; legenda_faixas: { rotulo: string; tom: Tom }[]
  como_calcula: string | null; dica_grafico: string; vazio: string | null
  ativos: AtivosMacro | null; avisos: string[]
}

// ── Etapa 4c ──
export interface ParCorrelacao { par: string; correlacao: number; observacoes: number | null; intervalo: string; leitura: string }
export interface GrupoCorrelacao { id: string; rotulo: string; pares: ParCorrelacao[] }
export interface CorrelacaoDados {
  icone: string; titulo: string; subtitulo: string
  matriz: { ativos: string[]; valores: (number | null)[][] } | null
  escala: { claro: [number, string][]; escuro: [number, string][] }
  kpis: Omit<KpiInvest, "formato">[]; detalhe_ic: string | null
  relacoes: string; grupos: GrupoCorrelacao[]
  ajuda_intervalo: string; legenda_intervalo: string; legenda_janela: string | null; metodologia: string | null
  avisos: string[]; vazio: string | null; indisponivel: string | null
}

// ── Etapa 4d ──
export interface AvisoHist { codigo: string; texto: string; legenda: string | null }
export interface ParcelaGanho { id: string; titulo: string; valor: number | null; detalhe: string; tom: Tom }
export interface PosicaoAnterior {
  titulo: string; explicacao: string
  pendentes: { ativo: string; quantidade: number; valor: number; primeira_venda: string | null }[]
  nota_pendentes: string
  declarados: { ativo: string; quantidade: number; custo_total: number; nota: string | null }[]
}
export interface EvolucaoHist {
  vazio: string | null
  cartoes: KpiInvest[]
  parcelas: { parcelas: ParcelaGanho[]; legenda: string; metodologia: { texto: string; codigo: string } } | null
  periodos: Record<string, PontoSnapshot[]>
  procedencia: { texto: string; codigo: string } | null
  legenda_crescimento: string
  avisos: AvisoHist[]
  posicao_anterior: PosicaoAnterior | null
}
export interface ResumoProventos {
  serie: { rotulo: string; total: number }[]
  media: number | null; rotulo_media: string | null
  total: number; resumo: string; legenda_media: string
}
export interface BasePorAtivo {
  vazio: string | null; ordem: string[]; cores: Record<string, string>; anos: number[]
  situacoes: string[]; carteira_indisponivel: boolean; opcoes: Record<string, string[]>
}
export interface HistoricoInvest {
  evolucao: EvolucaoHist
  proventos: { mensal: ResumoProventos | null; anual: ResumoProventos | null; vazio: string }
  por_ativo_base: BasePorAtivo
  avisos: string[]
}
export interface FiltrosProventosAtivo { situacao: string; periodo: string; agrup: string; ativos: string[] | null }
export interface ProventosAtivo {
  situacao: string; periodo: string; agrup: string; ativos: string[]
  aviso: AvisoHist | null; vazio: string | null
  periodos: string[]
  series: { ticker: string; cor: string; valores: number[] }[]
  ranking: { ativo: string; total: number; pct: number; media: number; pagos: string }[]
  rotulo_media: string; legenda: string; avisos: string[]
}

// ── Etapa 4d2 (api/investimentos_payload.py::montar_risco e montar_atribuicao) ──
/** Bloco fora do ar: a API manda o texto do Streamlit e os avisos da causa. */
export interface BlocoIndisponivel { disponivel: false; texto: string; avisos: string[] }

export interface CartaoRisco { id: string; titulo: string; valor: string; detalhe: string; tom: Tom }
/** Frações: TWR acumulado e queda desde o pico (≤ 0). `data` em ISO (AAAA-MM-DD). */
export interface PontoRisco { data: string; twr: number; queda: number }
export interface RiscoDisponivel {
  disponivel: true
  cartoes: CartaoRisco[]; legenda: string
  alerta: { texto: string; tom: Tom }
  explicacoes: { titulo: string; texto: string }[]
  serie: PontoRisco[]
  avisos: string[]; detalhes: string[]
}
export type RiscoInvest = RiscoDisponivel | BlocoIndisponivel

/** Linha da tabela por classe, já formatada. O acumulado só traz classe e os efeitos; o mês traz as dez colunas. */
export interface LinhaAtribuicao {
  classe: string
  peso_real?: string; meta?: string; retorno?: string; referencia?: string; medido?: string
  alocacao: string; selecao: string; interacao: string; total: string
}
export type MesAtribuicao =
  | { rotulo: string; completo: true; titulo: string; linhas: LinhaAtribuicao[]; notas: string[] }
  | { rotulo: string; completo: false; texto: string }
/** Efeitos do mês em fração. */
export interface BarraAtribuicao { mes: string; alocacao: number; selecao: number; interacao: number; excesso: number }
export interface AtribuicaoDisponivel {
  disponivel: true
  legenda: string
  efeitos: { nome: string; texto: string }[]
  /** null sem mês completo; aí `info` traz o texto e `grafico`/`acumulado` vêm vazios. */
  resumo: string | null
  info: string | null
  grafico: BarraAtribuicao[]
  acumulado: LinhaAtribuicao[]
  meses: MesAtribuicao[]
  avisos: string[]; detalhes: string[]
}
export type AtribuicaoInvest = AtribuicaoDisponivel | BlocoIndisponivel
