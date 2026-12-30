import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { ACHATADO, ESPESSURA, PRONTO, enquadrar, letrasDaMoeda, quadro, type Moeda } from "./moedas"
import "./carregamento.css"

// As cores do globo: letras verdes sobre a cor do cartão e ligações azuis.
const CORES = { letra: "--cor-positivo", corpo: "--cartao", linha: "--cor-info", chao: "--borda" }
type Cores = Record<keyof typeof CORES, string> & { escuro: boolean }
const FONTE = '"MS Gothic", "Hiragino Kaku Gothic ProN", "Noto Sans CJK JP", monospace'

// Uma tela costuma esperar duas ou três vezes seguidas (sessão, tela, dados): se a pausa entre
// elas for curta, as moedas continuam de onde estavam; senão, começam a cair do zero.
const EMENDA = 1.5
let inicio = 0
let ultimaVez = -Infinity

// Várias partes da tela podem carregar juntas: só a primeira anima, as outras ficam no texto.
let dono: symbol | null = null

function pintarMoeda(
  ctx: CanvasRenderingContext2D, m: Moeda, semente: number, s: number, opacidade: number, cores: Cores,
) {
  const { x, y, raio } = m
  const topo = y - ESPESSURA
  const oval = (cy: number, r: number) => { ctx.beginPath(); ctx.ellipse(x, cy, r, r * ACHATADO, 0, 0, Math.PI * 2) }

  // Corpo da cor do cartão: tapa a moeda de baixo, como a esfera tapa o outro lado do globo.
  ctx.globalAlpha = opacidade
  ctx.fillStyle = cores.corpo
  ctx.beginPath()
  ctx.ellipse(x, topo, raio, raio * ACHATADO, 0, Math.PI, Math.PI * 2)
  ctx.ellipse(x, y, raio, raio * ACHATADO, 0, 0, Math.PI)
  ctx.closePath()
  ctx.fill()
  ctx.strokeStyle = ctx.fillStyle = cores.letra
  ctx.lineWidth = 1
  ctx.globalAlpha = opacidade * 0.5
  ctx.stroke()
  oval(topo, raio)
  ctx.stroke()
  ctx.globalAlpha = opacidade * 0.16
  ctx.fill()

  const escrever = (letra: string, lx: number, ly: number, largura: number, altura: number, brilho: number) => {
    ctx.save()
    ctx.translate(lx, ly)
    ctx.scale(largura, altura)
    ctx.globalAlpha = opacidade * brilho
    ctx.fillStyle = cores.letra
    ctx.fillText(letra, 0, 0)
    // No escuro, a cabeça do brilho clareia, como no globo.
    if (cores.escuro && brilho > 0.75) {
      ctx.globalAlpha = opacidade * (brilho - 0.75) * 2.4
      ctx.fillStyle = "#fff"
      ctx.fillText(letra, 0, 0)
    }
    ctx.restore()
  }
  ctx.textAlign = "center"
  ctx.textBaseline = "middle"
  ctx.font = `700 9px ${FONTE}`
  for (const l of letrasDaMoeda(m, semente, s)) escrever(l.letra, l.x, l.y, l.largura, 1, l.brilho)
  // O cifrão deitado na face é o que faz dela uma moeda.
  ctx.font = `700 ${Math.round(raio * 1.1)}px ${FONTE}`
  escrever("$", x, topo, 1.3, ACHATADO * 1.35, 0.9)
}

function pintar(tela: HTMLCanvasElement, cores: Cores, s: number) {
  const ctx = tela.getContext("2d")
  const { clientWidth, clientHeight } = tela
  if (!ctx || !clientWidth || !clientHeight) return
  const densidade = Math.min(2, window.devicePixelRatio || 1)
  const w = Math.round(clientWidth * densidade)
  const h = Math.round(clientHeight * densidade)
  if (tela.width !== w) tela.width = w
  if (tela.height !== h) tela.height = h
  ctx.setTransform(1, 0, 0, 1, 0, 0)
  ctx.clearRect(0, 0, w, h)
  const { escala, largura, topo } = enquadrar(clientWidth, clientHeight)
  ctx.setTransform(densidade * escala, 0, 0, densidade * escala, 0, topo * densidade)

  const { opacidade, chao, moedas, linha } = quadro(largura, s)
  ctx.globalAlpha = opacidade
  ctx.strokeStyle = cores.chao
  ctx.lineWidth = 1
  ctx.beginPath(); ctx.moveTo(chao.x0, chao.y); ctx.lineTo(chao.x1, chao.y); ctx.stroke()
  moedas.forEach((m, i) => pintarMoeda(ctx, m, i, s, opacidade, cores))
  ctx.globalAlpha = opacidade
  if (linha.length) {
    ctx.strokeStyle = ctx.fillStyle = cores.linha
    ctx.lineWidth = 3
    ctx.lineJoin = ctx.lineCap = "round"
    ctx.beginPath()
    linha.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)))
    ctx.stroke()
    const [x, y] = linha[linha.length - 1]
    ctx.beginPath(); ctx.arc(x, y, 5, 0, Math.PI * 2); ctx.fill()
    ctx.globalAlpha = opacidade * 0.25
    ctx.beginPath(); ctx.arc(x, y, 10, 0, Math.PI * 2); ctx.fill()
  }
}

function lerCores(): Cores {
  const estilo = getComputedStyle(document.documentElement)
  const cor = (nome: string) => estilo.getPropertyValue(nome).trim() || "gray"
  return {
    letra: cor(CORES.letra), corpo: cor(CORES.corpo), linha: cor(CORES.linha), chao: cor(CORES.chao),
    escuro: document.documentElement.classList.contains("dark"),
  }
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

/** Espera de tela em branco: moedas de letras, como o globo, que caem, viram pilhas e puxam uma linha de alta. */
export function AnimacaoCarregamento({ texto = "Carregando…" }: { texto?: string }) {
  const [eu] = useState(() => Symbol("carregamento"))
  const caixa = useRef<HTMLDivElement>(null)
  // Onde a espera começa na página; `null` enquanto outra parte da tela é que anima.
  const [inicioNaPagina, setInicioNaPagina] = useState<number | null>(null)
  const anima = inicioNaPagina !== null

  // Antes da primeira pintura, para o texto não aparecer num lugar e pular para outro.
  useLayoutEffect(() => {
    if (dono !== null) return
    dono = eu
    setInicioNaPagina(Math.round((caixa.current?.getBoundingClientRect().top ?? 0) + window.scrollY))
    return () => { dono = null }
  }, [eu])

  return (
    // Ocupa o que sobra da janela abaixo do que já está na tela, com o desenho no meio.
    <div ref={caixa} className={anima ? "espera-carregamento" : undefined}
         style={anima ? { minHeight: `calc(100dvh - ${inicioNaPagina}px - 1.5rem)` } : undefined}>
      {anima && <Tela />}
      <p role="status" className="text-sm" style={{ color: "var(--texto-suave)" }}>{texto}</p>
    </div>
  )
}
