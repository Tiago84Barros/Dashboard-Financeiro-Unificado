import { useEffect, useState } from "react"
import { buscarJson } from "@/lib/api"
import "./progressoPortfolio.css"

interface Andamento {
  etapa?: string
  fracao: number | null
  duracao_estimada: number | null
  decorrido: number
  restante_etapa: number | null
}

const rotas = {
  b3: "/api/empresas-b3/criacao",
  us: "/api/empresas-americanas/criacao",
  fiis: "/api/fiis/carteira",
  global: "/api/portfolio-global",
}

function tempo(segundos: number) {
  return [Math.floor(segundos / 60), segundos % 60].map(n => String(n).padStart(2, "0")).join(":")
}

export function ProgressoPortfolio({ chave, nota, modo }: { chave: string; nota: string; modo: keyof typeof rotas }) {
  const [inicio] = useState(() => performance.now())
  const [agora, setAgora] = useState(inicio)
  const [leitura, setLeitura] = useState<{ dados: Andamento; instante: number }>()

  useEffect(() => {
    let ativo = true
    let consultando = false
    const timer = setInterval(async () => {
      setAgora(performance.now())
      if (consultando) return
      consultando = true
      try {
        const dados = await buscarJson<Andamento>(`${rotas[modo]}/progresso/${chave}`)
        if (ativo && dados.etapa) setLeitura({ dados, instante: performance.now() })
      } catch {
        // A geração continua mesmo se uma consulta de andamento falhar.
        if (ativo) setLeitura(undefined)
      } finally {
        consultando = false
      }
    }, 1000)
    return () => { ativo = false; clearInterval(timer) }
  }, [chave, modo])

  const d = leitura?.dados
  const decorrido = Math.max(d?.decorrido ?? 0, (agora - inicio) / 1000)
  const atraso = leitura ? Math.max(0, (agora - leitura.instante) / 1000) : 0
  const total = d?.duracao_estimada
  const restante = total && d ? total - d.decorrido - atraso : (d?.restante_etapa ?? 0) - atraso
  const fracao = total && d && restante > 0 ? (d.decorrido + atraso) / total : d?.fracao
  const estimativa = restante > 0
    ? `${total ? "Tempo restante estimado" : "Estimativa para os segmentos"} · ${tempo(Math.ceil(restante))}`
    : total ? "A geração está levando mais tempo que o previsto"
    : d && modo !== "b3" ? "Ainda não há histórico para estimar o tempo restante." : "Calculando estimativa…"

  return (
    <div className="rounded-xl border p-4 text-sm" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <strong role="status">{d?.etapa ?? nota}</strong>
        <span className="tabular-nums" style={{ color: "var(--texto-suave)" }}>
          Tempo decorrido · {tempo(Math.floor(decorrido))}
        </span>
      </div>
      <div role="progressbar" aria-label={total && restante > 0 ? "Tempo estimado da geração" : "Progresso da etapa"}
           aria-valuenow={fracao == null ? undefined : Math.floor(fracao * 100)}
           className="my-3 h-2 overflow-hidden rounded-full" style={{ background: "var(--borda)" }}>
        <div className="barra-geracao-portfolio h-full rounded-full" style={{ width: fracao == null ? undefined : `${100 * fracao}%` }} />
      </div>
      <span className="font-medium tabular-nums" style={{ color: "var(--cor-info)" }}>{estimativa}</span>
    </div>
  )
}
