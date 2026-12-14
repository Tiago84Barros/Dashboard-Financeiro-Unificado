/**
 * 🔁 Atualização de dados → 💳 Controle Financeiro → 02 Extrato bancário.
 *
 * O mesmo fluxo do Streamlit (`views/bank_statement_upload.py`): escolher o
 * banco e o PDF, revisar descrição, direção, valor e categoria de cada
 * movimento, conferir a conciliação (pares com lançamentos manuais e o saldo
 * do banco) e só então importar. A API relê o PDF a cada pedido e aplica as
 * edições com as funções do Streamlit (`core`); a tela só guarda o que a
 * pessoa mudou e formata.
 */
import { useEffect, useRef, useState } from "react"
import { KpiCard } from "@/kit/KpiCard"
import { dataCompleta, moeda } from "@/lib/format"
import type { Tom } from "@/types"
import { type Acao, useAcao } from "./acoes"
import {
  type ArquivoLido, type PedidoExtrato, buscarExtrato, conciliarExtrato, importarExtrato, previaExtrato,
} from "./api"
import { emMb, lerArquivo } from "./arquivo"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "./estilos"
import { Releitura } from "./Releitura"
import type {
  ConciliacaoExtrato, ConferenciaPrevia, ConferenciaSalva, Direcao, ExtratoTela, PreviaExtrato,
} from "./tipos"
import { Bloco, MostraRecado, MostraSaida } from "./ui"

/** Espera depois da última edição antes de pedir a conciliação de novo. */
const ESPERA_MS = 300

/** Uma linha como a pessoa a deixou; o valor fica em texto enquanto ela digita. */
interface LinhaEditada { descricao: string; direcao: Direcao; valor: string; categoria: string }

/** Conciliação pronta para um pedido (`chave`): o resultado ou o erro da API. */
interface Conciliada { chave: string; resultado: ConciliacaoExtrato | null; erro: string | null }

const mensagem = (e: unknown) => (e instanceof Error ? e.message : String(e))

function Cards({ p }: { p: PreviaExtrato }) {
  const r = p.resumo
  const cards: [string, string, string, string, Tom][] = [
    ["arquivo", "Arquivo", p.arquivo.slice(0, 24), `${r.movimentos} movimento(s) lido(s)`, "texto"],
    ["entradas", "Entradas", moeda(r.total_entradas), `${r.entradas} movimento(s)`, "positivo"],
    ["saidas", "Saídas", moeda(r.total_saidas), `${r.saidas} movimento(s)`, "negativo"],
    ["pendentes", "Pendentes", String(r.pendentes), `${r.classificados} classificados`,
     r.pendentes > 0 ? "alerta" : "texto"],
  ]
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map(([id, titulo, valor, detalhe, tom], i) => (
        <KpiCard key={id} id={`extrato-${id}`} titulo={titulo} valor={valor} detalhe={detalhe} tom={tom}
                 atrasoMs={i * 40} />
      ))}
    </div>
  )
}

function Editor({ p, linhas, mudar }: {
  p: PreviaExtrato; linhas: LinhaEditada[]; mudar: (i: number, campo: Partial<LinhaEditada>) => void
}) {
  const th = "px-2 py-1 text-left text-xs font-semibold"
  return (
    <div className="max-h-[480px] overflow-auto rounded-md border" style={{ borderColor: "var(--borda)" }}>
      <table aria-label="Prévia do extrato" className="w-full text-sm">
        <thead className="sticky top-0" style={{ background: "var(--cartao)" }}>
          <tr>
            <th className={th}>Data</th><th className={th}>Tipo banco</th><th className={th}>Descrição</th>
            <th className={th}>Direção</th><th className={th}>Categoria</th>
            <th className={`${th} text-right`}>Valor (R$)</th>
          </tr>
        </thead>
        <tbody>
          {p.linhas.map((l, i) => {
            const e = linhas[i]
            if (!e) return null
            const n = i + 1
            return (
              <tr key={l.indice} className="border-t" style={{ borderColor: "var(--borda)" }}>
                <td className="whitespace-nowrap px-2 py-1">{dataCompleta(l.data)}</td>
                <td className="px-2 py-1" style={estiloSuave}>{l.tipo_banco}</td>
                <td className="px-2 py-1">
                  <input aria-label={`Descrição da linha ${n}`} className={`${classeCampo} w-full min-w-48`}
                         style={estiloCampo} value={e.descricao} maxLength={1000}
                         onChange={(ev) => mudar(i, { descricao: ev.target.value })} />
                </td>
                <td className="px-2 py-1">
                  <select aria-label={`Direção da linha ${n}`} className={classeCampo} style={estiloCampo}
                          value={e.direcao} onChange={(ev) => mudar(i, { direcao: ev.target.value as Direcao })}>
                    <option value="entrada">entrada</option>
                    <option value="saida">saida</option>
                  </select>
                </td>
                <td className="px-2 py-1">
                  <select aria-label={`Categoria da linha ${n}`} className={`${classeCampo} w-full`} style={estiloCampo}
                          value={e.categoria} onChange={(ev) => mudar(i, { categoria: ev.target.value })}>
                    {p.categorias.map((c) => <option key={c} value={c}>{c}</option>)}
                  </select>
                </td>
                <td className="px-2 py-1">
                  <input aria-label={`Valor da linha ${n}`} type="number" step="0.01" inputMode="decimal"
                         className={`${classeCampo} w-32 text-right`} style={estiloCampo} value={e.valor}
                         onChange={(ev) => mudar(i, { valor: ev.target.value })} />
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Conferencia({ c }: { c: ConferenciaPrevia }) {
  const cards: [string, string, string, string, Tom][] = [
    ["banco", "Saldo do banco", moeda(c.saldo_extrato), `em ${dataCompleta(c.data_saldo)}`, "neutro"],
    ["app", "Saldo do app após importar", moeda(c.saldo_projetado),
     `hoje ${moeda(c.saldo_app)} + ${moeda(c.a_lancar)} desta importação`, "invest"],
    ["diferenca", "Diferença", moeda(c.diferenca), "banco − app", c.fecha ? "positivo" : "negativo"],
  ]
  const recado = c.fecha
    ? { tom: "positivo" as Tom, texto: "O saldo do app fecha com o do banco nesta data." }
    : c.explicada_por_pendentes
      ? { tom: "alerta" as Tom, texto: `A diferença é exatamente o total dos movimentos sem categoria (${moeda(c.pendente)}): eles ficam fora do saldo até serem classificados.` }
      : { tom: "alerta" as Tom, texto: `Diferença de ${moeda(c.diferenca)} até ${dataCompleta(c.data_saldo)}: algum lançamento falta ou sobra no app. Causas comuns: lançamento manual em outra conta ou com valor diferente do banco, movimento sem categoria (${moeda(c.pendente)} nesta importação), valor lido errado pelo OCR, ou saldo inicial da conta desatualizado.` }
  return (
    <div className="space-y-2" data-testid="extrato-conferencia">
      <div className="grid gap-3 sm:grid-cols-3">
        {cards.map(([id, titulo, valor, detalhe, tom]) => (
          <KpiCard key={id} id={`extrato-conf-${id}`} titulo={titulo} valor={valor} detalhe={detalhe} tom={tom} />
        ))}
      </div>
      <MostraRecado recado={recado} />
    </div>
  )
}

function Conciliacao({ conc, desmarcados, alternar }: {
  conc: Conciliada | null; desmarcados: number[]; alternar: (indice: number) => void
}) {
  if (!conc) return <p role="status" className="text-sm" style={estiloSuave}>Conferindo a conciliação…</p>
  if (conc.erro) return <MostraRecado recado={{ tom: "negativo", texto: conc.erro }} />
  const r = conc.resultado
  if (!r) return null
  if (!r.ok) return <MostraRecado recado={{ tom: "info", texto: r.aviso }} />
  return (
    <div className="space-y-2" data-testid="extrato-conciliacao">
      <p className="text-sm" style={estiloSuave}>
        Conta conciliada: <strong>{r.conta}</strong> — só lançamentos manuais desta conta entram na busca por par.
      </p>
      {r.ja_importados.length > 0 && (
        <MostraRecado recado={{ tom: "info", texto: `${r.ja_importados.length} linha(s) deste extrato já foram importadas antes e serão ignoradas.` }} />
      )}
      {r.vinculos.length > 0 ? (
        <fieldset className="space-y-1">
          <legend className="text-sm">
            <strong>{r.vinculos.length} movimento(s) já lançado(s) à mão.</strong> Marcado: o movimento se vincula ao
            lançamento existente e não cria outro; se o lançamento era previsto (conta a pagar/receber), recebe a
            baixa na data do banco. Desmarcado: vira lançamento novo.
          </legend>
          {r.vinculos.map((v) => (
            <label key={v.indice} className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={!desmarcados.includes(v.indice)}
                     onChange={() => alternar(v.indice)} />
              <span>
                {dataCompleta(v.data_movimento)} · {v.descricao_movimento} · {moeda(v.valor_movimento)}
                {"  ↔  "}{v.previsto ? "previsto, vence" : "manual"} {dataCompleta(v.data)} · {v.descricao} ({v.forca})
              </span>
            </label>
          ))}
        </fieldset>
      ) : (
        <p className="text-sm" style={estiloSuave}>
          Nenhum movimento deste extrato tem par entre os lançamentos manuais da conta (mesmo valor, até{" "}
          {r.janela_dias} dias de diferença).
        </p>
      )}
      {r.conferencia && <Conferencia c={r.conferencia} />}
    </div>
  )
}

function UltimasConferencias({ lista }: { lista: ConferenciaSalva[] | null }) {
  if (lista === null) {
    return <p className="text-sm" style={estiloSuave}>As últimas conferências de saldo não puderam ser lidas agora.</p>
  }
  if (lista.length === 0) return null
  return (
    <div className="space-y-1" data-testid="extrato-ultimas-conferencias">
      <h4 className="font-semibold">Últimas conferências de saldo</h4>
      <p className="text-xs" style={estiloSuave}>
        A diferença é recalculada agora: classificar um pendente ou corrigir um lançamento manual muda o resultado.
      </p>
      <ul className="space-y-1 text-sm">
        {lista.map((c, i) => (
          <li key={`${c.conta}|${c.data_saldo}|${i}`}>
            {c.fecha ? "✅" : "⚠️"} {dataCompleta(c.data_saldo)} · {c.conta} · banco {moeda(c.saldo_extrato)} · app{" "}
            {moeda(c.saldo_app)}{!c.fecha && ` · diferença ${moeda(c.diferenca)}`}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** O pedido que a API recebe, ou o número da primeira linha com valor que não é número. */
function montarPedido(arquivo: ArquivoLido, banco: string, linhas: LinhaEditada[], dataSaldo: string,
                      valorSaldo: string): PedidoExtrato | { linhaInvalida: number } | { saldoInvalido: true } {
  const edicoes = []
  for (const [i, l] of linhas.entries()) {
    const valor = Number(l.valor)
    if (l.valor.trim() === "" || !Number.isFinite(valor)) return { linhaInvalida: i + 1 }
    edicoes.push({ descricao: l.descricao, direcao: l.direcao, valor, categoria: l.categoria })
  }
  const saldo = valorSaldo.trim() === "" ? null : Number(valorSaldo)
  if (saldo !== null && !Number.isFinite(saldo)) return { saldoInvalido: true }
  return { ...arquivo, banco, edicoes, data_saldo: dataSaldo || null, valor_saldo: saldo }
}

function Fluxo({ tela, acao }: { tela: ExtratoTela; acao: Acao }) {
  const [banco, setBanco] = useState(tela.bancos[0] ?? "")
  const [campoArquivo, setCampoArquivo] = useState(0)
  const [arquivo, setArquivo] = useState<ArquivoLido | null>(null)
  const [previa, setPrevia] = useState<PreviaExtrato | null>(null)
  const [linhas, setLinhas] = useState<LinhaEditada[]>([])
  const [dataSaldo, setDataSaldo] = useState("")
  const [valorSaldo, setValorSaldo] = useState("")
  const [desmarcados, setDesmarcados] = useState<number[]>([])
  // Sobe quando a importação é recusada: a conciliação é refeita e a pessoa confere os pares de novo.
  const [rodada, setRodada] = useState(0)
  const [conc, setConc] = useState<Conciliada | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [lendo, setLendo] = useState(false)
  const pedido = useRef(0)
  const pedidoConc = useRef(0)

  const limpar = () => {
    setArquivo(null)
    setPrevia(null)
    setLinhas([])
    setDesmarcados([])
    setConc(null)
  }

  /** Lê a prévia; só a resposta do último pedido vale (a pessoa pode trocar o banco no meio). */
  const prever = async (lido: ArquivoLido, nomeBanco: string) => {
    const n = ++pedido.current
    setLendo(true)
    setErro(null)
    try {
      const p = await previaExtrato(lido, nomeBanco)
      if (n !== pedido.current) return
      setPrevia(p)
      setLinhas(p.linhas.map((l) => ({
        descricao: l.descricao, direcao: l.direcao, valor: String(l.valor), categoria: l.categoria,
      })))
      setDataSaldo(p.saldo_detectado.data ?? p.resumo.periodo_fim ?? "")
      setValorSaldo(p.saldo_detectado.valor === null ? "" : String(p.saldo_detectado.valor))
      setDesmarcados([])
      setConc(null)
    } catch (e) {
      if (n !== pedido.current) return
      setPrevia(null)
      setErro(mensagem(e))
    } finally {
      if (n === pedido.current) setLendo(false)
    }
  }

  /** A leitura do arquivo também é um pedido: um arquivo novo descarta a leitura do anterior. */
  const escolher = async (f: File | undefined) => {
    const n = ++pedido.current
    limpar()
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
      await prever(lido, banco)
    } catch (e) {
      if (n !== pedido.current) return
      setErro(mensagem(e))
    }
  }

  const trocarBanco = (novo: string) => {
    setBanco(novo)
    if (arquivo) void prever(arquivo, novo)
  }

  const mudar = (i: number, campo: Partial<LinhaEditada>) =>
    setLinhas((atual) => atual.map((l, j) => (j === i ? { ...l, ...campo } : l)))

  const alternar = (indice: number) =>
    setDesmarcados((atual) => (atual.includes(indice) ? atual.filter((x) => x !== indice) : [...atual, indice]))

  const montado = arquivo && previa && linhas.length > 0
    ? montarPedido(arquivo, banco, linhas, dataSaldo, valorSaldo) : null
  const pedidoPronto = montado && "edicoes" in montado ? montado : null
  // A chave junta tudo o que muda a conciliação; o efeito a relê inteira.
  const chave = pedidoPronto ? JSON.stringify({ pedido: pedidoPronto, desmarcar: desmarcados, rodada }) : null

  useEffect(() => {
    if (!chave) return
    const n = ++pedidoConc.current
    const espera = setTimeout(() => {
      const { pedido: corpo, desmarcar } = JSON.parse(chave) as { pedido: PedidoExtrato; desmarcar: number[] }
      conciliarExtrato(corpo, desmarcar).then(
        (resultado) => { if (n === pedidoConc.current) setConc({ chave, resultado, erro: null }) },
        (e: unknown) => { if (n === pedidoConc.current) setConc({ chave, resultado: null, erro: mensagem(e) }) },
      )
    }, ESPERA_MS)
    return () => clearTimeout(espera)
  }, [chave])

  // Só vale a conciliação do pedido que está na tela: a importação manda os pares que ela mostrou.
  const concAtual = conc && conc.chave === chave ? conc : null
  const ocupado = acao.rodando !== null
  const podeImportar = !!pedidoPronto && !!previa?.pode_importar && !tela.mock && concAtual !== null && !ocupado

  const importar = () => {
    if (!pedidoPronto || !concAtual) return
    const r = concAtual.resultado
    const vincular = r?.ok ? r.vinculos.filter((v) => v.marcado).map((v) => v.indice) : []
    const assinatura = r?.ok ? r.assinatura : null
    void acao.rodar("importar", async () => {
      let resposta
      try {
        resposta = await importarExtrato(pedidoPronto, vincular, assinatura)
      } catch (e) {
        // Recusada (pares mudaram, banco fora): a conciliação é refeita antes de tentar de novo.
        setRodada((k) => k + 1)
        throw e
      }
      if (resposta.ok) {
        // Importado: o arquivo sai da tela, para não ser importado de novo por engano.
        limpar()
        setCampoArquivo((k) => k + 1)
      }
      return { tom: resposta.ok ? "positivo" : "negativo", mensagem: resposta.mensagem }
    })
  }

  const r = previa?.resumo
  return (
    <div className="space-y-3">
      {tela.mock && tela.aviso_mock && <MostraRecado recado={{ tom: "alerta", texto: tela.aviso_mock }} />}
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="block text-sm">
          <span className="mb-1 block font-medium">Banco do extrato</span>
          <select className={`${classeCampo} w-full`} style={estiloCampo} value={banco}
                  onChange={(e) => trocarBanco(e.target.value)}>
            {tela.bancos.map((b) => <option key={b} value={b}>{b}</option>)}
          </select>
        </label>
        <label className="block text-sm sm:col-span-2">
          <span className="mb-1 block font-medium">Arquivo PDF do extrato</span>
          <input key={campoArquivo} type="file" accept=".pdf,application/pdf" className="block text-sm"
                 onChange={(e) => void escolher(e.target.files?.[0])} />
        </label>
      </div>
      <MostraSaida saida={acao.saida} />
      {erro && <MostraRecado recado={{ tom: "negativo", texto: erro }} />}
      {!arquivo && !erro && (
        <p className="text-sm" style={estiloSuave}>Selecione um PDF para visualizar a prévia antes de gravar.</p>
      )}
      {lendo && <p role="status" className="text-sm" style={estiloSuave}>Lendo o extrato…</p>}
      {arquivo && previa && r && (
        <div className="space-y-3" data-testid="extrato-previa">
          {previa.erros.map((e, i) => <MostraRecado key={i} recado={{ tom: "negativo", texto: e }} />)}
          {previa.aviso && <MostraRecado recado={{ tom: "alerta", texto: previa.aviso }} />}
          {previa.linhas.length > 0 && (
            <>
              <Cards p={previa} />
              {r.periodo_inicio && r.periodo_fim && (
                <p className="text-sm" style={estiloSuave}>
                  Período identificado: {dataCompleta(r.periodo_inicio)} a {dataCompleta(r.periodo_fim)}.
                </p>
              )}
              <p className="text-xs" style={estiloSuave}>
                Revise antes de salvar — você pode editar Descrição, Direção, Valor e Categoria.
              </p>
              <Editor p={previa} linhas={linhas} mudar={mudar} />
              {montado && "linhaInvalida" in montado && (
                <MostraRecado recado={{ tom: "negativo", texto: `Confira o valor da linha ${montado.linhaInvalida}: ele precisa ser um número.` }} />
              )}
              <h4 className="font-semibold">🔗 Conciliação</h4>
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-sm">
                  <span className="mb-1 block font-medium">Data do saldo final</span>
                  <input type="date" className={`${classeCampo} w-full`} style={estiloCampo} value={dataSaldo}
                         onChange={(e) => setDataSaldo(e.target.value)} />
                </label>
                <label className="block text-sm">
                  <span className="mb-1 block font-medium">Saldo final do extrato (R$)</span>
                  <input type="number" step="0.01" inputMode="decimal" className={`${classeCampo} w-full`}
                         style={estiloCampo} value={valorSaldo} onChange={(e) => setValorSaldo(e.target.value)} />
                </label>
              </div>
              <p className="text-xs" style={estiloSuave}>
                {previa.saldo_detectado.valor !== null
                  ? "Saldo lido do próprio extrato. O OCR pode errar centavos: confira com o PDF."
                  : "O extrato não trouxe saldo legível. Digite o saldo final do período para conferir se o app fecha com o banco."}
              </p>
              {montado && "saldoInvalido" in montado && (
                <MostraRecado recado={{ tom: "negativo", texto: "Confira o saldo final: ele precisa ser um número." }} />
              )}
              {pedidoPronto && <Conciliacao conc={concAtual} desmarcados={desmarcados} alternar={alternar} />}
              <button type="button" className={`${classeBotao} w-full`} style={estiloPrimario}
                      disabled={!podeImportar} onClick={importar}>
                Importar extrato
              </button>
              {acao.rodando === "importar" && (
                <p role="status" className="text-sm" style={estiloSuave}>Importando extrato…</p>
              )}
            </>
          )}
        </div>
      )}
      <UltimasConferencias lista={tela.conferencias} />
    </div>
  )
}

export function ExtratoBancario() {
  const [versao, setVersao] = useState(0)
  const acao = useAcao(() => setVersao((v) => v + 1))
  return (
    <Bloco indice="02 · PDF · Controle · Movimentos" titulo="Extrato bancário"
           descricao="Confira direção, valor e categoria de cada movimento antes da importação.">
      <Releitura buscar={buscarExtrato} versao={versao}>{(tela) => <Fluxo tela={tela} acao={acao} />}</Releitura>
    </Bloco>
  )
}
