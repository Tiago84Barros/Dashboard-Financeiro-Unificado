// Espelha api/controle_financeiro_payload.py. Números crus e datas ISO; a
// formatação pt-BR é só do front (lib/format.ts). Sem regra financeira aqui.
import type { Tom } from "@/types"

export interface OpcaoMes { ano: number; mes: number; rotulo: string }
export interface Secao { id: string; rotulo: string; disponivel: boolean }

export interface Base {
  opcoes_mes: OpcaoMes[]
  mes_padrao: { ano: number; mes: number }
  secoes: Secao[]
  avisos: string[]
}

/** `neutro` existe só no tom do lançamento (transferência); fora do tipo global `Tom`. */
export type TomLancamento = Tom | "neutro"

export interface Lancamento {
  id: number | string
  data: string | null
  descricao: string
  categoria: string
  tipo: string
  tom: TomLancamento
  valor: number | null
  conta: string
  /** O editor parte do id, porque nomes de categoria se repetem. */
  categoria_id?: string | null
  conta_id?: string | null
}

/** Linha da lista do Dashboard: vem de qualquer origem; só a da conta do cartão não se edita ali. */
export interface LancamentoPainel extends Lancamento {
  origem: string
  editavel: boolean
}

export interface Dashboard {
  meta: { fonte_rotulo: string; fonte_tom: Tom; aviso_periodo: string | null }
  kpis: {
    renda: { valor: number | null; descricao: string }
    despesas: { valor: number | null; descricao: string }
    saldo: { valor: number | null; status: string | null; tom: Tom; descricao: string }
    comprometido: { valor: number | null; tom: Tom; descricao: string }
  }
  categorias: {
    mostrar_pct_renda: boolean
    itens: { nome: string; gasto: number; pct_renda: number | null }[]
  }
  historico_12m: { ano: number; mes: number; rotulo: string; receitas: number | null; despesas: number | null; investimentos: number | null }[]
  lancamentos: { linhas: LancamentoPainel[]; total: number; limite: number }
  avisos: string[]
}

export interface ItemCategoriaAno { nome: string; gasto: number; pct_total: number | null }

export interface AnoComparativo {
  ano: number
  receitas: number | null
  investimentos: number | null
  despesas: number | null
}

export interface MesCartao { mes: number; rotulo: string; total: number }
export interface AnoPatrimonio { ano: number; investido: number; acumulado: number }

/** Status do saldo de caixa; `null` quando o aporte do mês é desconhecido. */
export type StatusSaldo = "deficit" | "aportes_excedem_sobra" | "superavit" | "equilibrio"

export interface Serie12Meses {
  meses: { ano: number; mes: number; rotulo: string; valor: number | null }[]
  /** Média dos meses com valor (mês sem dado fica fora). */
  media: number | null
  /** true quando a leitura do histórico falhou. */
  indisponivel: boolean
  descricao: string
}

export interface Analises {
  meta: { fonte_rotulo: string; fonte_tom: Tom }
  kpis: {
    poupanca: { valor: number | null; tom: Tom; descricao: string }
    despesa_dia: { valor: number; descricao: string }
    maior_categoria: { nome: string | null; valor: number | null; descricao: string; tom: Tom }
    saldo: { valor: number; status: StatusSaldo | null; tom: Tom; descricao: string }
  }
  categorias_ano: {
    ano: number
    anos_disponiveis: number[]
    /** true só quando a leitura deste bloco falhou (vazio + indisponivel != "sem despesas"). */
    indisponivel: boolean
    itens: ItemCategoriaAno[]
    grafico: { nome: string; gasto: number }[]
  }
  comparativo: { anos: AnoComparativo[]; aviso: string | null }
  cartao: {
    ano: number
    anos_disponiveis: number[]
    /** true só quando a leitura do ano exibido falhou. */
    indisponivel: boolean
    meses: MesCartao[]
    /** Média simples dos meses mostrados (meses zerados entram); `null` sem mês. */
    media: number | null
  }
  /** Entradas do mês, sem investimentos, nos últimos 12 meses. */
  renda_12m: Serie12Meses
  /** Despesas do mês, sem compras no cartão de crédito nem aportes, nos últimos 12 meses. */
  despesa_12m: Serie12Meses
  /** Dinheiro enviado para investimentos no mês, sem descontar resgates, nos últimos 12 meses. */
  investimentos_12m: Serie12Meses
  /** Despesa do mês dividida pela base de dias do KPI, nos últimos 12 meses. */
  despesa_dia_12m: Serie12Meses
  patrimonio: AnoPatrimonio[]
  avisos: string[]
}

export type TipoConsulta = "Todos" | "Receitas" | "Despesas" | "Investimentos"

export interface Tabelas {
  /** O que a API aplicou de fato (`null` = Todos): valor fora das opções já vem normalizado. */
  filtros: {
    tipo: TipoConsulta
    categoria: string
    ano: number | null
    mes: number | null
    dia: number | null
    texto: string
    incluir_fatura: boolean
  }
  opcoes: { categorias: string[]; anos: number[]; dias: number[] }
  kpis: {
    total_filtrado: { valor: number; quantidade: number }
    entradas: number
    saidas: number
    investimentos: number
  }
  /** No máximo `limite` linhas; `total` é a contagem do tipo antes do corte. */
  linhas: Lancamento[]
  total: number
  limite: number
  /** Procedência dos lançamentos: dado de demonstração vem rotulado, nunca como real. */
  meta: { fonte_rotulo: string; fonte_tom: Tom }
  avisos: string[]
}

export interface ParConciliacao {
  valor: number
  conta: string | null
  dias: number
  manual: { data: string | null; descricao: string | null }
  importado: { data: string | null; descricao: string | null }
}

export interface Conciliacao {
  pares: ParConciliacao[]
  /** Soma em R$ dos valores dos pares, não a contagem (a contagem é `pares.length`). */
  total: number
  tolerancia_dias: number
  meta: { fonte_rotulo: string; fonte_tom: Tom }
  avisos: string[]
}

export type StatusExtrato = "Todos" | "pendente" | "sugerida" | "confirmada"

export interface LinhaExtrato {
  id: number | string | null
  data: string | null
  banco: string | null
  descricao: string | null
  direcao: string | null
  categoria: string
  /** Id da categoria confirmada (ou sugerida) do movimento; `null` = Pendente. */
  categoria_id?: string | null
  status: string | null
  valor: number | null
}

export interface Extratos {
  /** `false` quando o módulo de extratos não carrega: `aviso` explica e as listas vêm vazias. */
  disponivel: boolean
  aviso: string | null
  filtros: { status: StatusExtrato; banco: string; direcao: string; categoria: string }
  opcoes: { bancos: string[]; direcoes: string[]; categorias: string[] }
  linhas: LinhaExtrato[]
  /** No máximo `limite` (tamanho da leitura limitada): não é a contagem real de movimentos. */
  total: number
  limite: number
}

export interface KpiCartao { valor: number | null; descricao: string; tom: Tom }

export interface FiltrosCartao {
  /** `null` = Todos. Só o que a API aplicou de fato (valor fora das opções já vem normalizado). */
  ano: number | null
  mes: number | null
  final: string
  categoria: string
  tipo: string
  texto: string
  parceladas: boolean
  valor_minimo: number
}

export interface CategoriaCartao {
  categoria: string
  total: number | null
  transacoes: number
  ticket_medio: number | null
  pct: number | null
  /** Média da categoria nas faturas dos 12 meses anteriores; `null` sem mês escolhido ou sem fatura anterior. */
  media_12m: number | null
  /** Diferença do mês sobre essa média, em %; `null` quando a média é zero ou não existe. */
  dif_pct: number | null
}

/** Compras do mês escolhido contra o mês anterior e a média dos 12 meses anteriores (só com um mês escolhido). */
export interface ComparativoCartao {
  ano_mes: string
  rotulo: string
  total: number
  /** Compras à vista e primeiras parcelas do mês. */
  compras_novas: number
  /** Parcela 2 em diante de compras feitas antes. */
  parcelas_antigas: number
  anterior_ano_mes: string
  anterior_rotulo: string
  /** `null` quando o mês anterior não tem fatura importada. */
  anterior: number | null
  variacao_anterior_pct: number | null
  /** Média pelas faturas importadas na janela; `null` sem nenhuma. */
  media: number | null
  meses_media: number
  janela: number
  dif_media_pct: number | null
}

/** Parcelas que ainda vão cair nas próximas faturas. */
export interface CompromissoCartao { pendente: number; compras: number }

export interface EstabelecimentoCartao {
  estabelecimento: string
  categoria: string
  total: number | null
  transacoes: number
  maior: number | null
  pct: number | null
  recorrencia: string
  meses_recorrentes: number
}

export interface ParcelaCartao {
  estabelecimento: string
  categoria: string
  final: string
  parcela_atual: number
  total_parcelas: number
  valor_mes: number | null
  restantes: number
  pendente: number | null
}

export interface ProjecaoCartao { mes: string; ano_mes: string; valor: number | null; parcelas: number }

export interface LinhaForaConsumo { data: string | null; tipo: string; descricao: string; categoria: string; valor: number | null }

export interface LancamentoCartao {
  id: number | string | null
  vencimento: string | null
  compra: string | null
  final: string
  tipo: string
  descricao: string
  categoria: string
  parcela: string
  recorrencia: string
  valor_fatura: number | null
  origem: string
  /** Campos gravados que o editor da fatura mostra; `valor` é a magnitude (o servidor preserva o sinal). */
  edicao: EdicaoCartaoLinha
}

export interface EdicaoCartaoLinha {
  descricao: string
  categoria_id: string | null
  conta_id: string | null
  conta: string
  valor: number | null
  parcela_atual: number
  parcela_total: number
  status: string
}

/** Lançamento "A revisar" (o importador não reconheceu o estabelecimento): maior valor primeiro. */
export interface LinhaARevisarCartao { id: number | string | null; compra: string | null; descricao: string; valor: number | null }

/** O que o editor da fatura oferece: categorias e cartões de crédito ativos, com id. */
export interface OpcoesCartao {
  categorias: { id: string; nome: string }[]
  cartoes: { id: string; nome: string }[]
  aviso_sem_cartao: string | null
  status: string[]
  rotulo_revisao: string
  categorias_revisao: string[]
  valor_maximo: number
}

export interface EdicaoCartaoCorpo {
  id: string
  descricao: string
  valor: number
  vencimento: string
  compra: string | null
  categoria_id: string | null
  conta_id: string
  parcela_atual: number
  parcela_total: number
  status: string
}

export interface CategorizacaoCartaoCorpo { itens: { id: string; categoria: string; criar_regra: boolean }[] }

export interface InsightCartao { tom: Tom; texto: string }

export interface Cartao {
  meta: { fonte_rotulo: string; fonte_tom: Tom }
  /** Nenhum lançamento de fatura importado: a tela pede a importação (as demais seções vêm vazias). */
  vazio: boolean
  /** Lançamentos que o importador não soube categorizar ("A revisar"). */
  a_revisar: number
  /** Os "A revisar" para o painel de categorização (no máximo `lancamentos.limite`). */
  a_revisar_linhas: LinhaARevisarCartao[]
  filtros: FiltrosCartao
  /** Ano e mês com que os filtros abrem (`null` = "Todos"); não mudam com o que o usuário filtra. */
  padroes: { ano: number | null; mes: number | null }
  opcoes: {
    anos: number[]
    finais: string[]
    categorias: string[]
    tipos: string[]
    meses: { valor: number; rotulo: string }[]
  }
  /** Há fatura, mas os filtros não deixam lançamento nenhum. */
  sem_resultado: boolean
  /** `null` quando `vazio` ou `sem_resultado`. */
  kpis: {
    total_compras: KpiCartao
    total_liquido: KpiCartao
    ticket_medio: KpiCartao
    maior_compra: KpiCartao & { estabelecimento: string }
    parceladas: KpiCartao
    tarifas: KpiCartao
    estornos: KpiCartao
    categoria_dominante: { valor: string; descricao: string; tom: Tom }
  } | null
  categorias: CategoriaCartao[]
  estabelecimentos: EstabelecimentoCartao[]
  parcelas: { linhas: ParcelaCartao[]; grafico: { estabelecimento: string; pendente: number | null }[]; projecao: ProjecaoCartao[] }
  fora_do_consumo: { por_tipo: { tipo: string; total: number | null }[]; linhas: LinhaForaConsumo[] }
  /** Vazia com menos de 2 meses de compras. */
  evolucao: { ano_mes: string; rotulo: string; total: number | null }[]
  /** No máximo `limite` linhas; `total` é a contagem antes do corte. */
  lancamentos: { linhas: LancamentoCartao[]; total: number; limite: number }
  insights: InsightCartao[]
  /** `null` sem mês escolhido, sem resultado ou quando a fonte falha (o aviso diz). */
  comparativo: ComparativoCartao | null
  compromisso: CompromissoCartao | null
  avisos: string[]
}

export type EstadoIpcaV2 = "ok" | "sem_cesta" | "cesta_indisponivel" | "aguardando_ibge" | "catalogo_diferente" | "sem_pontos"

export interface IpcaKpi { valor: number | null; tom: Tom }

export interface IpcaPessoalV2 {
  meta: Cartao["meta"]
  estado: EstadoIpcaV2
  mensagem: { texto: string; tom: Tom } | null
  aviso_beta: string | null
  explicacao: string
  preregistro: Record<string, unknown>
  ultimo_ibge: string
  cesta: { base: string; valid_from: string; criada_em: string; n_subitens: number } | null
  janela: { inicio: string; fim: string } | null
  kpis: { pessoal: IpcaKpi; oficial: IpcaKpi; diferenca: IpcaKpi } | null
  serie: { competencia: string; pessoal: number | null; oficial: number | null }[]
  avisos: string[]
}

// Lançamento manual e edição (rotas em /api/configuracoes/controle-financeiro/lancamento).
export interface OpcaoIdNome { id: string; nome: string }
export interface ContaLancamento { id: string; nome: string; tipo: string }
export type TipoNovoLancamento = "entrada" | "saida" | "investimento"
export type TipoEdicaoLancamento = "entrada" | "saída" | "investimento" | "transferência"

export interface OpcoesLancamento {
  tipos: { valor: TipoNovoLancamento; rotulo: string }[]
  categorias: Record<TipoNovoLancamento, { opcoes: OpcaoIdNome[]; sem_banco: string[] }>
  aviso_sem_banco: string
  conta_padrao: ContaLancamento | null
  aviso_sem_conta: string | null
  aviso_cartao: string
  data_padrao: string
  valor_maximo: number
  edicao: {
    tipos: TipoEdicaoLancamento[]
    categorias: (OpcaoIdNome & { tipo: string })[]
    contas: ContaLancamento[]
  }
}

export interface NovoLancamentoCorpo {
  tipo: TipoNovoLancamento
  categoria_id: string
  data: string
  valor: number
  descricao: string
}

export interface EdicaoLancamentoCorpo {
  id: string
  tipo: TipoEdicaoLancamento
  categoria_id: string | null
  data: string
  valor: number
  descricao: string
  conta_id: string
}

/** `gravou`: com `ok` falso, parte do pedido foi gravada mesmo assim (a tela recarrega e mostra o erro). */
export interface RespostaLancamento { ok: boolean; mensagem: string; gravou?: boolean }

/** O que a revisão de um movimento de extrato oferece: rótulos únicos das categorias, como no Streamlit. */
export interface OpcoesExtrato {
  disponivel: boolean
  aviso: string | null
  rotulo_pendente: string
  categorias: { id: string; rotulo: string }[]
  direcoes: string[]
  status_revisaveis: string[]
  valor_maximo: number
}

export interface EdicaoMovimentoCorpo {
  id: string
  descricao: string
  direcao: string
  valor: number
  categoria_id: string | null
}

export interface ConfirmacaoMovimentoCorpo {
  id: string
  categoria_id: string
  salvar_regra: boolean
  palavra_chave: string
}

/** O que o formulário da cesta do IPCA Pessoal v2 oferece: os subitens folha da competência-base, por grupo. */
export interface OpcoesCestaIpca {
  grupos: { nome: string; subitens: { codigo: string; nome: string }[] }[]
  n_subitens: number
  /** Catálogo sem subitens folha: a mensagem toma o lugar do formulário. */
  mensagem_vazia: string | null
  tolerancia_soma: number
  /** Modo mock: o formulário aparece, mas não grava. */
  gravacao_desligada: string | null
}

export interface NovaCestaIpcaCorpo { pesos: Record<string, number> }

/** Cesta por grupos: o peso de cada grupo vem do gasto real do dono nos últimos meses fechados. */
export interface GruposCestaIpca {
  grupos: { nome: string; gasto: number; peso: number }[]
  total: number
  janela: { inicio: string; fim: string }
  fora: { categoria: string; motivo: string; total: number }[]
  gravacao_desligada: string | null
}

export interface NovaCestaGruposCorpo { grupos: string[] }

/** Sua inflação nos últimos 12 meses publicados, com o peso real dos gastos (simulação para trás). */
export interface RetrospectivaIpca {
  estado: "ok" | "sem_gasto"
  mensagem: string | null
  aviso: string
  janela?: { inicio: string; fim: string }
  janela_gastos?: { inicio: string; fim: string }
  pessoal?: number | null
  oficial?: number | null
  diferenca?: number | null
  grupos?: { nome: string; peso: number; variacao: number | null }[]
  serie?: { competencia: string; pessoal: number | null; oficial: number | null }[]
}
