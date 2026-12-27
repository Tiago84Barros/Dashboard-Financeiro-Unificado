import type { ReactNode } from "react"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario } from "@/telas/configuracoes/estilos"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import type { RecadoEditor } from "@/telas/investimentos/useAcaoEditor"
import type { Opcao } from "./tipos"

interface Campo { rotulo: string; valor: string; mudar: (v: string) => void }

export function Texto({ rotulo, valor, mudar, tipo = "text", dica, obrigatorio, dinheiro }:
  Campo & { tipo?: "text" | "date" | "number"; dica?: string; obrigatorio?: boolean; dinheiro?: boolean }) {
  return (
    <label className="grid min-w-0 gap-1 text-sm">
      {rotulo}
      <input className={classeCampo} style={estiloCampo} type={tipo} value={valor} placeholder={dica}
             required={obrigatorio} inputMode={dinheiro ? "decimal" : undefined} min={tipo === "number" ? 0 : undefined}
             maxLength={tipo === "text" ? 300 : undefined} onChange={(e) => mudar(e.target.value)} />
    </label>
  )
}

export function Escolha({ rotulo, valor, mudar, opcoes, vazio, obrigatorio }:
  Campo & { opcoes: Opcao[]; vazio?: string; obrigatorio?: boolean }) {
  return (
    <label className="grid min-w-0 gap-1 text-sm">
      {rotulo}
      <select className={`${classeCampo} w-full`} style={estiloCampo} value={valor} required={obrigatorio}
              onChange={(e) => mudar(e.target.value)}>
        {vazio && <option value="">{vazio}</option>}
        {opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
      </select>
    </label>
  )
}

export function Marca({ rotulo, valor, mudar }: { rotulo: string; valor: boolean; mudar: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" checked={valor} onChange={(e) => mudar(e.target.checked)} />{rotulo}
    </label>
  )
}

export function Formulario({ ocupado, recado, botao, enviar, children, extra }: {
  ocupado: boolean; recado: RecadoEditor; botao: string; enviar: () => void; children: ReactNode; extra?: ReactNode
}) {
  return (
    <form className="mt-3 grid gap-3" onSubmit={(e) => { e.preventDefault(); enviar() }}>
      <fieldset disabled={ocupado} className="grid min-w-0 gap-3 sm:grid-cols-2 lg:grid-cols-3">{children}</fieldset>
      <RecadoDoEditor recado={recado} />
      <div className="flex flex-wrap gap-2">
        <button type="submit" disabled={ocupado} className={classeBotao} style={estiloPrimario}>{botao}</button>
        {extra}
      </div>
    </form>
  )
}
