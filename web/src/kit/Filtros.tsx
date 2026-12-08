import { useCallback, useEffect, useRef } from "react"
import { useRota } from "@/lib/rota"

export function useFiltroUrl(nome: string, padrao: string): [string, (valor: string) => void] {
  const { params, mudarParams } = useRota()
  const valor = params.get(nome) ?? padrao
  const gravar = useCallback(
    (novo: string) => mudarParams({ [nome]: novo === padrao ? null : novo }),
    [mudarParams, nome, padrao],
  )
  return [valor, gravar]
}

const estiloCampo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const

export function FiltroSelecao({ nome, rotulo, opcoes, padrao }: {
  nome: string; rotulo: string; opcoes: { valor: string; rotulo: string }[]; padrao: string
}) {
  const [valor, gravar] = useFiltroUrl(nome, padrao)
  return (
    <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--texto-suave)" }}>
      {rotulo}
      <select value={valor} onChange={(e) => gravar(e.target.value)} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}>
        {opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
      </select>
    </label>
  )
}

export function FiltroBusca({ nome, rotulo, atrasoMs = 250 }: { nome: string; rotulo: string; atrasoMs?: number }) {
  const [inicial, gravar] = useFiltroUrl(nome, "")
  const relogio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  useEffect(() => () => clearTimeout(relogio.current), [])
  return (
    <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--texto-suave)" }}>
      {rotulo}
      <input type="search" defaultValue={inicial} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}
             onChange={(e) => {
               const texto = e.target.value
               clearTimeout(relogio.current)
               relogio.current = setTimeout(() => gravar(texto), atrasoMs)
             }} />
    </label>
  )
}
