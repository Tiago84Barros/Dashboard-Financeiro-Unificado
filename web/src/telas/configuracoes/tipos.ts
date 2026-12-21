import type { Tom } from "@/types"

/** Um nó do Mapa do App (`docs/mapa_app/mapa.json`, via `/api/configuracoes/mapa`). */
export interface NoMapa {
  nome: string
  resumo?: string
  explicacao?: string
  so_admin: boolean
  /** Funciona por trás, sem tela própria (caixa tracejada). Vale para o ramo inteiro. */
  bastidores: boolean
  /** Rampa de cor da tela do menu (0–9); os filhos herdam a da tela. */
  cor?: number
  grupo?: string
  filhos: NoMapa[]
}

export interface Mapa {
  raiz: NoMapa
  data_mapa: string | null
  numeros: { telas: number; partes: number; so_admin: number }
}

/** Faixa do Grau de Confiança (`core.confianca_secao.faixa_do_pct`). */
export type Faixa = "Alta" | "Media" | "Baixa" | "Nao medido"

export interface ComponenteConfianca {
  nome: string
  /** `null` = não medido (nunca zero). */
  pct: number | null
  evidencia: string
}

export interface SecaoConfianca {
  secao: string
  pct: number | null
  faixa: Faixa
  /** Fração (0–1) do peso que pôde ser medido. */
  cobertura: number
  componentes: ComponenteConfianca[]
  notas: string[]
  fora_da_nota: string[]
}

export interface CelulaRigor {
  /** `true` vencida, `false` reprovada, `null` não apurada/declarada. */
  ok: boolean | null
  detalhe: string
}

export interface Rigor {
  dimensoes: string[]
  motores: Record<string, Record<string, CelulaRigor>>
}

export interface MedicaoConfianca {
  medido_em: string
  medido_em_texto: string
  idade: string
  vencida: boolean
  secoes_medidas: number
  secoes_total: number
  geral: { pct: number | null; faixa: Faixa }
  contagem_faixas: Partial<Record<Faixa, number>>
  secoes: SecaoConfianca[]
  rigor: Rigor | null
}

/** Última medição gravada (`/api/configuracoes/confianca`). */
export interface Confianca {
  faixas: { alta: number; media: number }
  validade_dias: number
  sem_afirmacao: string[]
  medicao: MedicaoConfianca | null
}

/** Tom da natureza, o mesmo de `painel.tom_da_natureza`. */
export type TomRestricao = "danger" | "warning" | "info"

export interface ItemRestricao {
  impressao: string
  tela: string
  natureza: string
  tom: TomRestricao
  status: string
  status_rotulo: string
  situacao: string
  mensagem: string
  /** Mensagem em trechos: `negrito` marca o que vinha entre `**`. Nunca HTML. */
  mensagem_partes: { texto: string; negrito: boolean }[]
  entidade: string
  modulo: string
  codigo: string
  ocorrencias: number
  ocorrencias_14d: number
  primeira_vez: string
  ultima_vez: string
  reincidente: boolean
  contexto: string
  pr_url: string
  nota_triagem: string
  /** Decisão vigente para o formulário: `em_pr` e status fora da lista aparecem como "aberta". */
  decisao: string
}

/** Opção de filtro: `valores` vazio não filtra. */
export interface OpcaoFiltro {
  rotulo: string
  valores: string[]
}

/** Fila da 🧭 Restrições (`/api/configuracoes/restricoes`). A leitura não grava; a decisão vai por `decidirRestricao`. */
export interface Restricoes {
  fontes: { nome: string; estado: string; ok: boolean }[]
  lido_em: string
  cache_min: number
  cards: { rotulo: string; valor: number; texto: string; tom: string }[]
  filtros: { naturezas: OpcaoFiltro[]; situacoes: OpcaoFiltro[]; telas: string[] }
  /** Registros no log, antes do filtro. */
  total: number
  filtro: FiltroRestricoes
  /** Já filtrados pela API (`painel.filtrar`, a mesma função do Streamlit). */
  itens: ItemRestricao[]
  /** Opções da "Decisão", com a explicação de `painel.DECISAO_EXPLICACAO`. */
  decisoes: { status: string; texto: string }[]
}

/** Corpo de `POST /api/configuracoes/restricoes/decidir`. */
export interface CorpoDecisao { impressao: string; status: string; observacao?: string }

/** Resposta da decisão: `destinos` diz, por destino (log local, nuvem), o que houve. */
export interface RespostaDecisao { ok: boolean; mensagem: string; destinos: Record<string, string> }

/** "Corrigir com o Claude Code": o pedido de um item e os links (`core.lacunas.claude_code`). */
export interface ClaudeCodeItem { impressao: string; pedido: string; link_nova_sessao: string; link_sessao_fixa: string }

export interface FiltroRestricoes {
  natureza: string
  situacao: string
  tela: string
  busca: string
}

/** Detalhe de uma etapa do fluxograma (`_generic_flow_detail`, o mesmo do Streamlit). */
export interface DetalheEtapa {
  titulo: string
  objetivo: string
  dados: string
  formula: string
  exemplo: string
  interpretacao: string
  impacto: string
  limitacao: string
}

export interface EtapaFluxo { id: string; rotulo: string; camada: string; detalhe: DetalheEtapa }

export interface FluxoDoc {
  chave: string
  titulo: string
  subtitulo: string
  notas: string[]
  /** Etapa aberta ao entrar na aba. */
  padrao: string
  etapas: EtapaFluxo[]
}

export type AbaDoc =
  | { rotulo: string; tipo: "visao_geral" }
  | { rotulo: string; tipo: "indicadores" }
  | { rotulo: string; tipo: "fluxo"; fluxo: FluxoDoc }

export interface IndicadorDoc {
  grupo: string
  indicador: string
  o_que_mede: string
  importancia: string
  leitura: string
  autores: string
  tom: Tom
}

/** 📚 Documentação (`/api/configuracoes/documentacao`): o texto de `core/documentacao_conteudo.py`. */
export interface Documentacao {
  intro_fluxo: string
  abas: AbaDoc[]
  indicadores: {
    titulo: string
    intro: string
    grupos: string[]
    itens: IndicadorDoc[]
    demonstracoes: { demonstracao: string; componentes: string; importancia: string; cuidados: string }[]
    autores: { autor: string; texto: string }[]
    nota_autores: string
  }
}

/** Visão geral: o mesmo HTML do iframe do Streamlit, com o tema pedido. */
export interface VisaoGeralDoc { tema: "dark" | "light"; html: string }

/** Tom que `core/diagnostico_ambiente.py` decide para os cartões (o mesmo do Streamlit). */
export type TomDiag = "ok" | "warn" | "info"

export interface LinhaFonte {
  "O que atualiza": string
  "Frequência": string
  Status: string
  "Última OK": string
  Registros: number
  /** Já mascarado pela API (token em URL some). */
  Erro: string
}

export interface LinhaLog {
  "Início": string
  Job: string
  Status: string
  Inserts: number
  Falhas: number
  Tempo: string
  Erro: string
}

/** 🔄 Dados de mercado (`/api/configuracoes/dados-mercado`): leitura do registro do pipeline. */
export interface DadosMercado {
  explicacao: { linhas: { nome: string; detalhe: string; frequencia: string }[]; nota: string }
  /** Falso quando o banco não está configurado. */
  disponivel: boolean
  /** Falso quando as tabelas do pipeline ainda não existem (ou não deu para conferir). */
  pipeline_pronto: boolean
  /** Falso quando o banco não respondeu: não se sabe se as tabelas existem. */
  conferido?: boolean
  resumo?: {
    ok: number; precisam: number; total: number; ultima: string
    detalhe_ok: string; detalhe_precisam: string; tom_precisam: TomDiag
  }
  fontes?: LinhaFonte[]
  log?: LinhaLog[]
  /** Fontes com botão "Executar" (as manuais ficam de fora, como no Streamlit). */
  executaveis?: { job: string; nome: string }[]
}

/** Uma linha do "Detalhes por job" de uma execução do pipeline. */
export interface DetalheJob { icone: string; nome: string; inseridos: number; falhas: number; tempo: string; erro: string }

/** Resposta de `POST /api/configuracoes/dados-mercado/executar`. */
export interface RespostaExecucao { tom: "ok" | "alerta" | "erro"; mensagem: string; detalhes: DetalheJob[] }

/** Resposta de "Inicializar pipeline" e de "Criar N tabela(s)"; os erros já vêm mascarados. */
/** Resposta do "Medir agora" do Grau de Confiança. */
export interface RespostaMedicao { ok: boolean; medido_em: string; mensagem: string }

export interface RespostaCriacao { ok: boolean; mensagem: string; criadas: string[]; erros: string[] }

export interface CartaoDiag { valor: string; detalhe: string; tom: TomDiag }

export type CapacidadeBanco =
  | { ok: false }
  | {
      ok: true
      nivel: "erro" | "alerta" | "sucesso"
      mensagem: string
      uso: CartaoDiag
      limite: CartaoDiag
      livre: CartaoDiag
      pct: number
      pct_texto: string
      maiores: { tabela: string; mb: number; bytes: number }[]
    }

/** 🗄️ Banco de dados (`/api/configuracoes/banco`): conexão, capacidade e schema. */
export interface Banco {
  conexao: {
    configurado: boolean; conectado: boolean; mock_mode: boolean; owner_configurado: boolean
    /** Só nomeiam variáveis de ambiente; nunca trazem valor. */
    avisos: string[]
  }
  /** Nulo quando o banco não está configurado. */
  capacidade: CapacidadeBanco | null
  /** Nulo quando o banco não está configurado ou a verificação falhou. */
  schema: { total: number; existentes: number; ausentes: string[] } | null
}

// -- ⚙️ Geral (gravações desde a decisão de 13/12/2026) ------------------------

export interface SecaoMenu { modulo: string; nome: string; rotulo: string; descricao?: string }

export interface Secoes {
  fixas: SecaoMenu[]
  opcionais: SecaoMenu[]
  conta_nova: string[]
  ocultas: string[]
  leitura_falhou: boolean
}

export interface ItemOrcamento { id: string; nome: string; retirada: boolean; limite: number }
export interface Orcamento { mes: string; erro: string | null; itens: ItemOrcamento[] }

export interface SecaoMemoria { prefixo: string; rotulo: string; conversas: number }
export interface Memoria { erro: string | null; todas: string; total: number; secoes: SecaoMemoria[] }

export interface Geral { secoes: Secoes; orcamento: Orcamento; memoria: Memoria }

export type TipoCategoria = "entrada" | "saida" | "investimento"
export interface Categoria { id: string | null; nome: string; minha: boolean }
export interface Categorias {
  tipo: TipoCategoria
  rotulo: string
  tipos: { valor: TipoCategoria; rotulo: string }[]
  erro: string | null
  no_seletor: Categoria[]
  retiradas: Categoria[]
  sem_banco: string[]
}

export interface RespostaGravacao { ok: boolean; mensagem: string }

// -- 🔒 Segurança ------------------------------------------------------------------

export interface UsuarioCadastrado {
  id: string; banco: "principal" | "novos"; nome: string; email: string; cadastro: string
  situacao: "Ativo" | "Inativo"; perfil: "Administrador" | "Usuário"; banco_nome: string
}

export interface CandidatoExclusao {
  id: string; banco: "principal" | "novos"; nome: string; email: string; banco_nome: string
}

export interface Seguranca {
  protecao: { senha_configurada: boolean }
  admin: boolean
  usuarios: {
    permitido: boolean; motivo: string | null; erro: string | null; avisos: string[]
    linhas: UsuarioCadastrado[]; ativos: number
  }
  logados: { disponivel: boolean; motivo: string }
  exclusao: { permitido: boolean; motivo: string | null; candidatos: CandidatoExclusao[] }
}

export interface RespostaExclusao extends RespostaGravacao { linhas?: number; tabelas?: number }

// -- 🔁 Atualização de dados → 💳 Fatura do cartão -----------------------------------

export interface ContaCartao { id: string; nome: string }

export interface FaturaTela {
  contas: ContaCartao[]
  aviso_sem_conta: string | null
  vencimento_padrao: string
  linhas_previa: number
  tamanho_maximo: number
}

export interface LinhaFatura {
  linha: number; compra: string; vencimento: string; final: string; categoria: string
  descricao: string; parcela: string; tipo: "despesa" | "crédito"; valor: number
}

export interface ResumoFatura {
  total_bruto: number; compras_reais: number; tarifas: number; pagamentos: number
  estornos: number; creditos: number; net_total: number
}

export interface PreviaFatura {
  arquivo: string
  vencimento: string
  vencimento_do_nome: string
  total_linhas: number
  linhas: LinhaFatura[]
  erros: string[]
  erros_extra: number
  resumo: ResumoFatura
  parceladas: number
  cartoes: string[]
  pode_importar: boolean
}

export interface RespostaImportacao extends RespostaGravacao { inseridos?: number; ignorados?: number }

// -- 🔁 Atualização de dados → 🏦 Extrato bancário ----------------------------------

export interface ConferenciaSalva {
  conta: string; data_saldo: string | null; saldo_extrato: number; saldo_app: number; diferenca: number; fecha: boolean
}

export interface ExtratoTela {
  bancos: string[]
  mock: boolean
  aviso_mock: string | null
  tamanho_maximo: number
  /** `null`: a API não conseguiu ler as conferências agora. */
  conferencias: ConferenciaSalva[] | null
}

export type Direcao = "entrada" | "saida"

export interface LinhaExtrato {
  indice: number; data: string | null; tipo_banco: string; descricao: string
  direcao: Direcao; categoria: string; valor: number
}

export interface ResumoExtrato {
  movimentos: number; entradas: number; saidas: number; total_entradas: number; total_saidas: number
  classificados: number; pendentes: number; periodo_inicio: string | null; periodo_fim: string | null
}

export interface PreviaExtrato {
  arquivo: string
  linhas: LinhaExtrato[]
  erros: string[]
  aviso: string | null
  resumo: ResumoExtrato
  categorias: string[]
  saldo_detectado: { data: string | null; valor: number | null }
  pode_importar: boolean
}

/** O que a pessoa pode mudar numa linha da prévia. */
export interface EdicaoExtrato { descricao: string; direcao: Direcao; valor: number; categoria: string }

export interface VinculoExtrato {
  indice: number; data_movimento: string | null; descricao_movimento: string; valor_movimento: number
  previsto: boolean; data: string | null; descricao: string; forca: string; marcado: boolean
}

export interface ConferenciaPrevia {
  data_saldo: string | null; saldo_extrato: number; saldo_app: number; a_lancar: number
  saldo_projetado: number; pendente: number; diferenca: number; fecha: boolean; explicada_por_pendentes: boolean
}

export type ConciliacaoExtrato =
  | { ok: false; aviso: string; janela_dias: number }
  | {
    ok: true; conta: string; janela_dias: number; ja_importados: number[]
    vinculos: VinculoExtrato[]; conferencia: ConferenciaPrevia | null
    /** Resumo dos pares propostos; a importação só grava se os pares forem os mesmos. */
    assinatura: string
  }

// -- 🔁 Atualização de dados → 🏢 CNPJ ----------------------------------------------

export interface CnpjTela { extensoes: string[]; mock: boolean; aviso_mock: string | null; tamanho_maximo: number }

/** Um movimento novo do arquivo; `indice` é a posição dele no arquivo. */
export interface LinhaCnpj { indice: number; data: string | null; descricao: string; valor: number; categoria: string }

export interface PreviaCnpj {
  arquivo: string; formato: string; banco: string | null; conta: string | null; movimentos: number
  periodo_inicio: string | null; periodo_fim: string | null; avisos: string[]; ja_importados: number
  linhas: LinhaCnpj[]; categorias: string[]; tem_saldo: boolean; pode_importar: boolean
}

export interface VinculoCnpj {
  indice: number; data_movimento: string | null; descricao_movimento: string; valor_movimento: number
  previsto: boolean; data: string | null; descricao: string; forca: string; marcado: boolean
}

/** `sem_saldo`: o arquivo não trouxe saldo; `primeiro`: ele define a abertura; `comparada`: banco × app. */
export interface ConferenciaCnpj {
  tipo: "sem_saldo" | "primeiro" | "comparada"; data: string | null; saldo_banco: number | null
  saldo_app: number | null; diferenca: number | null; fecha: boolean | null
}

export interface ConciliacaoCnpj {
  ok: boolean
  /** Resumo dos pares propostos; a importação só grava se os pares forem os mesmos. */
  assinatura: string
  vinculos: VinculoCnpj[]
  conferencia: ConferenciaCnpj
}

// -- 🔁 Atualização de dados → 📈 Investimentos -------------------------------------

/** Um lote de extratos (B3 ou Tesouro): o tipo de cada arquivo sai do conteúdo, no servidor. */
export interface LoteInvestimento { titulo: string; explicacao: string; extensoes: string[]; tipos: string[] }

export interface InvestimentosTela {
  lotes: { b3: LoteInvestimento; tesouro: LoteInvestimento }
  nomad: { titulo: string; explicacao: string; extensoes: string[] }
  /** Sem dono configurado no servidor, nada grava (o Recalcular fica desligado, como no Streamlit). */
  tem_dono: boolean
  tamanho_maximo: number
  total_maximo: number
  max_arquivos_lote: number
  max_arquivos_nomad: number
}

export type StatusImportacao = "success" | "partial_success" | "skipped" | "failed"

export interface RecalculoCarteira { ok: boolean; posicoes: number; operacoes: number; alertas: number }

/** O que o `_render_import_result` do Streamlit mostra, já mascarado pela API. */
export interface ResumoInvestimento {
  status: StatusImportacao | string
  records_imported: number; transactions_imported: number; incomes_imported: number
  positions_imported: number; duplicates_skipped: number; rows_skipped: number; events_recorded: number
  avisos: string[]; avisos_total: number; erros: number
  data_snapshot: string | null; instituicao: string | null; executado_em: string | null
  arquivos_ignorados: number; notas_ignorados: string[]; notas_total: number
  recalculo: RecalculoCarteira | null
}

export interface ArquivoDoLote { arquivo: string; tipo: string; status: string; novos: number; duplicados: number; ignorados: number }
export interface ArquivoRecusado { arquivo: string; abas: string[] }

export interface RespostaLote { resumo: ResumoInvestimento | null; por_arquivo: ArquivoDoLote[]; recusados: ArquivoRecusado[] }
export interface RespostaNomad { resumo: ResumoInvestimento }
export interface RespostaRecalculo { ok: boolean; mensagem: string; recalculo: RecalculoCarteira | null }

// -- 🔁 Atualização de dados → 📄 Planilha (CSV/Excel genérico) ----------------------

export type TipoPlanilha = "transacoes" | "operacoes" | "proventos"

export interface TipoPlanilhaTela {
  chave: TipoPlanilha
  rotulo: string
  obrigatorias: string[]
  opcionais: string[]
  /** Valores aceitos na coluna `tipo`. */
  valores_tipo: string[]
  /** O modelo para baixar, em CSV com ponto e vírgula e dados fictícios. */
  modelo_csv: string
}

export interface PlanilhaTela {
  tipos: TipoPlanilhaTela[]
  extensoes: string[]
  linhas_maximas: number
  tamanho_maximo: number
  tem_dono: boolean
}

/** O resumo de `core.importacao_csv.importar_csv`, mascarado. */
export interface ResumoPlanilha {
  status: StatusImportacao
  simulado: boolean
  linhas_validas: number
  transactions_imported: number
  incomes_imported: number
  duplicates_skipped: number
  rows_skipped: number
  gravadas: number
  avisos: string[]
  avisos_total: number
  /** Problemas por linha ("Linha N: motivo"), sem o conteúdo da linha. */
  erros: string[]
  erros_total: number
}

export interface PreviaPlanilha { colunas: string[]; linhas: string[][]; total: number }

export interface RespostaPlanilha { resumo: ResumoPlanilha; previa?: PreviaPlanilha }
