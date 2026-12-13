/**
 * 🔁 Atualização de dados → 💳 Controle Financeiro → 01 Fatura do cartão.
 *
 * O mesmo fluxo do Streamlit (`views/credit_card_invoice_upload.py`): escolher o
 * CSV, conferir vencimento, conta e a prévia, e só então importar. A prévia, os
 * oito cards e as mensagens vêm da API, que usa o leitor e as funções de
 * gravação do Streamlit; a tela só formata.
 */
import { useRef, useState } from "react"
import { KpiCard } from "@/kit/KpiCard"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { dataCompleta, moeda } from "@/lib/format"
import type { Tom } from "@/types"
import { type Acao, type Saida, useAcao } from "./acoes"
import {
  type ArquivoLido, buscarFatura, corrigirPagamentosFatura, importarFatura, limparFatura, previaFatura,
} from "./api"
import { emMb, lerArquivo } from "./arquivo"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "./estilos"
import { Releitura } from "./Releitura"
import type { FaturaTela, LinhaFatura, PreviaFatura } from "./tipos"
import { Bloco, ComConfirmacao, MostraRecado, MostraSaida } from "./ui"

const COLUNAS: Coluna<LinhaFatura>[] = [
  { chave: "compra", rotulo: "Compra", valor: (l) => l.compra, formatar: (v) => dataCompleta(String(v)) },
  { chave: "vencimento", rotulo: "Vencimento", valor: (l) => l.vencimento, formatar: (v) => dataCompleta(String(v)) },
  { chave: "final", rotulo: "Final", valor: (l) => l.final },
  { chave: "categoria", rotulo: "Categoria", valor: (l) => l.categoria },
  { chave: "descricao", rotulo: "Descrição", valor: (l) => l.descricao },
  { chave: "parcela", rotulo: "Parcela", valor: (l) => l.parcela },
  { chave: "tipo", rotulo: "Tipo", valor: (l) => l.tipo },
  { chave: "valor", rotulo: "Valor (R$)", valor: (l) => l.valor, formatar: (v) => moeda(Number(v)), alinhar: "dir" },
]

const saidaDe = (r: { ok: boolean; mensagem: string }, vazio = false): Saida =>
  ({ tom: !r.ok ? "negativo" : vazio ? "info" : "positivo", mensagem: r.mensagem })

function Cards({ p }: { p: PreviaFatura }) {
  const r = p.resumo
  const cards: [string, string, string, string, Tom][] = [
    ["arquivo", "Arquivo", p.arquivo.slice(0, 24), `${p.total_linhas} lançamento(s) válidos`, "texto"],
    ["bruto", "Total bruto", moeda(r.total_bruto), "Soma absoluta da fatura.", "negativo"],
    ["compras", "Compras reais", moeda(r.compras_reais), "Exclui pagamentos, estornos e tarifas.", "negativo"],
    ["liquido", "Líquido", moeda(r.net_total), "Compras + tarifas - créditos.", "texto"],
    ["tarifas", "Tarifas", moeda(r.tarifas), "Anuidade, IOF, juros, multa e encargos.", "alerta"],
    ["creditos", "Pagamentos + Estornos", moeda(r.pagamentos + r.estornos),
     `Pagamentos: ${moeda(r.pagamentos)} | Estornos: ${moeda(r.estornos)}`, "positivo"],
    ["parceladas", "Parceladas", String(p.parceladas), "Compras com parcela maior que 1.", "invest"],
    ["cartoes", "Cartões", String(p.cartoes.length), p.cartoes.join(", ").slice(0, 42) || "-", "invest"],
  ]
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map(([id, titulo, valor, detalhe, tom], i) => (
        <KpiCard key={id} id={`fatura-${id}`} titulo={titulo} valor={valor} detalhe={detalhe} tom={tom} atrasoMs={i * 40} />
      ))}
    </div>
  )
}

function Previa({ p, linhasPrevia }: { p: PreviaFatura; linhasPrevia: number }) {
  return (
    <div className="space-y-3" data-testid="fatura-previa">
      {p.erros.length > 0 && (
        <div className="space-y-1">
          {p.erros.map((e, i) => <MostraRecado key={i} recado={{ tom: "negativo", texto: e }} />)}
          {p.erros_extra > 0 && <p className="text-xs" style={estiloSuave}>+ {p.erros_extra} erro(s) adicionais.</p>}
        </div>
      )}
      {p.total_linhas === 0 ? (
        <p className="text-sm" style={estiloSuave}>Nenhuma linha válida encontrada na fatura.</p>
      ) : (
        <>
          <Cards p={p} />
          <Tabela rotulo="Prévia da fatura" colunas={COLUNAS} linhas={p.linhas} idLinha={(l) => String(l.linha)}
                  alturaMax={420} />
          {p.total_linhas > linhasPrevia && (
            <p className="text-xs" style={estiloSuave}>Exibindo {linhasPrevia} de {p.total_linhas} linhas da prévia.</p>
          )}
        </>
      )}
    </div>
  )
}

function Acoes({ arquivo, previa, vencimento, conta, acao }: {
  arquivo: ArquivoLido; previa: PreviaFatura; vencimento: string; conta: string; acao: Acao
}) {
  const ocupado = acao.rodando !== null
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <button type="button" className={classeBotao} style={estiloPrimario}
                disabled={ocupado || !conta || !previa.pode_importar}
                onClick={() => acao.rodar("importar", async () => saidaDe(await importarFatura(arquivo, vencimento, conta)))}>
          Importar fatura
        </button>
        <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado || !conta}
                title="Reclassifica 'Inclusão de Pagamento' e 'Pag Fatura Boleto' que foram importados incorretamente como estornos."
                onClick={() => acao.rodar("corrigir", async () => {
                  const r = await corrigirPagamentosFatura(conta)
                  return saidaDe(r, r.corrigidos === 0)
                })}>
          🔧 Corrigir pagamentos
        </button>
        <ComConfirmacao rotulo="🗑️ Limpar fatura" sim="✅ Confirmar limpeza" desabilitado={ocupado || !conta}
                        pergunta={`⚠️ Isso apagará todos os lançamentos CSV da fatura com vencimento ${dataCompleta(vencimento)} do cartão selecionado. Após apagar, reimporte o CSV para recriar os dados corretamente.`}
                        aoConfirmar={() => acao.rodar("limpar", async () => {
                          const r = await limparFatura(conta, vencimento)
                          return saidaDe(r, r.apagados === 0)
                        })} />
      </div>
      {acao.rodando === "importar" && <p role="status" className="text-sm" style={estiloSuave}>Importando fatura…</p>}
      {acao.rodando === "corrigir" && <p role="status" className="text-sm" style={estiloSuave}>Corrigindo classificação dos pagamentos…</p>}
      {acao.rodando === "limpar" && <p role="status" className="text-sm" style={estiloSuave}>Apagando lançamentos…</p>}
    </div>
  )
}

function Fluxo({ tela, acao }: { tela: FaturaTela; acao: Acao }) {
  const [arquivo, setArquivo] = useState<ArquivoLido | null>(null)
  const [vencimento, setVencimento] = useState(tela.vencimento_padrao)
  const [conta, setConta] = useState(tela.contas[0]?.id ?? "")
  const [previa, setPrevia] = useState<PreviaFatura | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [lendo, setLendo] = useState(false)
  const pedido = useRef(0)
  const contaValida = tela.contas.some((c) => c.id === conta) ? conta : (tela.contas[0]?.id ?? "")

  /** Lê a prévia; só a resposta do último pedido vale (o usuário pode trocar a data no meio). */
  const prever = async (lido: ArquivoLido, venc?: string) => {
    const n = ++pedido.current
    setLendo(true)
    setErro(null)
    try {
      const p = await previaFatura(lido, venc)
      if (n !== pedido.current) return
      setPrevia(p)
      setVencimento(p.vencimento)
    } catch (e) {
      if (n !== pedido.current) return
      setPrevia(null)
      setErro(e instanceof Error ? e.message : String(e))
    } finally {
      if (n === pedido.current) setLendo(false)
    }
  }

  /** A leitura do arquivo também é um pedido: se o usuário escolher outro arquivo antes de ela
   *  terminar, a leitura antiga é descartada em vez de sobrescrever a escolha nova. */
  const escolher = async (f: File | undefined) => {
    const n = ++pedido.current
    setArquivo(null)
    setPrevia(null)
    setErro(null)
    if (!f) return
    if (f.size > tela.tamanho_maximo) {
      setErro(`O arquivo passa do limite de ${emMb(tela.tamanho_maximo)}.`)
      return
    }
    try {
      const lido = await lerArquivo(f)
      if (n !== pedido.current) return
      setArquivo(lido)
      await prever(lido)
    } catch (e) {
      if (n !== pedido.current) return
      setErro(e instanceof Error ? e.message : String(e))
    }
  }

  const trocarData = (v: string) => {
    if (!v) return
    setVencimento(v)
    if (arquivo) void prever(arquivo, v)
  }

  return (
    <div className="space-y-3">
      <label className="block text-sm">
        <span className="mb-1 block font-medium">Arquivo CSV da fatura</span>
        <input type="file" accept=".csv,text/csv" className="block text-sm"
               title="Modelo com Data de Compra, Nome no Cartão, Final do Cartão, Categoria, Descrição, Parcela e valores."
               onChange={(e) => void escolher(e.target.files?.[0])} />
      </label>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="block text-sm">
          <span className="mb-1 block font-medium">Vencimento da fatura</span>
          <input type="date" className={`${classeCampo} w-full`} style={estiloCampo} value={vencimento}
                 onChange={(e) => trocarData(e.target.value)} />
        </label>
        <div className="sm:col-span-2">
          {tela.contas.length > 0 ? (
            <label className="block text-sm">
              <span className="mb-1 block font-medium">Conta do cartão</span>
              <select className={`${classeCampo} w-full`} style={estiloCampo} value={contaValida}
                      onChange={(e) => setConta(e.target.value)}>
                {tela.contas.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
              </select>
            </label>
          ) : (
            <MostraRecado recado={{ tom: "alerta", texto: tela.aviso_sem_conta ?? "" }} />
          )}
        </div>
      </div>
      <MostraSaida saida={acao.saida} />
      {erro && <MostraRecado recado={{ tom: "negativo", texto: erro }} />}
      {!arquivo && !erro && (
        <p className="text-sm" style={estiloSuave}>Selecione uma fatura CSV para visualizar a prévia e importar.</p>
      )}
      {lendo && <p role="status" className="text-sm" style={estiloSuave}>Lendo a fatura…</p>}
      {arquivo && previa && (
        <>
          <Previa p={previa} linhasPrevia={tela.linhas_previa} />
          {previa.total_linhas > 0 && (
            <Acoes arquivo={arquivo} previa={previa} vencimento={vencimento} conta={contaValida} acao={acao} />
          )}
        </>
      )}
    </div>
  )
}

export function FaturaCartao() {
  const [versao, setVersao] = useState(0)
  const acao = useAcao(() => setVersao((v) => v + 1))
  return (
    <Bloco indice="01 · CSV · Controle · Cartão" titulo="Fatura do cartão"
           descricao="Revise vencimento, conta e lançamentos antes de publicar a fatura.">
      <Releitura buscar={buscarFatura} versao={versao}>{(tela) => <Fluxo tela={tela} acao={acao} />}</Releitura>
    </Bloco>
  )
}
