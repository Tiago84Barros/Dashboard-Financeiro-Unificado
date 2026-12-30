import { useState } from "react"
import { moeda } from "@/lib/format"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { Releitura } from "@/telas/configuracoes/Releitura"
import {
  apagarPrecoMedio, buscarEditorPrecoMedio, numeroDoCampo, salvarPrecoMedio,
  type AtivoPrecoMedio, type EditorPrecoMedioPayload,
  chaveDoFormulario,
} from "./editoresApi"
import { ApagarDeclaracao, RecadoDoEditor } from "./EditoresComum"
import { type AcaoEditor, useAcaoEditor } from "./useAcaoEditor"

/** Campos de um ativo; a `key` (ticker + declaração) reinicia os valores ao trocar de ativo e quando a
 * releitura traz outra declaração: depois de apagar, o campo não guarda o valor apagado. */
function FormAtivo({ ativo, acao }: { ativo: AtivoPrecoMedio; acao: AcaoEditor }) {
  const inicial = ativo.declarado?.preco_medio ?? ativo.preco_medio
  const [valor, setValor] = useState(inicial == null ? "" : String(inicial))
  const [nota, setNota] = useState(ativo.declarado?.nota ?? "")
  const numero = numeroDoCampo(valor)
  return (
    <>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm">
          Preço médio (R$)
          <input type="number" min={0} step={0.01} inputMode="decimal" value={valor} disabled={acao.ocupado}
                 onChange={(ev) => setValor(ev.target.value)} className={`${classeCampo} w-40`} style={estiloCampo} />
        </label>
        <label className="flex min-w-64 flex-1 flex-col gap-1 text-sm">
          De onde veio esse número (opcional)
          <input type="text" value={nota} maxLength={2000} disabled={acao.ocupado} onChange={(ev) => setNota(ev.target.value)}
                 placeholder="ex.: somei as notas de corretagem de 2015-2018" className={classeCampo} style={estiloCampo} />
        </label>
      </div>
      {ativo.fonte && (
        <p className="mt-2 text-xs" style={estiloSuave}>
          Este ativo usa {ativo.fonte} como fonte do preço médio. Preço médio atual deste ativo: {moeda(ativo.preco_medio)}.
        </p>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-4">
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={acao.ocupado || numero === null}
                onClick={() => { if (numero !== null) void acao.rodar(() => salvarPrecoMedio(ativo.ticker, numero, nota)) }}>
          Salvar preço médio
        </button>
        {ativo.declarado && (
          <ApagarDeclaracao ticker={ativo.ticker} ocupado={acao.ocupado}
                            aoApagar={() => void acao.rodar(() => apagarPrecoMedio(ativo.ticker))} />
        )}
      </div>
    </>
  )
}

function Corpo({ dados, acao }: { dados: EditorPrecoMedioPayload; acao: AcaoEditor }) {
  const [escolhido, setEscolhido] = useState("")
  const ativo = dados.ativos.find((a) => a.ticker === escolhido) ?? dados.ativos[0]
  return (
    <details className="mt-6 rounded-md border p-3 text-sm" style={{ borderColor: "var(--borda)" }}>
      <summary className="cursor-pointer font-semibold">{dados.titulo}</summary>
      <p className="mt-2" style={estiloSuave}>{dados.explicacao}</p>
      {ativo && (
        <>
          <label className="mt-3 flex flex-col gap-1 text-sm">
            Ativo
            <select value={ativo.ticker} disabled={acao.ocupado} onChange={(ev) => setEscolhido(ev.target.value)}
                    className={`${classeCampo} w-48`} style={estiloCampo}>
              {dados.ativos.map((a) => <option key={a.ticker} value={a.ticker}>{a.ticker}</option>)}
            </select>
          </label>
          <FormAtivo key={chaveDoFormulario(ativo)} ativo={ativo} acao={acao} />
        </>
      )}
      <div className="mt-3"><RecadoDoEditor recado={acao.recado} /></div>
      {dados.declarados.length > 0 && (
        <div className="mt-3">
          <p className="font-semibold">Declarados por você</p>
          <ul aria-label="Preços médios declarados" className="mt-1 list-disc pl-5" style={estiloSuave}>
            {dados.declarados.map((d) => (
              <li key={d.ticker}><b>{d.ticker}</b> — {moeda(d.preco_medio)}{d.nota ? <> · <i>{d.nota}</i></> : null}</li>
            ))}
          </ul>
        </div>
      )}
    </details>
  )
}

/**
 * Onde o investidor declara o preço médio que nem as notas de negociação nem o extrato da B3 sabem.
 * Mesma gravação do Streamlit (core.precos_medios_manuais); a API limpa os caches. Os outros números
 * da aba mudam ao recarregar a tela: o recado oferece o botão.
 */
export function EditorPrecoMedio() {
  const [versao, setVersao] = useState(0)
  const acao = useAcaoEditor(() => setVersao((v) => v + 1))
  return (
    <>
      <Releitura discreto buscar={buscarEditorPrecoMedio} versao={versao}>{(dados) => <Corpo dados={dados} acao={acao} />}</Releitura>
      {acao.recado?.tom === "ok" && (
        <button type="button" className={`mt-2 ${classeBotao}`} style={estiloBotao} onClick={() => window.location.reload()}>
          Recarregar a tela para ver os números recalculados
        </button>
      )}
    </>
  )
}
