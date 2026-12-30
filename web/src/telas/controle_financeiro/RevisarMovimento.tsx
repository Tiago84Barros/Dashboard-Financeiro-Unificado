import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { dataCompleta, moeda } from "@/lib/format"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { numeroDoCampo } from "@/telas/investimentos/editoresApi"
import { buscarOpcoesExtrato, confirmarMovimento, editarMovimento } from "./api"
import type { LinhaExtrato, OpcoesExtrato } from "./tipos"
import { type TravaGravacao, useGravacaoLancamento, useTravaGravacao } from "./useGravacaoLancamento"

const PENDENTE = ""
export const MSG_CATEGORIA_PUBLICA =
  "Definir uma categoria confirma o lançamento e publica/atualiza no Controle Financeiro."
export const MSG_SEM_MOVIMENTO = "Nenhum movimento desta lista pode ser revisado aqui."

type Movimento = LinhaExtrato & { id: string | number }

const rotuloMovimento = (l: Movimento) =>
  `${l.data ? dataCompleta(l.data) : "data N/D"} · ${l.descricao || "sem descrição"} · ${moeda(l.valor)}`

/** Categoria do movimento só vale se estiver entre as opções; senão a linha conta como Pendente (igual ao Streamlit). */
const categoriaInicial = (l: Movimento, o: OpcoesExtrato) =>
  o.categorias.some((c) => c.id === l.categoria_id) ? String(l.categoria_id) : PENDENTE

interface PropsForm { l: Movimento; o: OpcoesExtrato; aoGravar: (m: string) => void; trava: TravaGravacao }

function Editar({ l, o, aoGravar, trava }: PropsForm) {
  const [descricao, setDescricao] = useState(l.descricao ?? "")
  const [direcao, setDirecao] = useState(o.direcoes.includes(l.direcao ?? "") ? String(l.direcao) : "saida")
  const [categoria, setCategoria] = useState(categoriaInicial(l, o))
  const [valor, setValor] = useState(l.valor === null ? "" : String(Math.abs(l.valor)))
  const { ocupado, gravando, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar, trava)

  function salvar() {
    const n = numeroDoCampo(valor)
    if (n === null || n <= 0) return setRecado({ tom: "erro", texto: "Informe um valor maior que zero." })
    if (n > o.valor_maximo) return setRecado({ tom: "erro", texto: `Valor acima do teto de ${moeda(o.valor_maximo)}: confira a digitação.` })
    void rodar(() => editarMovimento({
      id: String(l.id), descricao: descricao.trim(), direcao, valor: n, categoria_id: categoria || null,
    }))
  }

  return (
    <form aria-label="Editar movimento" className="grid gap-3" onSubmit={(e) => { e.preventDefault(); salvar() }}>
      <h4 className="text-sm font-semibold">Editar movimento</h4>
      <fieldset disabled={ocupado} className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm sm:col-span-2">
          Descrição
          <input className={classeCampo} style={estiloCampo} maxLength={500} value={descricao} onChange={(e) => setDescricao(e.target.value)} />
        </label>
        <label className="grid gap-1 text-sm">
          Direção
          <select className={classeCampo} style={estiloCampo} value={direcao} onChange={(e) => setDirecao(e.target.value)}>
            {o.direcoes.map((d) => <option key={d} value={d}>{d}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Categoria
          <select className={classeCampo} style={estiloCampo} value={categoria} onChange={(e) => setCategoria(e.target.value)}>
            <option value={PENDENTE}>{o.rotulo_pendente}</option>
            {o.categorias.map((c) => <option key={c.id} value={c.id}>{c.rotulo}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Valor (R$)
          <input type="number" step="0.01" className={classeCampo} style={estiloCampo} value={valor}
                 onChange={(e) => setValor(e.target.value)} />
        </label>
      </fieldset>
      <p className="text-xs" style={estiloSuave}>{MSG_CATEGORIA_PUBLICA}</p>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={ocupado} className={classeBotao} style={estiloPrimario}>
          {gravando ? "Salvando…" : "Salvar movimento"}
        </button>
      </div>
      <RecadoDoEditor recado={recado} />
    </form>
  )
}

function Confirmar({ l, o, aoGravar, trava }: PropsForm) {
  const [categoria, setCategoria] = useState(categoriaInicial(l, o))
  const [salvarRegra, setSalvarRegra] = useState(true)
  const [palavra, setPalavra] = useState((l.descricao ?? "").slice(0, 80))
  const { ocupado, gravando, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar, trava)

  function confirmar() {
    if (!categoria) return setRecado({ tom: "erro", texto: "Escolha a categoria real." })
    void rodar(() => confirmarMovimento({ id: String(l.id), categoria_id: categoria, salvar_regra: salvarRegra, palavra_chave: palavra.trim() }))
  }

  return (
    <form aria-label="Confirmar lançamento importado" className="grid gap-3" onSubmit={(e) => { e.preventDefault(); confirmar() }}>
      <h4 className="text-sm font-semibold">Confirmar lançamento importado</h4>
      <fieldset disabled={ocupado} className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm">
          Categoria real
          <select className={classeCampo} style={estiloCampo} value={categoria} onChange={(e) => setCategoria(e.target.value)}>
            <option value={PENDENTE}>Escolha a categoria</option>
            {o.categorias.map((c) => <option key={c.id} value={c.id}>{c.rotulo}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Palavra-chave
          <input className={classeCampo} style={estiloCampo} maxLength={160} value={palavra} disabled={!salvarRegra}
                 onChange={(e) => setPalavra(e.target.value)} />
        </label>
        <label className="flex items-center gap-2 text-sm sm:col-span-2">
          <input type="checkbox" checked={salvarRegra} onChange={(e) => setSalvarRegra(e.target.checked)} />
          Salvar regra para próximas importações
        </label>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" disabled={ocupado} className={classeBotao} style={estiloBotao}>
          {gravando ? "Confirmando…" : "Confirmar lançamento importado"}
        </button>
      </div>
      <RecadoDoEditor recado={recado} />
    </form>
  )
}

function Painel({ linhas, o, aoGravar }: { linhas: Movimento[]; o: OpcoesExtrato; aoGravar: (m: string) => void }) {
  const [id, setId] = useState(String(linhas[0].id))
  const l = linhas.find((m) => String(m.id) === id) ?? linhas[0]
  const revisavel = o.status_revisaveis.includes(l.status ?? "")
  // Uma trava para o painel: editar e confirmar gravam o mesmo movimento, e as duas gravações
  // juntas poderiam criar dois lançamentos no Controle Financeiro.
  const trava = useTravaGravacao()
  return (
    <div className="grid gap-4">
      <label className="grid gap-1 text-sm">
        Movimento
        <select className={classeCampo} style={estiloCampo} value={String(l.id)} disabled={trava.ocupado}
                onChange={(e) => setId(e.target.value)}>
          {linhas.map((m) => <option key={String(m.id)} value={String(m.id)}>{rotuloMovimento(m)}</option>)}
        </select>
      </label>
      {/* `key`: trocar de movimento recomeça os campos com os dados dele. */}
      <div key={String(l.id)} className="grid gap-6 lg:grid-cols-2">
        <Editar l={l} o={o} aoGravar={aoGravar} trava={trava} />
        {revisavel
          ? <Confirmar l={l} o={o} aoGravar={aoGravar} trava={trava} />
          : <p className="text-sm" style={estiloSuave}>Este movimento já está confirmado: a confirmação só vale para os pendentes e sugeridos.</p>}
      </div>
    </div>
  )
}

/** Revisão de um movimento de extrato da lista: edição (como o editor do Streamlit) e confirmação com regra. */
export function RevisarMovimento({ linhas, aoGravar }: { linhas: LinhaExtrato[]; aoGravar: (mensagem: string) => void }) {
  const comId = linhas.filter((l): l is Movimento => l.id !== null && l.id !== "")
  return (
    <CarregaDados discreto chave="opcoes-extrato" buscar={buscarOpcoesExtrato}>
      {(o) => {
        if (!o.disponivel) return <p className="text-sm" style={estiloSuave}>{o.aviso ?? "A edição não está disponível no momento."}</p>
        if (comId.length === 0) return <p className="text-sm" style={estiloSuave}>{MSG_SEM_MOVIMENTO}</p>
        return <Painel linhas={comId} o={o} aoGravar={aoGravar} />
      }}
    </CarregaDados>
  )
}
