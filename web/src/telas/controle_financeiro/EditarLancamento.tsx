import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { moeda } from "@/lib/format"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { numeroDoCampo } from "@/telas/investimentos/editoresApi"
import { atualizarLancamento, buscarOpcoesLancamento } from "./api"
import type { Lancamento, OpcoesLancamento, TipoEdicaoLancamento } from "./tipos"
import { useGravacaoLancamento } from "./useGravacaoLancamento"

const SEM_CATEGORIA = ""
export const MSG_LINHA_CARTAO =
  "Lançamento da fatura do cartão: a edição dele fica na aba Cartão de Crédito, que tem os campos da fatura (parcela, pagamento)."
export const MSG_CONTA_DESCONHECIDA =
  "A conta deste lançamento não está entre as suas contas: não dá para editá-lo aqui."

/** Tipo da linha (rótulo da tabela) no tipo da edição; rótulo desconhecido vale "saída", como no Streamlit. */
export function tipoDaLinha(rotulo: string, tipos: TipoEdicaoLancamento[]): TipoEdicaoLancamento {
  const t = rotulo.trim().toLowerCase() as TipoEdicaoLancamento
  return tipos.includes(t) ? t : "saída"
}

/**
 * Item da linha: pelo id quando a linha o traz; sem id, pelo nome só se ele for único.
 * Nome repetido (os "Outros" de receita, despesa e investimento) não escolhe ninguém:
 * escolher o primeiro trocaria a categoria do lançamento ao salvar outro campo.
 */
export function pelaIdentidade<T extends { id: string; nome: string }>(
  itens: T[], id: string | null | undefined, nome: string,
): T | undefined {
  if (id) return itens.find((i) => i.id === id)
  const mesmos = itens.filter((i) => i.nome === nome)
  return mesmos.length === 1 ? mesmos[0] : undefined
}

function Formulario({ l, o, aoGravar, aoFechar }: {
  l: Lancamento; o: OpcoesLancamento; aoGravar: (mensagem: string) => void; aoFechar: () => void
}) {
  const conta = pelaIdentidade(o.edicao.contas, l.conta_id, l.conta)
  const nomesRepetidos = new Set(o.edicao.categorias.map((c) => c.nome).filter((n, i, todos) => todos.indexOf(n) !== i))
  const [tipo, setTipo] = useState<TipoEdicaoLancamento>(tipoDaLinha(l.tipo, o.edicao.tipos))
  const [categoria, setCategoria] = useState(pelaIdentidade(o.edicao.categorias, l.categoria_id, l.categoria)?.id ?? SEM_CATEGORIA)
  const [data, setData] = useState(l.data ? l.data.slice(0, 10) : "")
  const [valor, setValor] = useState(l.valor === null ? "" : String(Math.abs(l.valor)))
  const [descricao, setDescricao] = useState(l.descricao ?? "")
  const [contaId, setContaId] = useState(conta?.id ?? "")
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar)

  if (!conta) return <p className="text-sm" style={estiloSuave}>{MSG_CONTA_DESCONHECIDA}</p>
  if (conta.tipo === "credit_card") return <p className="text-sm" style={estiloSuave}>{MSG_LINHA_CARTAO}</p>

  function salvar() {
    const n = numeroDoCampo(valor)
    if (n === null || n <= 0) return setRecado({ tom: "erro", texto: "Informe um valor maior que zero." })
    if (n > o.valor_maximo) return setRecado({ tom: "erro", texto: `Valor acima do teto de ${moeda(o.valor_maximo)}: confira a digitação.` })
    if (!data) return setRecado({ tom: "erro", texto: "Informe a data." })
    void rodar(() => atualizarLancamento({
      id: String(l.id), tipo, categoria_id: categoria || null, data, valor: n, descricao: descricao.trim(), conta_id: contaId,
    }))
  }

  return (
    <form aria-label="Editar lançamento" className="grid gap-3" onSubmit={(e) => { e.preventDefault(); salvar() }}>
      <fieldset disabled={ocupado} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="grid gap-1 text-sm">
          Tipo
          <select className={classeCampo} style={estiloCampo} value={tipo} onChange={(e) => setTipo(e.target.value as TipoEdicaoLancamento)}>
            {o.edicao.tipos.map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Categoria
          <select className={classeCampo} style={estiloCampo} value={categoria} onChange={(e) => setCategoria(e.target.value)}>
            <option value={SEM_CATEGORIA}>(sem categoria)</option>
            {o.edicao.categorias.map((c) => (
              <option key={c.id} value={c.id}>{nomesRepetidos.has(c.nome) ? `${c.nome} (${c.tipo})` : c.nome}</option>
            ))}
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
        <label className="grid gap-1 text-sm">
          Conta
          <select className={classeCampo} style={estiloCampo} value={contaId} onChange={(e) => setContaId(e.target.value)}>
            {o.edicao.contas.filter((c) => c.tipo !== "credit_card").map((c) => <option key={c.id} value={c.id}>{c.nome}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">
          Descrição
          <input className={classeCampo} style={estiloCampo} value={descricao} maxLength={500} onChange={(e) => setDescricao(e.target.value)} />
        </label>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>
          {ocupado ? "Salvando…" : "Salvar alterações"}
        </button>
        <button type="button" className={classeBotao} style={estiloBotao} onClick={aoFechar}>Fechar</button>
        <RecadoDoEditor recado={recado} />
      </div>
    </form>
  )
}

/** Edição de um lançamento da consulta (o editor da aba Tabelas do Streamlit, uma linha por vez). */
export function EditarLancamento({ l, ano, mes, aoGravar, aoFechar }: {
  l: Lancamento; ano: number; mes: number; aoGravar: (mensagem: string) => void; aoFechar: () => void
}) {
  return (
    <CarregaDados discreto chave={`${ano}-${mes}`} buscar={() => buscarOpcoesLancamento(ano, mes)}>
      {(o) => <Formulario l={l} o={o} aoGravar={aoGravar} aoFechar={aoFechar} />}
    </CarregaDados>
  )
}
