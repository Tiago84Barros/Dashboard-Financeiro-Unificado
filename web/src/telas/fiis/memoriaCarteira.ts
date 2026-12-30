import { useRef, useState } from "react"
import type { AporteLiquidez, MontagemEstudo, MontagemIntegrada, MontagemLiquidez } from "./tipos"

export type Campo = number | ""
export type Valores = Record<string, Campo>
/** Controles da Seleção integrada: números, caixas de marcar e o modo macro. */
export type ValoresIntegrada = Record<string, Campo | boolean | string>

export type ExecucaoDe<M> =
  | { tipo: "ocioso" }
  | { tipo: "rodando"; chave: string }
  | { tipo: "pronto"; m: M; enviados: string }
  | { tipo: "erro"; mensagem: string }
export type Execucao = ExecucaoDe<MontagemLiquidez>
export type ExecucaoIntegrada = ExecucaoDe<MontagemIntegrada>

export type EstadoAporte =
  | { tipo: "ocioso" }
  | { tipo: "rodando" }
  | { tipo: "pronto"; a: AporteLiquidez; valor: number }
  | { tipo: "erro"; mensagem: string }

/** A montagem de um modo com lista-alvo e a sugestão de aporte dela: cada modo tem a sua. */
function useMontagem<M>() {
  const [execucao, setExecucao] = useState<ExecucaoDe<M>>({ tipo: "ocioso" })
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
  return { execucao, setExecucao, valorAporte, setValorAporte, aporte, setAporte, novaRodada, novaRodadaAporte }
}
export type MemoriaMontagem<M> = ReturnType<typeof useMontagem<M>>
export type MemoriaAporte = Omit<MemoriaMontagem<unknown>, "execucao" | "setExecucao" | "novaRodada">

/**
 * Critérios, montagem e aporte da aba 💼 Carteira-modelo, guardados por quem fica montado enquanto a
 * página está aberta (a tela, acima das abas). Assim a carteira montada não some ao trocar de aba e voltar.
 * `novaRodada`/`novaRodadaAporte` abrem um pedido e devolvem quem diz se ele ainda é o último: resposta
 * de pedido velho é ignorada.
 */
export function useMemoriaCarteiraFii() {
  const [valores, setValores] = useState<Valores | null>(null)
  const liquidez = useMontagem<MontagemLiquidez>()
  const estudo = useMontagem<MontagemEstudo>()
  const [modo, setModo] = useState<string | null>(null)
  const [valoresIntegrada, setValoresIntegrada] = useState<ValoresIntegrada | null>(null)
  const [execucaoIntegrada, setExecucaoIntegrada] = useState<ExecucaoIntegrada>({ tipo: "ocioso" })
  const rodadaIntegradaRef = useRef(0)
  const novaRodadaIntegrada = () => {
    const n = ++rodadaIntegradaRef.current
    return () => n === rodadaIntegradaRef.current
  }
  return { modo, setModo, valoresIntegrada, setValoresIntegrada, execucaoIntegrada, setExecucaoIntegrada,
           novaRodadaIntegrada, valores, setValores, ...liquidez, estudo }
}
export type MemoriaCarteiraFii = ReturnType<typeof useMemoriaCarteiraFii>
