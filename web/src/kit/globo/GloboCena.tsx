import { useEffect, useRef, useState } from "react"
import { criarCena } from "./cena"
import type { Alvo, CenaGlobo, Cores, Pais, Ritmo } from "./cena"
import { porcento } from "./geometria"
import type { Ligacao, Ponto } from "./geometria"

interface Props {
  pais: Pais
  ritmo: Ritmo
  parado: boolean
  pontos: Ponto[]
  ligacoes: Ligacao[]
  daCarteira: boolean
  descricao: string
  aoFalhar: () => void
}

function lerCores(): Cores {
  const estilo = getComputedStyle(document.documentElement)
  const cor = (nome: string) => estilo.getPropertyValue(nome).trim()
  return {
    terra: cor("--cor-positivo"), ponto: cor("--cor-info"), escolhida: cor("--cor-alerta"),
    esfera: cor("--cartao"), escuro: document.documentElement.classList.contains("dark"),
  }
}

/** Chega por importação tardia: é quem traz o three.js. */
export default function GloboCena({ pais, ritmo, parado, pontos, ligacoes, daCarteira, descricao, aoFalhar }: Props) {
  const caixa = useRef<HTMLDivElement>(null)
  const falhou = useRef(aoFalhar)
  const cena = useRef<CenaGlobo | null>(null)
  const [alvo, setAlvo] = useState<Alvo | null>(null)

  useEffect(() => { falhou.current = aoFalhar }, [aoFalhar])

  useEffect(() => {
    if (!caixa.current) return
    let nova: CenaGlobo
    try {
      nova = criarCena(caixa.current, pais, parado, { aoApontar: setAlvo, aoFalhar: () => falhou.current() })
    } catch {
      falhou.current()
      return
    }
    nova.definirCores(lerCores())
    cena.current = nova
    // O tema é uma classe no <html>, trocada por quem estiver com o botão.
    const tema = new MutationObserver(() => nova.definirCores(lerCores()))
    tema.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] })
    return () => { tema.disconnect(); cena.current = null; nova.destruir() }
  }, [pais, parado])

  // Depois da montagem, nesta ordem; cena nova (pais, parado) recebe tudo de novo.
  useEffect(() => {
    cena.current?.definirEmpresas(pontos, ligacoes, daCarteira)
  }, [pontos, ligacoes, daCarteira, pais, parado])
  useEffect(() => { cena.current?.definirRitmo(ritmo) }, [ritmo, pais, parado])

  return (
    <div className="relative h-full w-full select-none">
      <div ref={caixa} role="img" aria-label={descricao} className="h-full w-full" />
      {alvo && (
        <div className="pointer-events-none absolute z-10 max-w-64 rounded-md border px-3 py-2 text-xs shadow-lg"
             style={{
               background: "var(--cartao)", borderColor: "var(--borda)", color: "var(--texto)", top: alvo.y + 14,
               ...(alvo.x > alvo.largura / 2 ? { right: alvo.largura - alvo.x + 14 } : { left: alvo.x + 14 }),
             }}>
          <p className="font-semibold">{alvo.ponto.nome}</p>
          {alvo.ponto.tickers !== alvo.ponto.nome && <p>{alvo.ponto.tickers.split(" ").join(", ")}</p>}
          <p style={{ color: "var(--cor-positivo)" }}>
            {alvo.ponto.lugar}{alvo.ponto.parte !== null && `: ${porcento(alvo.ponto.parte)} do fundo`}
          </p>
          {alvo.ponto.detalhe && <p style={{ color: "var(--texto-suave)" }}>{alvo.ponto.detalhe}</p>}
          {alvo.ponto.setor && <p style={{ color: "var(--texto-suave)" }}>{alvo.ponto.setor}</p>}
        </div>
      )}
    </div>
  )
}
