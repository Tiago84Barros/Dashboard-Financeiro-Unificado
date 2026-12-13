/** Ações que rodam o pipeline ou criam tabelas (Dados de mercado, Banco de dados). */
import { useState } from "react"
import type { Tom } from "@/types"
import type { DetalheJob, RespostaCriacao, RespostaExecucao } from "./tipos"

/** O que a tela mostra depois de uma ação: o recado e, quando há, o detalhe. */
export interface Saida { tom: Tom; mensagem: string; detalhes?: DetalheJob[]; erros?: string[] }

const TOM_EXECUCAO: Record<RespostaExecucao["tom"], Tom> = { ok: "positivo", alerta: "alerta", erro: "negativo" }

export const deExecucao = (r: RespostaExecucao): Saida =>
  ({ tom: TOM_EXECUCAO[r.tom] ?? "negativo", mensagem: r.mensagem, detalhes: r.detalhes })

export const deCriacao = (r: RespostaCriacao): Saida =>
  ({ tom: r.ok ? "positivo" : "negativo", mensagem: r.mensagem, erros: r.erros })

/**
 * Roda uma ação por vez e guarda a saída. `aoTerminar` relê a aba (com ou sem
 * erro: uma execução que falhou no meio pode ter gravado parte).
 */
export function useAcao(aoTerminar: () => void) {
  const [rodando, setRodando] = useState<string | null>(null)
  const [saida, setSaida] = useState<Saida | null>(null)
  const rodar = async (id: string, acao: () => Promise<Saida>) => {
    if (rodando) return
    setRodando(id)
    setSaida(null)
    try {
      setSaida(await acao())
    } catch (e) {
      setSaida({ tom: "negativo", mensagem: e instanceof Error ? e.message : String(e) })
    } finally {
      setRodando(null)
      aoTerminar()
    }
  }
  return { rodando, saida, rodar }
}

export type Acao = ReturnType<typeof useAcao>
