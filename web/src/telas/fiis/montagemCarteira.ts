import { montarListaEstudo } from "./api"
import type { MemoriaCarteiraFii } from "./memoriaCarteira"

export interface Comando { gerar: () => void; bloqueado: boolean }

export const mensagemDe = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** O botão "Gerar portfólio". A carteira não tem critério para ajustar: a regra é uma só. */
export function comandoEstudo(mem: MemoriaCarteiraFii): Comando {
  const { estudo } = mem
  const gerar = () => {
    const vale = estudo.novaRodada()
    const chave = crypto.randomUUID()
    estudo.setExecucao({ tipo: "rodando", chave })
    estudo.novaRodadaAporte()
    estudo.setAporte({ tipo: "ocioso" })
    estudo.setValorAporte(0)
    montarListaEstudo(chave).then(
      (m) => { if (vale()) estudo.setExecucao({ tipo: "pronto", m, enviados: "" }) },
      (e: unknown) => { if (vale()) estudo.setExecucao({ tipo: "erro", mensagem: mensagemDe(e) }) },
    )
  }
  return { gerar, bloqueado: estudo.execucao.tipo === "rodando" }
}
