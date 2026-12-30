import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { moeda } from "@/lib/format"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { numeroDoCampo } from "@/telas/investimentos/editoresApi"
import { buscarOpcoesLancamento, criarLancamento } from "./api"
import type { OpcoesLancamento, TipoNovoLancamento } from "./tipos"
import { useGravacaoLancamento } from "./useGravacaoLancamento"

function Formulario({ o, aoGravar }: { o: OpcoesLancamento; aoGravar: () => void }) {
  const [tipo, setTipo] = useState<TipoNovoLancamento>(o.tipos[0]?.valor ?? "saida")
  const opcoesCategoria = o.categorias[tipo]?.opcoes ?? []
  const semBanco = o.categorias[tipo]?.sem_banco ?? []
  const [categoria, setCategoria] = useState("")
  const [data, setData] = useState(o.data_padrao)
  const [valor, setValor] = useState("")
  const [descricao, setDescricao] = useState("")
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(() => {
    setValor("")
    setDescricao("")
    aoGravar()
  })

  const categoriaValida = opcoesCategoria.some((c) => c.id === categoria) ? categoria : (opcoesCategoria[0]?.id ?? "")
  const semConta = o.conta_padrao === null

  function salvar() {
    const n = numeroDoCampo(valor)
    if (n === null || n <= 0) return setRecado({ tom: "erro", texto: "Informe um valor maior que zero." })
    if (n > o.valor_maximo) return setRecado({ tom: "erro", texto: `Valor acima do teto de ${moeda(o.valor_maximo)}: confira a digitação.` })
    if (!categoriaValida) return setRecado({ tom: "erro", texto: "Informe a categoria." })
    if (!data) return setRecado({ tom: "erro", texto: "Informe a data." })
    void rodar(() => criarLancamento({ tipo, categoria_id: categoriaValida, data, valor: n, descricao: descricao.trim() }))
  }

  return (
    <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); salvar() }}>
      <p className="text-xs" style={estiloSuave}>{o.aviso_cartao}</p>
      {semConta ? (
        <p role="alert" className="text-sm" style={{ color: "var(--cor-negativo)" }}>{o.aviso_sem_conta}</p>
      ) : (
        <p className="text-sm">Conta: <strong>{o.conta_padrao?.nome}</strong> · Status: Pago</p>
      )}
      <fieldset disabled={semConta || ocupado} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="grid gap-1 text-sm">
          Tipo
          <select className={classeCampo} style={estiloCampo} value={tipo}
                  onChange={(e) => { setTipo(e.target.value as TipoNovoLancamento); setCategoria("") }}>
            {o.tipos.map((t) => <option key={t.valor} value={t.valor}>{t.rotulo}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Categoria
          <select className={classeCampo} style={estiloCampo} value={categoriaValida}
                  onChange={(e) => setCategoria(e.target.value)}>
            {opcoesCategoria.length === 0 && <option value="">Nenhuma categoria cadastrada</option>}
            {opcoesCategoria.map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Data
          <input type="date" className={classeCampo} style={estiloCampo} value={data} onChange={(e) => setData(e.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Valor (R$)
          <input type="number" min="0.01" step="0.01" className={classeCampo} style={estiloCampo} value={valor}
                 onChange={(e) => setValor(e.target.value)} />
        </label>
        <label className="grid gap-1 text-sm sm:col-span-2">
          Descrição (opcional: vazia, vale o nome da categoria)
          <input className={classeCampo} style={estiloCampo} value={descricao} maxLength={500}
                 onChange={(e) => setDescricao(e.target.value)} />
        </label>
      </fieldset>
      {semBanco.length > 0 && (
        <p className="text-xs" style={estiloSuave}>{o.aviso_sem_banco} ({semBanco.join(", ")})</p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={classeBotao} style={estiloPrimario} disabled={semConta || ocupado}>
          {ocupado ? "Salvando…" : "Salvar lançamento"}
        </button>
        <RecadoDoEditor recado={recado} />
      </div>
    </form>
  )
}

/** "Novo lançamento" (o formulário da barra lateral do Streamlit): fechado até o usuário abrir. */
export function NovoLancamento({ ano, mes, aoGravar }: { ano: number; mes: number; aoGravar: () => void }) {
  const [aberto, setAberto] = useState(false)
  return (
    <section className="mb-4 rounded-lg border p-3" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <button type="button" className={classeBotao} style={estiloBotao} aria-expanded={aberto} onClick={() => setAberto((a) => !a)}>
        {aberto ? "Fechar novo lançamento" : "➕ Novo lançamento"}
      </button>
      {aberto && (
        <div className="mt-3">
          <CarregaDados discreto chave={`${ano}-${mes}`} buscar={() => buscarOpcoesLancamento(ano, mes)}>
            {(o) => <Formulario key={o.data_padrao} o={o} aoGravar={aoGravar} />}
          </CarregaDados>
        </div>
      )}
    </section>
  )
}
