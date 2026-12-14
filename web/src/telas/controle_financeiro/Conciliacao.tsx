import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { SeloFonte } from "@/kit/SeloFonte"
import { dataCompleta, moeda } from "@/lib/format"
import { buscarConciliacao } from "./api"
import type { Conciliacao as Dados } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const
const ND = "N/D"

function Pares({ c }: { c: Dados }) {
  // A contagem é o tamanho da lista; `total` da API é a soma em R$ dos pares.
  if (c.pares.length === 0) return <Avisos avisos={c.avisos} />
  return (
    <>
      <details className="mt-4 rounded-md border p-3" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
        <summary className="cursor-pointer text-sm font-semibold" style={{ color: "var(--cor-alerta)" }}>
          {`⚠️ ${c.pares.length} possível(is) lançamento(s) em dobro no mês (${moeda(c.total)})`}
        </summary>
        <p className="mt-2 flex flex-wrap items-center gap-2 text-xs">
          <SeloFonte rotulo={c.meta.fonte_rotulo} tom={c.meta.fonte_tom} />
        </p>
        <p className="mt-2 text-xs" style={mudo}>
          Mesma conta, mesmo valor e datas a até {c.tolerancia_dias} dias: um lançamento manual e um do extrato importado.
          Se forem a mesma movimentação, ela está contada duas vezes no mês. Confira: o app ainda não tem como apagar um
          lançamento manual, nem na web nem no modo legado. Pares que cruzam a virada do mês não aparecem aqui.
        </p>
        <ul aria-label="Possíveis lançamentos em dobro" className="mt-2 space-y-1.5">
          {c.pares.map((p, i) => (
            <li key={i} data-testid={`par-${i}`} className="rounded-md border px-3 py-2 text-xs"
                style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
              <b>{moeda(p.valor)}</b> · {p.conta ?? ND}
              <div style={mudo}>Manual {dataCompleta(p.manual.data)}: {p.manual.descricao ?? ND}</div>
              <div style={mudo}>Extrato {dataCompleta(p.importado.data)}: {p.importado.descricao ?? ND}</div>
            </li>
          ))}
        </ul>
      </details>
      <Avisos avisos={c.avisos} />
    </>
  )
}

/** Pares manual × extrato que parecem a mesma movimentação, no mês do topo da tela. Sem pares, some. */
/** `revisao` muda a cada gravação na aba: a conciliação relê o mês em vez de mostrar o saldo de antes. */
export function Conciliacao({ ano, mes, revisao = 0 }: { ano: number; mes: number; revisao?: number }) {
  return (
    <CarregaDados chave={`${ano}-${mes}#${revisao}`} buscar={() => buscarConciliacao(ano, mes)}>
      {(c) => <Pares c={c} />}
    </CarregaDados>
  )
}
