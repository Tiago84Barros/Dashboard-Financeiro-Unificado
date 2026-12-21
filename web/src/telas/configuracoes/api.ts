import { buscarJson, postarJson } from "@/lib/api"
import type {
  Banco, Categorias, ClaudeCodeItem, CnpjTela, ConciliacaoCnpj, ConciliacaoExtrato, Confianca, DadosMercado, Documentacao, CorpoDecisao, EdicaoExtrato, ExtratoTela, FaturaTela, FiltroRestricoes, Geral, InvestimentosTela, Mapa, PlanilhaTela, PreviaCnpj, PreviaExtrato, PreviaFatura,
  RespostaCriacao, RespostaDecisao, RespostaExclusao, RespostaExecucao, RespostaGravacao, RespostaImportacao, RespostaLote, RespostaMedicao, RespostaNomad, RespostaPlanilha, RespostaRecalculo, Restricoes, Secoes, Seguranca,
  TipoCategoria, TipoPlanilha, VisaoGeralDoc,
} from "./tipos"

const DADOS_MERCADO = "/api/configuracoes/dados-mercado"

/** Cria as tabelas do pipeline (uma vez só); a API exige `confirmar: true`. */
export const inicializarPipeline = () =>
  postarJson<RespostaCriacao>(`${DADOS_MERCADO}/inicializar`, { confirmar: true })
/** Sem fonte: tudo (`forcar` ignora a frequência). Com fonte: só ela, sempre forçada. */
export const executarPipeline = (fonte?: string, forcar = false) =>
  postarJson<RespostaExecucao>(`${DADOS_MERCADO}/executar`, fonte ? { fonte } : { forcar })
/** Cria as tabelas ausentes do schema; a API exige `confirmar: true`. */
export const criarTabelas = () =>
  postarJson<RespostaCriacao>("/api/configuracoes/banco/criar-tabelas", { confirmar: true })

export const buscarMapa = () => buscarJson<Mapa>("/api/configuracoes/mapa")
export const buscarConfianca = () => buscarJson<Confianca>("/api/configuracoes/confianca")
/** "Medir agora" / "Recalcular": mede todas as seções e grava um snapshot novo; exige `confirmar: true`. */
export const medirConfianca = () =>
  postarJson<RespostaMedicao>("/api/configuracoes/confianca/medir", { confirmar: true })

/** Sem filtro, a API aplica o padrão do Streamlit (fila em aberto de Restrição e Erro). */
export function buscarRestricoes(filtro?: FiltroRestricoes, recarregar = false) {
  const q = new URLSearchParams(filtro ? { ...filtro } : {})
  if (recarregar) q.set("recarregar", "true")
  const s = q.toString()
  return buscarJson<Restricoes>(`/api/configuracoes/restricoes${s ? `?${s}` : ""}`)
}

/** O pedido de correção de um item e os links para o Claude Code. Só lê. */
export const buscarClaudeCode = (impressao: string) =>
  buscarJson<ClaudeCodeItem>(`/api/configuracoes/restricoes/claude-code?${new URLSearchParams({ impressao })}`)

/** Grava a decisão sobre um item (`painel.decidir`, a mesma função do Streamlit). */
export const decidirRestricao = (corpo: CorpoDecisao) =>
  postarJson<RespostaDecisao>("/api/configuracoes/restricoes/decidir", corpo)

export const buscarDocumentacao = () => buscarJson<Documentacao>("/api/configuracoes/documentacao")

/** O HTML da Visão geral no tema da tela (`dark` | `light`, os temas do Streamlit). */
export const buscarVisaoGeral = (tema: VisaoGeralDoc["tema"]) =>
  buscarJson<VisaoGeralDoc>(`/api/configuracoes/documentacao/visao-geral?tema=${tema}`)

export const buscarDadosMercado = () => buscarJson<DadosMercado>("/api/configuracoes/dados-mercado")
export const buscarBanco = () => buscarJson<Banco>("/api/configuracoes/banco")

// -- ⚙️ Geral -------------------------------------------------------------------

const GERAL = "/api/configuracoes/geral"

export const buscarGeral = () => buscarJson<Geral>(GERAL)
/** As seções ocultas que o menu obedece (lidas uma vez por processo da API). */
export const buscarSecoes = () => buscarJson<Secoes>("/api/configuracoes/secoes")
export const buscarCategorias = (tipo: TipoCategoria) =>
  buscarJson<Categorias>(`${GERAL}/categorias?tipo=${tipo}`)

export const salvarSecoes = (ocultas: string[]) =>
  postarJson<RespostaGravacao>(`${GERAL}/secoes`, { ocultas })
export const criarCategoria = (nome: string, tipo: TipoCategoria) =>
  postarJson<RespostaGravacao>(`${GERAL}/categorias/criar`, { nome, tipo })
export const retirarCategorias = (ids: string[], tipo: TipoCategoria) =>
  postarJson<RespostaGravacao>(`${GERAL}/categorias/retirar`, { ids, tipo })
export const devolverCategorias = (ids: string[]) =>
  postarJson<RespostaGravacao>(`${GERAL}/categorias/devolver`, { ids })
export const salvarOrcamento = (limites: Record<string, number>) =>
  postarJson<RespostaGravacao & { gravados: number }>(`${GERAL}/orcamento`, { limites })
/** Apagar é irreversível: a API só aceita com `confirmar: true`. */
export const limparMemoria = (secao: string) =>
  postarJson<RespostaGravacao & { apagadas: number }>(`${GERAL}/memoria/limpar`, { secao, confirmar: true })

// -- 🔒 Segurança ----------------------------------------------------------------

const SEGURANCA = "/api/configuracoes/seguranca"

export const buscarSeguranca = () => buscarJson<Seguranca>(SEGURANCA)
export const trocarSenha = (atual: string, nova: string, confirmacao: string) =>
  postarJson<RespostaGravacao>(`${SEGURANCA}/senha`, { atual, nova, confirmacao })
/** Não tem volta: a API só aceita com `confirmar: true` e o e-mail da conta digitado. */
export const excluirConta = (id: string, banco: string, email: string) =>
  postarJson<RespostaExclusao>(`${SEGURANCA}/excluir-conta`, { id, banco, email, confirmar: true })

// -- 🔁 Atualização de dados → 💳 Fatura do cartão -----------------------------------

const FATURA = "/api/configuracoes/importacao/fatura"

/** O arquivo vai em base64; a API lê com o mesmo leitor do Streamlit e não grava. */
export interface ArquivoLido { nome: string; conteudo: string }

export const buscarFatura = () => buscarJson<FaturaTela>(FATURA)
/** Sem `vencimento`, a API tira a data do nome do arquivo (como o Streamlit). */
export const previaFatura = (arquivo: ArquivoLido, vencimento?: string) =>
  postarJson<PreviaFatura>(`${FATURA}/previa`, vencimento ? { ...arquivo, vencimento } : { ...arquivo })
export const importarFatura = (arquivo: ArquivoLido, vencimento: string, conta: string) =>
  postarJson<RespostaImportacao>(`${FATURA}/importar`, { ...arquivo, vencimento, conta })
export const corrigirPagamentosFatura = (conta: string) =>
  postarJson<RespostaGravacao & { corrigidos: number }>(`${FATURA}/corrigir-pagamentos`, { conta })
/** Apaga os lançamentos CSV da fatura: a API só aceita com `confirmar: true`. */
export const limparFatura = (conta: string, vencimento: string) =>
  postarJson<RespostaGravacao & { apagados: number }>(`${FATURA}/limpar`, { conta, vencimento, confirmar: true })

// -- 🔁 Atualização de dados → 🏦 Extrato bancário ----------------------------------

const EXTRATO = "/api/configuracoes/importacao/extrato"

/** O PDF, o banco e o que a pessoa editou: a API relê o arquivo a cada pedido. */
export interface PedidoExtrato extends ArquivoLido {
  banco: string
  edicoes: EdicaoExtrato[]
  data_saldo: string | null
  valor_saldo: number | null
}

export const buscarExtrato = () => buscarJson<ExtratoTela>(EXTRATO)
export const previaExtrato = (arquivo: ArquivoLido, banco: string) =>
  postarJson<PreviaExtrato>(`${EXTRATO}/previa`, { ...arquivo, banco })
/** Todo par proposto vem marcado, menos os `desmarcar` (como as caixas do Streamlit). */
export const conciliarExtrato = (pedido: PedidoExtrato, desmarcar: number[]) =>
  postarJson<ConciliacaoExtrato>(`${EXTRATO}/conciliacao`, { ...pedido, desmarcar })
/**
 * `vincular`: os pares marcados na última conciliação; `assinatura`: a dela (`null` se não veio).
 * A API refaz a conciliação e recusa a importação se os pares mudaram desde então.
 */
export const importarExtrato = (pedido: PedidoExtrato, vincular: number[], assinatura: string | null) =>
  postarJson<RespostaGravacao>(`${EXTRATO}/importar`, { ...pedido, vincular, assinatura })

// -- 🔁 Atualização de dados → 🏢 CNPJ ----------------------------------------------

const CNPJ = "/api/configuracoes/importacao/cnpj"

export const buscarCnpj = () => buscarJson<CnpjTela>(CNPJ)
export const previaCnpj = (arquivo: ArquivoLido) => postarJson<PreviaCnpj>(`${CNPJ}/previa`, arquivo)
/** Todo par proposto vem marcado, menos os `desmarcar` (como as caixas do Streamlit). */
export const conciliarCnpj = (arquivo: ArquivoLido, desmarcar: number[]) =>
  postarJson<ConciliacaoCnpj>(`${CNPJ}/conciliacao`, { ...arquivo, desmarcar })
/**
 * `categorias`: a escolhida para cada movimento novo; `vincular` e `assinatura`: os da última
 * conciliação. A API relê o arquivo e recusa se os movimentos novos ou os pares mudaram.
 */
export const importarCnpj = (arquivo: ArquivoLido, categorias: { indice: number; categoria: string }[],
                             vincular: number[], assinatura: string | null) =>
  postarJson<RespostaGravacao>(`${CNPJ}/importar`, { ...arquivo, categorias, vincular, assinatura })

// -- 🔁 Atualização de dados → 📈 Investimentos -------------------------------------

const INVESTIMENTOS = "/api/configuracoes/importacao/investimentos"

export const buscarInvestimentos = () => buscarJson<InvestimentosTela>(INVESTIMENTOS)
/** O tipo de cada arquivo do lote sai do conteúdo, no servidor; a tela manda só nome e bytes. */
export const importarLoteInvestimentos = (lote: "b3" | "tesouro", arquivos: ArquivoLido[]) =>
  postarJson<RespostaLote>(`${INVESTIMENTOS}/importar`, { lote, arquivos })
export const importarNomad = (arquivos: ArquivoLido[]) =>
  postarJson<RespostaNomad>(`${INVESTIMENTOS}/nomad`, { arquivos })
/** Refaz as posições a partir de todas as operações; a API exige `confirmar: true`. */
export const recalcularCarteira = () =>
  postarJson<RespostaRecalculo>(`${INVESTIMENTOS}/recalcular`, { confirmar: true })

// -- 🔁 Atualização de dados → 📄 Planilha (CSV/Excel genérico) ----------------------

const PLANILHA = "/api/configuracoes/importacao/csv"

export const buscarPlanilha = () => buscarJson<PlanilhaTela>(PLANILHA)
/** Lê e valida sem gravar nada; devolve o resumo e as primeiras linhas. */
export const simularPlanilha = (tipo: TipoPlanilha, arquivo: ArquivoLido) =>
  postarJson<RespostaPlanilha>(`${PLANILHA}/simular`, { tipo, ...arquivo })
/** Grava nas tabelas que as telas leem (`core.importacao_csv`, a mesma função do Streamlit). */
export const importarPlanilha = (tipo: TipoPlanilha, arquivo: ArquivoLido) =>
  postarJson<RespostaPlanilha>(`${PLANILHA}/importar`, { tipo, ...arquivo })
