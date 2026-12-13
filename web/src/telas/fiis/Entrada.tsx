import type { Campo } from "./memoriaCarteira"

// Campo numérico dos formulários da Carteira-modelo (liquidez e Seleção integrada).

const campo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const

export function Entrada({ rotulo, valor, min, max, passo, ajuda, mudar }: {
  rotulo: string; valor: Campo; min: number; max: number; passo: number; ajuda?: string | null
  mudar: (v: Campo) => void
}) {
  return (
    <label className="flex flex-col gap-1 text-sm" title={ajuda ?? undefined}>
      <span style={{ color: "var(--texto-suave)" }}>{rotulo}</span>
      <input type="number" value={valor} min={min} max={max} step={passo}
             onChange={(e) => mudar(e.target.value === "" ? "" : Number(e.target.value))}
             className="rounded-md border px-2 py-1.5 text-sm" style={campo} />
    </label>
  )
}
