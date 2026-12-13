import { useRef, useState } from "react"
import type { AporteLiquidez, MontagemLiquidez } from "./tipos"

export type Campo = number | ""
export type Valores = Record<string, Campo>

export type Execucao =
  | { tipo: "ocioso" }
  | { tipo: "rodando" }
  | { tipo: "pronto"; m: MontagemLiquidez; enviados: string }
  | { tipo: "erro"; mensagem: string }

export type EstadoAporte =
  | { tipo: "ocioso" }
  | { tipo: "rodando" }
  | { tipo: "pronto"; a: AporteLiquidez; valor: number }
  | { tipo: "erro"; mensagem: string }

/**
 * Critérios, montagem e aporte da aba 💼 Carteira-modelo, guardados por quem fica montado enquanto a
 * página está aberta (a tela, acima das abas). Assim a carteira montada não some ao trocar de aba e voltar.
 * `novaRodada`/`novaRodadaAporte` abrem um pedido e devolvem quem diz se ele ainda é o último: resposta
 * de pedido velho é ignorada.
 */
export function useMemoriaCarteiraFii() {
  const [valores, setValores] = useState<Valores | null>(null)
  const [execucao, setExecucao] = useState<Execucao>({ tipo: "ocioso" })
  const [valorAporte, setValorAporte] = useState<Campo>(0)
  const [aporte, setAporte] = useState<EstadoAporte>({ tipo: "ocioso" })
  const rodadaRef = useRef(0)
  const rodadaAporteRef = useRef(0)
  const novaRodada = () => {
    const n = ++rodadaRef.current
    return () => n === rodadaRef.current
  }
  const novaRodadaAporte = () => {
    const n = ++rodadaAporteRef.current
    return () => n === rodadaAporteRef.current
  }
  return { valores, setValores, execucao, setExecucao, valorAporte, setValorAporte, aporte, setAporte,
           novaRodada, novaRodadaAporte }
}
export type MemoriaCarteiraFii = ReturnType<typeof useMemoriaCarteiraFii>
