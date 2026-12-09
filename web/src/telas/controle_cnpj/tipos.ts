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
