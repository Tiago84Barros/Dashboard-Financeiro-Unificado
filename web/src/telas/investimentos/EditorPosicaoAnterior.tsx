import { type ReactNode, useState } from "react"
import { useDados } from "@/hooks/useDados"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario } from "@/telas/configuracoes/estilos"
import {
  apagarPosicaoAnterior, buscarEditorPosicaoAnterior, numeroDoCampo, salvarPosicaoAnterior,
  type AtivoPosicaoAnterior, type EditorPosicaoAnteriorPayload,
  chaveDoFormulario,
} from "./editoresApi"
import { ApagarDeclaracao, RecadoDoEditor } from "./EditoresComum"
import type { PosicaoAnterior } from "./tipos"
import { type AcaoEditor, useAcaoEditor } from "./useAcaoEditor"

function texto(v: number | null | undefined): string {
  return v == null ? "" : String(v)
}

/** Campos de um ativo; a `key` (ticker + declaração) reinicia os valores ao trocar de ativo e quando a
 * releitura traz outra declaração: depois de apagar, o campo não guarda o valor apagado. */
function FormAtivo({ ativo, acao }: { ativo: AtivoPosicaoAnterior; acao: AcaoEditor }) {
  const [qtd, setQtd] = useState(texto(ativo.declarado?.quantidade ?? ativo.quantidade_sugerida))
  const [custo, setCusto] = useState(texto(ativo.declarado?.custo_total))
  const [nota, setNota] = useState(ativo.declarado?.nota ?? "")
  const q = numeroDoCampo(qtd)
  const c = numeroDoCampo(custo)
  return (
    <>
      <div className="mt-3 flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-sm">
          Quantidade
          <input type="number" min={0} step={1} inputMode="numeric" value={qtd} disabled={acao.ocupado}
                 onChange={(ev) => setQtd(ev.target.value)} className={`${classeCampo} w-36`} style={estiloCampo} />
        </label>
        <label className="flex flex-col gap-1 text-sm">
          Custo total (R$)
          <input type="number" min={0} step={0.01} inputMode="decimal" value={custo} disabled={acao.ocupado}
                 onChange={(ev) => setCusto(ev.target.value)} className={`${classeCampo} w-40`} style={estiloCampo} />
        </label>
      </div>
      <label className="mt-3 flex flex-col gap-1 text-sm">
        De onde veio esse número (opcional)
        <input type="text" value={nota} maxLength={2000} disabled={acao.ocupado} onChange={(ev) => setNota(ev.target.value)}
               placeholder="ex.: declaração de IR 2019, Bens e Direitos" className={classeCampo} style={estiloCampo} />
      </label>
      <div className="mt-3 flex flex-wrap items-center gap-4">
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={acao.ocupado || q === null || c === null}
                onClick={() => { if (q !== null && c !== null) void acao.rodar(() => salvarPosicaoAnterior(ativo.ticker, q, c, nota)) }}>
          Salvar posição
        </button>
        {ativo.declarado && (
          <ApagarDeclaracao ticker={ativo.ticker} ocupado={acao.ocupado}
                            aoApagar={() => void acao.rodar(() => apagarPosicaoAnterior(ativo.ticker))} />
        )}
      </div>
    </>
  )
}

function Formulario({ ativos, acao }: { ativos: AtivoPosicaoAnterior[]; acao: AcaoEditor }) {
  const [escolhido, setEscolhido] = useState("")
  const ativo = ativos.find((a) => a.ticker === escolhido) ?? ativos[0]
  if (!ativo) return null
  return (
    <div className="mt-3">
      <label className="flex flex-col gap-1 text-sm">
        Ativo
        <select value={ativo.ticker} disabled={acao.ocupado} onChange={(ev) => setEscolhido(ev.target.value)}
                className={`${classeCampo} w-48`} style={estiloCampo}>
          {ativos.map((a) => <option key={a.ticker} value={a.ticker}>{a.ticker}</option>)}
        </select>
      </label>
      <FormAtivo key={chaveDoFormulario(ativo)} ativo={ativo} acao={acao} />
    </div>
  )
}

/**
 * O bloco "posição anterior ao extrato" do Histórico, agora com o editor (antes: "use o Streamlit").
 * Começa com o bloco que veio no payload do Histórico; o editor busca a própria leitura e, depois de
 * gravar, relê para o bloco mostrar a declaração nova. `Bloco` desenha a parte só de leitura.
 */
export function EditorPosicaoAnterior({ inicial, Bloco }: {
  inicial: PosicaoAnterior
  Bloco: (props: { p: PosicaoAnterior; children?: ReactNode }) => ReactNode
}) {
  const [versao, setVersao] = useState(0)
  const acao = useAcaoEditor(() => setVersao((v) => v + 1))
  const { estado, recarregar } = useDados(buscarEditorPosicaoAnterior, String(versao))
  const [ultima, setUltima] = useState<EditorPosicaoAnteriorPayload | null>(null)
  // Guarda a última leitura boa (ajuste de estado no render, sem efeito): a releitura não pisca.
  if (estado.tipo === "ok" && ultima !== estado.dados) setUltima(estado.dados)
  const dados = estado.tipo === "ok" ? estado.dados : ultima
  const bloco = dados ? dados.bloco : inicial

  const editor = (
    <>
      {estado.tipo === "carregando" && !dados && <p role="status" className="mt-2 text-xs">Carregando o editor…</p>}
      {estado.tipo === "erro" && (
        <div role="alert" className="mt-2" style={{ color: "var(--cor-negativo)" }}>
          <p>Não foi possível carregar o editor: {estado.mensagem}</p>
          <button type="button" onClick={recarregar} className={`mt-2 ${classeBotao}`} style={estiloBotao}>Tentar de novo</button>
        </div>
      )}
      {dados && <Formulario ativos={dados.ativos} acao={acao} />}
      <div className="mt-3"><RecadoDoEditor recado={acao.recado} /></div>
      {acao.recado?.tom === "ok" && (
        <button type="button" className={`mt-2 ${classeBotao}`} style={estiloBotao} onClick={() => window.location.reload()}>
          Recarregar a tela para ver os números recalculados
        </button>
      )}
    </>
  )
  // Apagada a última declaração sem venda pendente, o bloco some; o recado fica.
  if (!bloco) return <div className="mt-4 text-sm">{editor}</div>
  return <Bloco p={bloco}>{editor}</Bloco>
}
