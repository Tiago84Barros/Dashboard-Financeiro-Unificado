import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { dataCompleta, moeda } from "@/lib/format"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario } from "@/telas/configuracoes/estilos"
import { useGravacaoLancamento } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { numeroDoCampo } from "@/telas/investimentos/editoresApi"
import { buscarOpcoesCnpj, darBaixa, excluirPrevisto } from "./api"
import { Confirmacao, FormLancamentoCnpj, Nota, Secao } from "./GravacaoComum"
import type { AoGravar } from "./gravacao"
import type { Previstos } from "./tipos"

/** "➕ Nova conta a pagar ou a receber": aberta quando não há previsto, como na view. */
export function NovaConta({ aberta, aoGravar }: { aberta: boolean; aoGravar: AoGravar }) {
  return (
    <Secao titulo="➕ Nova conta a pagar ou a receber" abertaInicial={aberta}>
      <CarregaDados discreto buscar={buscarOpcoesCnpj}>
        {(o) => <FormLancamentoCnpj o={o} previstoPadrao aoGravar={aoGravar} />}
      </CarregaDados>
    </Secao>
  )
}

const valorDoCampo = (v: number) => Math.abs(v).toFixed(2).replace(".", ",")

/**
 * "Dar baixa" e "Excluir previsto". A lista é a de todos os previstos em aberto (a da tabela para nos
 * 90 dias da projeção); o valor pago começa no valor do previsto, e a API só o grava se for diferente.
 */
export function DarBaixa({ d, aoGravar }: { d: Previstos; aoGravar: AoGravar }) {
  const lista = d.para_baixa
  const [id, setId] = useState(String(lista[0]?.id ?? ""))
  const escolhido = lista.find((p) => String(p.id) === id)
  const [data, setData] = useState(d.data_padrao)
  const [valor, setValor] = useState(escolhido ? valorDoCampo(escolhido.valor) : "")
  const [confirmado, setConfirmado] = useState(false)
  // As duas ações gravam o mesmo previsto: uma trava só.
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar)

  if (!lista.length) return null

  function escolher(novo: string) {
    setId(novo)
    setConfirmado(false)
    const p = lista.find((x) => String(x.id) === novo)
    setValor(p ? valorDoCampo(p.valor) : "")
  }

  function baixar() {
    const v = numeroDoCampo(valor)
    if (v === null || v <= 0) { setRecado({ tom: "erro", texto: "Informe um valor maior que zero." }); return }
    if (!data) { setRecado({ tom: "erro", texto: "Informe a data do pagamento." }); return }
    void rodar(() => darBaixa(id, data, v))
  }

  return (
    <section className="mt-4">
      <h3 className="text-base font-semibold">Dar baixa</h3>
      <Nota>Ao importar o extrato, o pagamento de mesmo valor perto do vencimento dá a baixa sozinho.</Nota>
      <form className="mt-2 grid gap-3" onSubmit={(ev) => { ev.preventDefault(); baixar() }}>
        <fieldset disabled={ocupado} className="grid gap-3">
          <label className="grid gap-1 text-sm">Previsto
            <select className={classeCampo} style={estiloCampo} value={id} onChange={(ev) => escolher(ev.target.value)}>
              {lista.map((p) => (
                <option key={String(p.id)} value={String(p.id)}>
                  {dataCompleta(p.vencimento)} · {p.descricao} · {moeda(p.valor)}
                </option>
              ))}
            </select>
          </label>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="grid gap-1 text-sm">Data do pagamento
              <input type="date" className={classeCampo} style={estiloCampo} value={data} onChange={(ev) => setData(ev.target.value)} />
            </label>
            <label className="grid gap-1 text-sm">Valor pago (R$)
              <input inputMode="decimal" className={classeCampo} style={estiloCampo} value={valor} onChange={(ev) => setValor(ev.target.value)} />
            </label>
          </div>
        </fieldset>
        <div className="flex flex-wrap items-center gap-3">
          <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>
            {ocupado ? "Salvando…" : "Dar baixa"}
          </button>
          <Confirmacao texto="Confirmo: excluir este previsto" marcado={confirmado} ocupado={ocupado} aoMudar={setConfirmado} />
          <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado || !confirmado}
                  onClick={() => { setConfirmado(false); void rodar(() => excluirPrevisto(id)) }}>
            Excluir previsto
          </button>
          <RecadoDoEditor recado={recado} />
        </div>
      </form>
    </section>
  )
}
