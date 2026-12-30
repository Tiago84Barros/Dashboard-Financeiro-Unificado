import { useState } from "react"
import { TextoSimples } from "@/kit/TextoSimples"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { type AcaoEditor, useAcaoEditor } from "@/telas/investimentos/useAcaoEditor"
import {
  buscarHistoricoCarteira, chaveDoHistorico, restaurarVersaoCarteira,
  type ClasseCarteira, type HistoricoCarteiraPayload, type PortaoDaVersao,
} from "./carteiraPadraoApi"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "./estilos"
import { Releitura } from "./Releitura"

/** O log do portão gravado na versão (só a carteira de FIIs o tem), como na Avaliação. */
function PortaoDaVersaoSalva({ p }: { p: PortaoDaVersao }) {
  return (
    <details open={p.aberto} className="mt-3 rounded-md border p-3" style={{ borderColor: "var(--borda)" }}>
      <summary className="cursor-pointer font-semibold">{p.titulo}</summary>
      {p.nota && <p className="mt-2 text-xs" style={estiloSuave}>{p.nota}</p>}
      {p.legenda && <p className="mt-2 text-xs" style={estiloSuave}>{p.legenda}</p>}
      {p.linhas.length > 0 && (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
          {p.linhas.map((l, i) => <li key={i}><TextoSimples texto={l.texto} /></li>)}
        </ul>
      )}
    </details>
  )
}

function Formulario({ classe, dados, acao }: { classe: ClasseCarteira; dados: HistoricoCarteiraPayload; acao: AcaoEditor }) {
  const [escolhida, setEscolhida] = useState(dados.versoes[0]?.id ?? "")
  const [confirmado, setConfirmado] = useState(false)
  const versao = dados.versoes.find((v) => v.id === escolhida) ?? dados.versoes[0]
  const campo = `historico-${classe}-versao`
  return (
    <>
      <label htmlFor={campo} className="mt-3 block text-sm">{dados.textos.versao}</label>
      <select id={campo} value={versao.id} disabled={acao.ocupado} onChange={(ev) => setEscolhida(ev.target.value)}
              className={`${classeCampo} mt-1 w-full max-w-md`} style={estiloCampo}>
        {dados.versoes.map((v) => <option key={v.id} value={v.id}>{v.rotulo}</option>)}
      </select>
      {versao.portao && <PortaoDaVersaoSalva p={versao.portao} />}
      <label className="mt-3 flex items-start gap-2 text-sm">
        <input type="checkbox" checked={confirmado} disabled={acao.ocupado}
               onChange={(ev) => setConfirmado(ev.target.checked)} className="mt-1" />
        {dados.textos.confirmar}
      </label>
      <div className="mt-3">
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={acao.ocupado || !confirmado}
                onClick={() => { if (confirmado) void acao.rodar(() => restaurarVersaoCarteira(classe, versao.id)) }}>
          {dados.textos.botao}
        </button>
      </div>
    </>
  )
}

/**
 * 🕘 Histórico e restauração da carteira-modelo salva (B3, FIIs ou EUA). Só aparece quando há
 * versão arquivada, como no Streamlit; restaurar exige marcar a confirmação.
 */
export function HistoricoCarteiraPadrao({ classe, aoRestaurar }: { classe: ClasseCarteira; aoRestaurar?: () => void }) {
  const [versao, setVersao] = useState(0)
  const acao = useAcaoEditor(() => { setVersao((v) => v + 1); aoRestaurar?.() })
  return (
    <Releitura discreto buscar={() => buscarHistoricoCarteira(classe)} versao={versao}>
      {(dados) => (
        <div className="mt-6 space-y-2">
          <RecadoDoEditor recado={acao.recado} />
          {dados.versoes.length > 0 && (
            <details className="rounded-md border p-3 text-sm" style={{ borderColor: "var(--borda)" }}
                     data-testid={`historico-${classe}`}>
              <summary className="cursor-pointer font-semibold">{dados.titulo}</summary>
              <Formulario key={chaveDoHistorico(dados)} classe={classe} dados={dados} acao={acao} />
            </details>
          )}
        </div>
      )}
    </Releitura>
  )
}
