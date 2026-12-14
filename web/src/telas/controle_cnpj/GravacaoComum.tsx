import { useState, type ReactNode } from "react"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { useGravacaoLancamento, type TomGravacao } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { numeroDoCampo } from "@/telas/investimentos/editoresApi"
import { criarLancamentoCnpj } from "./api"
import { erroDoValor, SEM_CATEGORIA, type AoGravar } from "./gravacao"
import type { OpcoesCnpj } from "./tipos"

export function RecadoDaRecarga({ recado }: { recado: { tom: TomGravacao; texto: string } | null }) {
  if (!recado) return null
  return recado.tom === "ok"
    ? <p role="status" className="mb-3 text-sm" style={{ color: "var(--cor-positivo)" }}>{recado.texto}</p>
    : <p role="alert" className="mb-3 text-sm" style={{ color: "var(--cor-negativo)" }}>{recado.texto}</p>
}

/** Bloco recolhível das gravações (no Streamlit, um `st.expander`). */
export function Secao({ titulo, abertaInicial = false, children }: { titulo: string; abertaInicial?: boolean; children: ReactNode }) {
  const [aberta, setAberta] = useState(abertaInicial)
  return (
    <section className="mt-4 rounded-lg border p-3" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <button type="button" className="text-sm font-medium" aria-expanded={aberta} onClick={() => setAberta(!aberta)}>
        {aberta ? "▾" : "▸"} {titulo}
      </button>
      {aberta && <div className="mt-3 grid gap-3">{children}</div>}
    </section>
  )
}

export function Nota({ children }: { children: ReactNode }) {
  return <p className="text-xs" style={estiloSuave}>{children}</p>
}

/** Excluir não tem volta: o botão só libera depois da confirmação. */
export function Confirmacao({ texto, marcado, ocupado, aoMudar }: { texto: string; marcado: boolean; ocupado: boolean; aoMudar: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" checked={marcado} disabled={ocupado} onChange={(ev) => aoMudar(ev.target.checked)} />
      {texto}
    </label>
  )
}

/** Opções do seletor de categoria, com "Sem categoria" na frente (vazio = null na API). */
export function OpcoesCategoria({ o }: { o: OpcoesCnpj }) {
  return (
    <>
      <option value={SEM_CATEGORIA}>Sem categoria</option>
      {o.categorias.map((c) => <option key={c.codigo} value={c.codigo}>{c.nome}</option>)}
    </>
  )
}

/** "Novo lançamento manual" e "Nova conta a pagar ou a receber": o mesmo formulário da view. */
export function FormLancamentoCnpj({ o, previstoPadrao, aoGravar }: { o: OpcoesCnpj; previstoPadrao: boolean; aoGravar: AoGravar }) {
  const [tipo, setTipo] = useState<"saida" | "entrada">("saida")
  const [data, setData] = useState(o.data_padrao)
  const [valor, setValor] = useState("")
  const [descricao, setDescricao] = useState("")
  // Como a view: a categoria é obrigatória e começa na primeira do plano.
  const [categoria, setCategoria] = useState(o.categorias[0]?.codigo ?? "")
  const [situacao, setSituacao] = useState<"pago" | "previsto">(previstoPadrao ? "previsto" : "pago")
  const [repeticoes, setRepeticoes] = useState(1)
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento((msg, tom) => {
    setValor("")
    setDescricao("")
    aoGravar(msg, tom)
  })

  function salvar() {
    const v = numeroDoCampo(valor)
    const erro = erroDoValor(v, o.valor_maximo) ?? (categoria ? null : "Informe a categoria.") ?? (data ? null : "Informe a data.")
    if (erro || v === null) { setRecado({ tom: "erro", texto: erro ?? "Informe um valor maior que zero." }); return }
    void rodar(() => criarLancamentoCnpj({
      tipo, data, valor: v, descricao, categoria, situacao,
      repeticoes: situacao === "previsto" ? repeticoes : 1,
    }))
  }

  return (
    <form className="grid gap-3" onSubmit={(ev) => { ev.preventDefault(); salvar() }}>
      <fieldset disabled={ocupado} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="grid gap-1 text-sm">Tipo
          <select className={classeCampo} style={estiloCampo} value={tipo} onChange={(ev) => setTipo(ev.target.value as "saida" | "entrada")}>
            <option value="saida">Saída</option>
            <option value="entrada">Entrada</option>
          </select>
        </label>
        <label className="grid gap-1 text-sm">Data / vencimento
          <input type="date" className={classeCampo} style={estiloCampo} value={data} onChange={(ev) => setData(ev.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">Valor (R$)
          <input inputMode="decimal" className={classeCampo} style={estiloCampo} value={valor} onChange={(ev) => setValor(ev.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">Descrição
          <input className={classeCampo} style={estiloCampo} maxLength={300} value={descricao} onChange={(ev) => setDescricao(ev.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">Categoria
          <select className={classeCampo} style={estiloCampo} value={categoria} onChange={(ev) => setCategoria(ev.target.value)}>
            {o.categorias.map((c) => <option key={c.codigo} value={c.codigo}>{c.nome}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm" title="Previsto: conta a pagar ou a receber, com a data como vencimento.">Situação
          <select className={classeCampo} style={estiloCampo} value={situacao} onChange={(ev) => setSituacao(ev.target.value as "pago" | "previsto")}>
            <option value="pago">Pago</option>
            <option value="previsto">Previsto</option>
          </select>
        </label>
        <label className="grid gap-1 text-sm" title="Só para previsto.">Repetir todo mês (vezes)
          <input type="number" min={1} max={o.max_repeticoes} className={classeCampo} style={estiloCampo}
                 disabled={situacao !== "previsto"} value={situacao === "previsto" ? repeticoes : 1}
                 onChange={(ev) => setRepeticoes(Math.min(o.max_repeticoes, Math.max(1, Math.trunc(Number(ev.target.value)) || 1)))} />
        </label>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>
          {ocupado ? "Salvando…" : "Salvar lançamento"}
        </button>
        <RecadoDoEditor recado={recado} />
      </div>
    </form>
  )
}
