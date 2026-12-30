import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { ALTURA, ESPESSURA, PRONTO, quadro, type Moeda } from "./moedas"
import "./carregamento.css"

const CORES = { moeda: "--moeda", borda: "--moeda-borda", linha: "--cor-positivo", chao: "--borda" }
type Cores = Record<keyof typeof CORES, string>

// Uma tela costuma esperar duas ou três vezes seguidas (sessão, tela, dados): se a pausa entre
// elas for curta, as moedas continuam de onde estavam; senão, começam a cair do zero.
const EMENDA = 1.5
let inicio = 0
let ultimaVez = -Infinity

// Várias partes da tela podem carregar juntas: só a primeira anima, as outras ficam no texto.
let dono: symbol | null = null

function pintarMoeda(ctx: CanvasRenderingContext2D, { x, y, raio }: Moeda, cores: Cores) {
  const oval = (cy: number, r: number) => { ctx.beginPath(); ctx.ellipse(x, cy, r, r * 0.3, 0, 0, Math.PI * 2) }
  const topo = y - ESPESSURA
  ctx.fillStyle = cores.borda
  oval(y, raio); ctx.fill()
  ctx.fillRect(x - raio, topo, raio * 2, ESPESSURA)
  ctx.fillStyle = cores.moeda
  oval(topo, raio); ctx.fill()
  ctx.strokeStyle = cores.borda
  ctx.lineWidth = 1
  oval(topo, raio * 0.64); ctx.stroke()
}

function pintar(tela: HTMLCanvasElement, cores: Cores, s: number) {
  const ctx = tela.getContext("2d")
  const largura = tela.clientWidth
  if (!ctx || !largura) return
  const densidade = Math.min(2, window.devicePixelRatio || 1)
  const w = Math.round(largura * densidade)
  const h = Math.round(ALTURA * densidade)
  if (tela.width !== w) tela.width = w
  if (tela.height !== h) tela.height = h
  ctx.setTransform(densidade, 0, 0, densidade, 0, 0)
  ctx.clearRect(0, 0, largura, ALTURA)

  const { opacidade, chao, moedas, linha } = quadro(largura, s)
  ctx.globalAlpha = opacidade
  ctx.strokeStyle = cores.chao
  ctx.lineWidth = 1
  ctx.beginPath(); ctx.moveTo(chao.x0, chao.y); ctx.lineTo(chao.x1, chao.y); ctx.stroke()
  for (const m of moedas) pintarMoeda(ctx, m, cores)
  if (linha.length) {
    ctx.strokeStyle = ctx.fillStyle = cores.linha
    ctx.lineWidth = 3
    ctx.lineJoin = ctx.lineCap = "round"
    ctx.beginPath()
    linha.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
    ctx.stroke()
    const [x, y] = linha[linha.length - 1]
    ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2); ctx.fill()
  }
}

function lerCores(): Cores {
  const estilo = getComputedStyle(document.documentElement)
  return Object.fromEntries(Object.entries(CORES).map(([papel, nome]) =>
    [papel, estilo.getPropertyValue(nome).trim() || "gray"])) as Cores
}

function Tela() {
  const ref = useRef<HTMLCanvasElement>(null)
  const parado = useMenosMovimento()

  useEffect(() => {
    const tela = ref.current
    if (!tela) return
    let cores = lerCores()
    let pedido = 0
    const relogio = () => performance.now() / 1000
    if (relogio() - ultimaVez > EMENDA) inicio = relogio()
    // Quem pediu menos movimento vê as pilhas prontas, sem se mexer.
    const agora = () => (parado ? PRONTO : relogio() - inicio)
    const passo = () => {
      pintar(tela, cores, agora())
      pedido = requestAnimationFrame(passo)
    }
    const repintar = () => pintar(tela, cores, agora())
    const tema = new MutationObserver(() => { cores = lerCores(); repintar() })
    tema.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] })
    window.addEventListener("resize", repintar)
    repintar()
    if (!parado) pedido = requestAnimationFrame(passo)
    return () => {
      ultimaVez = relogio()
      cancelAnimationFrame(pedido)
      tema.disconnect()
      window.removeEventListener("resize", repintar)
    }
  }, [parado])

  return <canvas ref={ref} aria-hidden="true" className="animacao-carregamento" data-testid="animacao-carregamento" />
}

/** Espera de tela em branco: moedas que caem, viram pilhas e puxam uma linha de alta. */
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
