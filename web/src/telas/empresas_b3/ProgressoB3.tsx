import { useEffect, useState } from "react"
import { buscarProgressoB3, type AndamentoB3 } from "./api"
import "./progressoB3.css"

function tempo(segundos: number) {
  return [Math.floor(segundos / 60), segundos % 60].map(n => String(n).padStart(2, "0")).join(":")
}

export function ProgressoB3({ chave, nota }: { chave: string; nota: string }) {
  const [inicio] = useState(() => performance.now())
  const [agora, setAgora] = useState(inicio)
  const [leitura, setLeitura] = useState<{ dados: AndamentoB3; instante: number }>()

  useEffect(() => {
    let ativo = true
    let consultando = false
    const timer = setInterval(async () => {
      setAgora(performance.now())
      if (consultando) return
      consultando = true
      try {
        const dados = await buscarProgressoB3(chave)
        if (ativo && dados.etapa) setLeitura({ dados, instante: performance.now() })
      } catch {
        // A geração continua mesmo se uma consulta de andamento falhar.
        if (ativo) setLeitura(undefined)
      } finally {
        consultando = false
      }
    }, 1000)
    return () => { ativo = false; clearInterval(timer) }
  }, [chave])

  const d = leitura?.dados
  const atraso = leitura ? Math.max(0, (agora - leitura.instante) / 1000) : 0
  const total = d?.duracao_estimada
  const restante = total && d ? total - d.decorrido - atraso : (d?.restante_etapa ?? 0) - atraso
  const fracao = total && d && restante > 0 ? (d.decorrido + atraso) / total : d?.fracao
  const estimativa = restante > 0
    ? `${total ? "Tempo restante estimado" : "Estimativa para os segmentos"} · ${tempo(Math.ceil(restante))}`
    : total ? "A geração está levando mais tempo que o previsto" : "Calculando estimativa…"

  return (
    <div className="rounded-xl border p-4 text-sm" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <strong role="status">{d?.etapa ?? nota}</strong>
        <span className="tabular-nums" style={{ color: "var(--texto-suave)" }}>
          Tempo decorrido · {tempo(Math.floor((agora - inicio) / 1000))}
        </span>
      </div>
      <div role="progressbar" aria-label={total && restante > 0 ? "Tempo estimado da geração" : "Progresso da etapa"}
           aria-valuenow={fracao == null ? undefined : Math.floor(fracao * 100)}
           className="my-3 h-2 overflow-hidden rounded-full" style={{ background: "var(--borda)" }}>
        <div className="barra-geracao-b3 h-full rounded-full" style={{ width: fracao == null ? undefined : `${100 * fracao}%` }} />
      </div>
      <span className="font-medium tabular-nums" style={{ color: "var(--cor-info)" }}>{estimativa}</span>
    </div>
  )
}
