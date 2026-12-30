import { montarCarteiraIntegrada, montarCarteiraLiquidez, montarListaEstudo } from "./api"
import type { MemoriaCarteiraFii, Valores, ValoresIntegrada } from "./memoriaCarteira"
import type { CarteiraSpec, SpecIntegrada } from "./tipos"

// O botão "Gerar portfólio" de cada modo. Fica fora dos painéis de critérios porque o botão é um só
// e já está na tela enquanto os critérios carregam: recriá-lo na chegada deles perderia o clique.

export interface Comando { gerar: () => void; bloqueado: boolean }

export const assinatura = (v: Valores | ValoresIntegrada) =>
  JSON.stringify(Object.entries(v).sort(([a], [b]) => a.localeCompare(b)))

export const mensagemDe = (e: unknown) => (e instanceof Error ? e.message : String(e))

export const temVazio = (v: Valores | ValoresIntegrada) => Object.values(v).some((x) => x === "")

/** Valores de partida da Seleção integrada: os padrões que a API manda. */
export function padroes(spec: SpecIntegrada): ValoresIntegrada {
  const v: ValoresIntegrada = {}
  for (const c of [...spec.carteira, spec.incerteza, ...spec.macro]) v[c.chave] = c.padrao
  for (const o of [spec.pvp, ...spec.patrimoniais]) v[o.chave] = false
  v.macro_mode = spec.macro_modo_padrao
  return v
}

export function comandoLiquidez(spec: CarteiraSpec, mem: MemoriaCarteiraFii): Comando {
  const valores = mem.valores ?? spec.padrao
  const incompletos = temVazio(valores)
  const gerar = () => {
    if (incompletos) return
    const vale = mem.novaRodada()
    const enviados = assinatura(valores)
    const chave = crypto.randomUUID()
    mem.setExecucao({ tipo: "rodando", chave })
    // Montagem nova, lista-alvo nova: a sugestão de aporte anterior deixa de valer.
    mem.novaRodadaAporte()
    mem.setAporte({ tipo: "ocioso" })
    mem.setValorAporte(0)
    montarCarteiraLiquidez(valores as Record<string, number>, chave).then(
      (m) => { if (vale()) mem.setExecucao({ tipo: "pronto", m, enviados }) },
      (e: unknown) => { if (vale()) mem.setExecucao({ tipo: "erro", mensagem: mensagemDe(e) }) },
    )
  }
  return { gerar, bloqueado: incompletos || mem.execucao.tipo === "rodando" }
}

/** A lista do estudo não tem critério para ajustar: a regra é uma só. */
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

export function comandoIntegrada(spec: SpecIntegrada, mem: MemoriaCarteiraFii): Comando {
  const valores = mem.valoresIntegrada ?? padroes(spec)
  const incompletos = temVazio(valores)
  const gerar = () => {
    if (incompletos) return
    const vale = mem.novaRodadaIntegrada()
    const enviados = assinatura(valores)
    const chave = crypto.randomUUID()
    mem.setExecucaoIntegrada({ tipo: "rodando", chave })
    montarCarteiraIntegrada(valores, chave).then(
      (m) => { if (vale()) mem.setExecucaoIntegrada({ tipo: "pronto", m, enviados }) },
      (e: unknown) => { if (vale()) mem.setExecucaoIntegrada({ tipo: "erro", mensagem: mensagemDe(e) }) },
    )
  }
  return { gerar, bloqueado: incompletos || mem.execucaoIntegrada.tipo === "rodando" }
}
