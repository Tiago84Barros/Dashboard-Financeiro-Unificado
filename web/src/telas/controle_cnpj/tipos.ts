import type { Tom } from "@/types"

// Espelho do JSON de api/controle_cnpj_payload.py. Campo novo no Python = campo novo aqui.
// Número vem cru (reais, fração para margem/alíquota/fator R); data vem em ISO (AAAA-MM-DD).

export interface Empresa {
  razao_social: string | null
  cnpj: string | null
  cnpj_formatado: string | null
  anexo_simples: string
}

export interface Periodo { ano: number; mes: number; rotulo: string }

export interface Base {
  empresa: Empresa | null
  n_lancamentos: number
  periodos: Periodo[]
  mensagem_sem_lancamentos: string | null
  avisos: string[]
}

export interface Conferencia {
  tom: Tom
  texto: string
  data: string | null
  saldo_banco: number
  saldo_app: number
  diferenca: number
}

export interface PontoMensal {
  ano: number; mes: number; rotulo: string
  entradas: number; saidas: number; resultado: number
}

export interface VisaoGeral {
  periodo_rotulo: string
  kpis: {
    receita_bruta_ano: number
    resultado_ano: number
    margem: number | null
    saldo: number | null
    sem_categoria_n: number
    sem_categoria_total: number
  }
  kpis_tom: { resultado_ano: Tom | null; sem_categoria: Tom | null }
  nota_sem_categoria: string | null
  serie: PontoMensal[]
  conferencia: Conferencia | null
  avisos: string[]
}

export interface Lancamento {
  id: string | number
  data: string
  descricao: string
  categoria_rotulo: string
  categoria: string | null
  valor: number
  situacao: "previsto" | "pago"
  origem: string
}

export interface Lancamentos {
  linhas: Lancamento[]
  resumo_filtro: { mostrados: number; total: number; entradas: number; saidas: number } | null
  mensagem_vazio: string | null
  pendentes_n: number
  /** Sem categoria no PERÍODO (não só os filtrados), até 40: a lista "Classificar". */
  pendentes: Pendente[]
  categorias_opcoes: { codigo: string; nome: string }[]
  avisos: string[]
}

export interface Previsto {
  id: string | number
  vencimento: string
  descricao: string
  categoria_rotulo: string
  valor: number
  situacao: string
  vencido: boolean
  saldo_apos: number | null
}

export interface Previstos {
  vazio: boolean
  mensagem_vazio: string | null
  tem_projecao: boolean
  kpis: {
    vencidos_n: number
    vencidos_total: number
    a_pagar_30d: number
    a_receber_30d: number
    saldo_hoje: number | null
    saldo_90d: number | null
  }
  kpis_tom: { vencidos: Tom | null; saldo_90d: Tom | null }
  linhas: Previsto[]
  /** Todos os previstos em aberto, para "Dar baixa" (a tabela para nos 90 dias da projeção). */
  para_baixa: { id: string | number; vencimento: string; descricao: string; valor: number }[]
  data_padrao: string
  avisos: string[]
}

export interface LinhaDre { chave: string; rotulo: string; valor: number; tipo: "total" | "categoria" }

export interface Dre {
  linhas: LinhaDre[]
  fora_do_resultado: { rotulo: string; valor: number }[]
  nota_fora_do_resultado: string | null
  margem: number | null
  nota_regime: string | null
  sem_categoria_n: number
  sem_categoria_total: number
  aviso_sem_categoria: string | null
  avisos: string[]
}

export interface ItemBalanco { nome: string; valor: number }

export interface Balanco {
  data: string
  datas: { valor: string; rotulo: string }[]
  balanco: {
    total_ativo: number
    total_passivo: number
    total_pl: number
    total_passivo_mais_pl: number
    ativo: ItemBalanco[]
    passivo: ItemBalanco[]
    patrimonio_liquido: ItemBalanco[]
    contas_em_aberto: boolean
  } | null
  balanco_tom: Tom | null
  notas: string[]
  avisos: string[]
}

export interface Impostos {
  periodo_rotulo: string
  kpis: {
    receita_mes: number
    rbt12: number
    rbt12_proporcional: boolean
    rbt12_detalhe: string
    aliquota_efetiva: number | null
    anexo_aplicado: string
    faixa: number | null
    das_estimado: number | null
    vencimento_rotulo: string
  }
  empresa_anexo: string
  aviso_estimativa: string | null
  fator_r: number | null
  nota_fator_r: string | null
  das_pago: number | null
  das_diferenca: number | null
  nota_das_pago: string | null
  nota_estimativa: string
  avisos: string[]
}

export interface Pendente { id: string | number; data: string; descricao: string; valor: number }

/** Listas dos formulários de gravação (GET /api/configuracoes/controle-cnpj/opcoes). */
export interface OpcoesCnpj {
  categorias: { codigo: string; nome: string; grupo: string }[]
  grupos: { valor: string; rotulo: string; efeito: string }[]
  grupo_padrao: string
  proprias: { codigo: string; nome: string; grupo_rotulo: string; usos: number }[]
  manuais: { id: string | number; data: string; descricao: string; valor: number }[]
  anexos: { valor: string; rotulo: string }[]
  empresa: { cnpj: string; razao_social: string; anexo: string }
  max_repeticoes: number
  max_pendentes: number
  valor_maximo: number
  data_padrao: string
}

export interface NovoLancamentoCnpj {
  tipo: "entrada" | "saida"
  data: string
  valor: number
  descricao: string
  categoria: string | null
  situacao: "pago" | "previsto"
  repeticoes: number
}
