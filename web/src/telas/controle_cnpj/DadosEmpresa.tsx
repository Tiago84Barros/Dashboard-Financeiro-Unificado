import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { useGravacaoLancamento } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { buscarOpcoesCnpj, salvarEmpresa } from "./api"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario } from "@/telas/configuracoes/estilos"
import { Nota, Secao } from "./GravacaoComum"
import type { AoGravar } from "./gravacao"
import type { OpcoesCnpj } from "./tipos"

/** "🏢 Dados da empresa" da aba Impostos: aberta enquanto a empresa não tem CNPJ, como na view. */
export function DadosEmpresa({ aoGravar }: { aoGravar: AoGravar }) {
  return (
    <CarregaDados buscar={buscarOpcoesCnpj}>
      {(o) => (
        <Secao titulo="🏢 Dados da empresa" abertaInicial={!o.empresa.cnpj}>
          <FormEmpresa o={o} aoGravar={aoGravar} />
        </Secao>
      )}
    </CarregaDados>
  )
}

function FormEmpresa({ o, aoGravar }: { o: OpcoesCnpj; aoGravar: AoGravar }) {
  const [cnpj, setCnpj] = useState(o.empresa.cnpj)
  const [razao, setRazao] = useState(o.empresa.razao_social)
  const [anexo, setAnexo] = useState(o.empresa.anexo)
  const { ocupado, recado, rodar } = useGravacaoLancamento(aoGravar)

  return (
    <form className="grid gap-3" onSubmit={(ev) => { ev.preventDefault(); void rodar(() => salvarEmpresa(cnpj, razao, anexo)) }}>
      <fieldset disabled={ocupado} className="grid gap-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm">CNPJ
            <input className={classeCampo} style={estiloCampo} maxLength={20} value={cnpj} onChange={(ev) => setCnpj(ev.target.value)} />
          </label>
          <label className="grid gap-1 text-sm">Razão social
            <input className={classeCampo} style={estiloCampo} maxLength={200} value={razao} onChange={(ev) => setRazao(ev.target.value)} />
          </label>
        </div>
        <label className="grid gap-1 text-sm">Anexo do Simples Nacional
          <select className={classeCampo} style={estiloCampo} value={anexo} onChange={(ev) => setAnexo(ev.target.value)}>
            {o.anexos.map((a) => <option key={a.valor} value={a.valor}>{a.rotulo}</option>)}
          </select>
        </label>
        <Nota>Está no PGDAS-D ou com o contador. No Anexo V, o Fator R decide se a empresa paga pelo Anexo III.</Nota>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>
          {ocupado ? "Salvando…" : "Salvar"}
        </button>
        <RecadoDoEditor recado={recado} />
      </div>
    </form>
  )
}
