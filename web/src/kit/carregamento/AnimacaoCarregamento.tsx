import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { quadro, type Papel } from "./velas"
import "./carregamento.css"

const LADO = 14
const FONTE = `700 ${LADO - 1}px "MS Gothic", "Hiragino Kaku Gothic ProN", "Noto Sans CJK JP", monospace`
/** Letras trocam devagar: 20 quadros por segundo bastam e poupam a bateria do celular. */
const INTERVALO = 1000 / 20
const CORES: Record<Papel, string> = {
  chuva: "--cor-positivo", sobe: "--cor-positivo", desce: "--cor-info", agora: "--cor-alerta",
}

// Várias partes da tela podem carregar juntas: só a primeira anima, as outras ficam no texto.
let dono: symbol | null = null

function pintar(tela: HTMLCanvasElement, cores: Record<Papel, string>, s: number) {
  const ctx = tela.getContext("2d")
  const largura = tela.clientWidth
  const altura = tela.clientHeight
  if (!ctx || !largura || !altura) return
  const densidade = Math.min(2, window.devicePixelRatio || 1)
  const w = Math.round(largura * densidade)
  const h = Math.round(altura * densidade)
  if (tela.width !== w) tela.width = w
  if (tela.height !== h) tela.height = h
  ctx.setTransform(densidade, 0, 0, densidade, 0, 0)
  ctx.clearRect(0, 0, largura, altura)
  ctx.font = FONTE
  ctx.textAlign = "center"
  ctx.textBaseline = "middle"
  for (const c of quadro(Math.floor(largura / LADO), Math.floor(altura / LADO), s)) {
    ctx.globalAlpha = c.brilho
    ctx.fillStyle = cores[c.papel]
    ctx.fillText(c.letra, (c.coluna + 0.5) * LADO, (c.linha + 0.5) * LADO)
  }
}

function lerCores(): Record<Papel, string> {
  const estilo = getComputedStyle(document.documentElement)
  return Object.fromEntries(Object.entries(CORES).map(([papel, nome]) =>
    [papel, estilo.getPropertyValue(nome).trim() || "gray"])) as Record<Papel, string>
}

function Tela() {
  const ref = useRef<HTMLCanvasElement>(null)
  const parado = useMenosMovimento()

  useEffect(() => {
    const tela = ref.current
    if (!tela) return
    let cores = lerCores()
    let pedido = 0
    let ultimo = -Infinity
    // Quem pediu menos movimento vê o gráfico pronto, sem se mexer.
    const agora = () => (parado ? 20 : performance.now() / 1000 + 20)
    const passo = (ms: number) => {
      if (ms - ultimo >= INTERVALO) { ultimo = ms; pintar(tela, cores, agora()) }
      pedido = requestAnimationFrame(passo)
    }
    const repintar = () => pintar(tela, cores, agora())
    const tema = new MutationObserver(() => { cores = lerCores(); repintar() })
    tema.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] })
    window.addEventListener("resize", repintar)
    repintar()
    if (!parado) pedido = requestAnimationFrame(passo)
    return () => {
      cancelAnimationFrame(pedido)
      tema.disconnect()
      window.removeEventListener("resize", repintar)
    }
  }, [parado])

  return <canvas ref={ref} aria-hidden="true" className="animacao-carregamento" data-testid="animacao-carregamento" />
}

/** Espera de tela em branco: um gráfico de velas que se forma na chuva de letras do globo. */
export function AnimacaoCarregamento({ texto = "Carregando…" }: { texto?: string }) {
  const [eu] = useState(() => Symbol("carregamento"))
  const [anima, setAnima] = useState(false)

  // Antes da primeira pintura, para o texto não aparecer num lugar e pular para outro.
  useLayoutEffect(() => {
    if (dono !== null) return
    dono = eu
    setAnima(true)
    return () => { dono = null }
  }, [eu])

  return (
    <div className={anima ? "flex flex-col items-center gap-3 py-6" : undefined}>
      {anima && <Tela />}
      <p role="status" className="text-sm" style={{ color: "var(--texto-suave)" }}>{texto}</p>
    </div>
  )
}
