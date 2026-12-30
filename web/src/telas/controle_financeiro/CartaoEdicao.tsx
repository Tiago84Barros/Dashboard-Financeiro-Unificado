import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { dataCompleta, moeda } from "@/lib/format"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { numeroDoCampo } from "@/telas/investimentos/editoresApi"
import { buscarOpcoesCartao, categorizarCartao, editarLancamentoCartao } from "./api"
import { pelaIdentidade } from "./EditarLancamento"
import type { LancamentoCartao, LinhaARevisarCartao, OpcoesCartao } from "./tipos"
import { type TomGravacao, type TravaGravacao, useGravacaoLancamento } from "./useGravacaoLancamento"

/** Recado depois de gravar; `tom` "erro" quando só parte do pedido foi gravada. */
type AoGravarCartao = (mensagem: string, tom: TomGravacao) => void

export const MSG_EDICAO_CARTAO =
  "Edite os campos e clique em Salvar alterações. O valor é a magnitude da compra (o sinal original é preservado). " +
  "Tipo, Recorrência, Final e Valor fatura recalculam sozinhos."
export const MSG_SEM_LANCAMENTO_CARTAO = "Nenhum lançamento desta tabela pode ser editado aqui."
export const MSG_ESCOLHA_CATEGORIA = "Escolha uma categoria (≠ “A revisar”) em pelo menos uma linha."
const SEM = ""

type ComId = LancamentoCartao & { id: string | number }

const rotuloLancamento = (l: ComId) => {
  const dia = l.compra ?? l.vencimento
  return `${dia ? dataCompleta(dia) : "data N/D"} · ${l.descricao || "sem descrição"} · ${moeda(l.valor_fatura)}`
}

function Formulario({ l, o, aoGravar, trava }: { l: ComId; o: OpcoesCartao; aoGravar: AoGravarCartao; trava?: TravaGravacao }) {
  const e = l.edicao
  const [descricao, setDescricao] = useState(e.descricao)
  const [valor, setValor] = useState(e.valor === null ? "" : String(e.valor))
  const [vencimento, setVencimento] = useState(l.vencimento ?? "")
  const [compra, setCompra] = useState(l.compra ?? "")
  const [categoria, setCategoria] = useState(pelaIdentidade(o.categorias, e.categoria_id, l.categoria)?.id ?? SEM)
  const [conta, setConta] = useState(pelaIdentidade(o.cartoes, e.conta_id, e.conta)?.id ?? SEM)
  const [parcelaAtual, setParcelaAtual] = useState(String(e.parcela_atual))
  const [parcelaTotal, setParcelaTotal] = useState(String(e.parcela_total))
  const [status, setStatus] = useState(e.status)
  const { ocupado, gravando, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar, trava)
  const statusOpcoes = o.status.includes(e.status) ? o.status : [...o.status, e.status]

  function salvar() {
    const erro = (texto: string) => setRecado({ tom: "erro", texto })
    if (!descricao.trim()) return erro("Informe a descrição.")
    const n = numeroDoCampo(valor)
    if (n === null || n < 0) return erro("Informe um valor válido (a magnitude, sem sinal).")
    if (n > o.valor_maximo) return erro(`Valor acima do teto de ${moeda(o.valor_maximo)}: confira a digitação.`)
    if (!vencimento) return erro("O vencimento é obrigatório.")
    if (!conta) return erro("Escolha o cartão.")
    const atual = Number(parcelaAtual)
    const total = Number(parcelaTotal)
    if (!Number.isInteger(atual) || !Number.isInteger(total) || atual < 1 || total < 1 || atual > 999 || total > 999) {
      return erro("Parcelas: números inteiros de 1 a 999.")
    }
    if (atual > total) return erro("A parcela atual não pode passar do total de parcelas.")
    void rodar(() => editarLancamentoCartao({
      id: String(l.id), descricao: descricao.trim(), valor: n, vencimento, compra: compra || null,
      categoria_id: categoria || null, conta_id: conta, parcela_atual: atual, parcela_total: total, status,
    }))
  }

  return (
    <form aria-label="Editar lançamento do cartão" className="grid gap-3" onSubmit={(ev) => { ev.preventDefault(); salvar() }}>
      <fieldset disabled={ocupado} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="grid gap-1 text-sm sm:col-span-2">
          Descrição
          <input className={classeCampo} style={estiloCampo} maxLength={500} value={descricao} onChange={(ev) => setDescricao(ev.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Valor (R$)
          <input type="number" step="0.01" min="0" className={classeCampo} style={estiloCampo} value={valor}
                 onChange={(ev) => setValor(ev.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Status
          <select className={classeCampo} style={estiloCampo} value={status} onChange={(ev) => setStatus(ev.target.value)}>
            {statusOpcoes.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Vencimento
          <input type="date" className={classeCampo} style={estiloCampo} value={vencimento} onChange={(ev) => setVencimento(ev.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Compra
          <input type="date" className={classeCampo} style={estiloCampo} value={compra} onChange={(ev) => setCompra(ev.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Categoria
          <select className={classeCampo} style={estiloCampo} value={categoria} onChange={(ev) => setCategoria(ev.target.value)}>
            <option value={SEM}>Sem categoria</option>
            {o.categorias.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Cartão
          <select className={classeCampo} style={estiloCampo} value={conta} onChange={(ev) => setConta(ev.target.value)}>
            <option value={SEM}>Escolha o cartão</option>
            {o.cartoes.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Parcela atual
          <input type="number" min="1" max="999" step="1" className={classeCampo} style={estiloCampo} value={parcelaAtual}
                 onChange={(ev) => setParcelaAtual(ev.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Total de parcelas
          <input type="number" min="1" max="999" step="1" className={classeCampo} style={estiloCampo} value={parcelaTotal}
                 onChange={(ev) => setParcelaTotal(ev.target.value)} />
        </label>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={ocupado} className={classeBotao} style={estiloPrimario}>
          {gravando ? "Salvando…" : "Salvar alterações"}
        </button>
      </div>
      <RecadoDoEditor recado={recado} />
    </form>
  )
}

function PainelEdicao({ linhas, o, aoGravar, trava }: { linhas: ComId[]; o: OpcoesCartao; aoGravar: AoGravarCartao; trava?: TravaGravacao }) {
  const [id, setId] = useState(String(linhas[0].id))
  const l = linhas.find((m) => String(m.id) === id) ?? linhas[0]
  return (
    <div className="grid gap-3">
      <p className="text-xs" style={estiloSuave}>{MSG_EDICAO_CARTAO}</p>
      <label className="grid gap-1 text-sm">
        Lançamento
        <select className={classeCampo} style={estiloCampo} value={String(l.id)} disabled={trava?.ocupado} onChange={(ev) => setId(ev.target.value)}>
          {linhas.map((m) => <option key={String(m.id)} value={String(m.id)}>{rotuloLancamento(m)}</option>)}
        </select>
      </label>
      {/* `key`: trocar de lançamento recomeça os campos com os dados dele. */}
      <Formulario key={String(l.id)} l={l} o={o} aoGravar={aoGravar} trava={trava} />
    </div>
  )
}

/** Edição de um lançamento da tabela detalhada, com os campos do editor da fatura do Streamlit. */
export function EditarLancamentoCartao({ linhas, aoGravar, trava }: {
  linhas: LancamentoCartao[]; aoGravar: AoGravarCartao; trava?: TravaGravacao
}) {
  const comId = linhas.filter((l): l is ComId => l.id !== null && l.id !== "")
  return (
    <CarregaDados discreto chave="opcoes-cartao" buscar={buscarOpcoesCartao}>
      {(o) => {
        if (o.aviso_sem_cartao) return <p className="text-sm" style={estiloSuave}>{o.aviso_sem_cartao}</p>
        if (comId.length === 0) return <p className="text-sm" style={estiloSuave}>{MSG_SEM_LANCAMENTO_CARTAO}</p>
        return <PainelEdicao linhas={comId} o={o} aoGravar={aoGravar} trava={trava} />
      }}
    </CarregaDados>
  )
}

type ARevisar = LinhaARevisarCartao & { id: string | number }
interface Escolha { categoria: string; criarRegra: boolean }

function PainelCategorizar({ linhas, o, aoGravar, trava }: {
  linhas: ARevisar[]; o: OpcoesCartao; aoGravar: AoGravarCartao; trava?: TravaGravacao
}) {
  const [escolhas, setEscolhas] = useState<Record<string, Escolha>>({})
  const { ocupado, gravando, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar, trava)
  const escolha = (id: string): Escolha => escolhas[id] ?? { categoria: SEM, criarRegra: true }
  const mudar = (id: string, parte: Partial<Escolha>) => setEscolhas((atual) => ({ ...atual, [id]: { ...escolha(id), ...parte } }))

  function salvar() {
    const itens = linhas
      .map((l) => ({ id: String(l.id), ...escolha(String(l.id)) }))
      .filter((i) => i.categoria !== SEM)
      .map((i) => ({ id: i.id, categoria: i.categoria, criar_regra: i.criarRegra }))
    if (itens.length === 0) return setRecado({ tom: "erro", texto: MSG_ESCOLHA_CATEGORIA })
    void rodar(() => categorizarCartao({ itens }))
  }

  return (
    <form aria-label="Categorizar lançamentos" className="grid gap-3" onSubmit={(ev) => { ev.preventDefault(); salvar() }}>
      <fieldset disabled={ocupado} className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr style={estiloSuave}>
              <th className="px-2 py-1 text-left font-medium">Compra</th>
              <th className="px-2 py-1 text-left font-medium">Estabelecimento</th>
              <th className="px-2 py-1 text-right font-medium">Valor (R$)</th>
              <th className="px-2 py-1 text-left font-medium">Categoria</th>
              <th className="px-2 py-1 text-center font-medium">Criar regra</th>
            </tr>
          </thead>
          <tbody>
            {linhas.map((l) => {
              const id = String(l.id)
              const e = escolha(id)
              const nome = l.descricao || "sem descrição"
              return (
                <tr key={id} className="border-t" style={{ borderColor: "var(--borda)" }}>
                  <td className="px-2 py-1">{l.compra ? dataCompleta(l.compra) : "—"}</td>
                  <td className="px-2 py-1">{nome}</td>
                  <td className="px-2 py-1 text-right">{moeda(l.valor)}</td>
                  <td className="px-2 py-1">
                    <select aria-label={`Categoria de ${nome}`} className={classeCampo} style={estiloCampo} value={e.categoria}
                            onChange={(ev) => mudar(id, { categoria: ev.target.value })}>
                      <option value={SEM}>{o.rotulo_revisao}</option>
                      {o.categorias_revisao.map((c) => <option key={c} value={c}>{c}</option>)}
                    </select>
                  </td>
                  <td className="px-2 py-1 text-center">
                    <input type="checkbox" aria-label={`Criar regra para ${nome}`} checked={e.criarRegra}
                           title="Aprende estabelecimento → categoria para as próximas faturas."
                           onChange={(ev) => mudar(id, { criarRegra: ev.target.checked })} />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={ocupado} className={classeBotao} style={estiloPrimario}>
          {gravando ? "Salvando…" : "Salvar categorizações"}
        </button>
      </div>
      <RecadoDoEditor recado={recado} />
    </form>
  )
}

/**
 * Lançamentos "A revisar" (o importador não reconheceu o estabelecimento): o usuário escolhe a categoria e, com
 * "criar regra", as próximas faturas desse estabelecimento entram nela. Vale para a fatura toda, não só o filtro.
 */
export function CategorizarCartao({ total, linhas, aoGravar, trava }: {
  total: number; linhas: LinhaARevisarCartao[]; aoGravar: AoGravarCartao; trava?: TravaGravacao
}) {
  const comId = linhas.filter((l): l is ARevisar => l.id !== null && l.id !== "")
  return (
    <section aria-label="Lançamentos a categorizar" className="mb-4 rounded-md border px-4 py-3"
             style={{ borderColor: "var(--cor-alerta)", background: "color-mix(in srgb, var(--cor-alerta) 10%, transparent)" }}>
      <p className="mb-3 text-sm">
        <strong style={{ color: "var(--cor-alerta)" }}>🏷️ {total} lançamento(s) a categorizar</strong>
        <span style={estiloSuave}> — o importador não reconheceu o estabelecimento. Escolha a categoria e, se marcar “criar regra”, as próximas faturas desse estabelecimento entram nela automaticamente.</span>
      </p>
      {comId.length > 0 && (
        <CarregaDados discreto chave="opcoes-cartao" buscar={buscarOpcoesCartao}>
          {(o) => <PainelCategorizar linhas={comId} o={o} aoGravar={aoGravar} trava={trava} />}
        </CarregaDados>
      )}
    </section>
  )
}
