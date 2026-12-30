/**
 * As contas da animação de carregamento: moedas caem, formam pilhas cada vez mais altas e
 * uma linha de alta passa por cima delas. É ilustração, sem dado nenhum do usuário.
 * As moedas são feitas como o globo: letras verdes que giram, com um brilho que desce por elas.
 *
 * Tudo é função do tempo: quem desenha só passa os segundos e recebe onde cada coisa está.
 */

/** Altura do desenho nas medidas dele; `enquadrar` diz quanto ampliar para encher a tela. */
export const ALTURA = 210
/** Menor largura, nas medidas do desenho, em que as pilhas cabem sem se apertar. */
const LARGURA_MINIMA = 250
/** Segundos de uma volta: as pilhas sobem, a linha passa, tudo some e recomeça. */
export const CICLO = 7
/** Instante em que o desenho está completo; é o que vê quem pediu menos movimento. */
export const PRONTO = 5.8

export const PILHAS = [2, 3, 3, 5, 6, 8, 10]
const TOTAL = PILHAS.reduce((a, b) => a + b, 0)
const ENTRE_MOEDAS = 0.1
const QUEDA = 0.4
const BASE = 178
const DEGRAU = 12
/** Espessura da moeda. */
export const ESPESSURA = 10
/** Quanto a face da moeda aparece achatada, vista de lado. */
export const ACHATADO = 0.3

/** O mesmo alfabeto das letras do globo (`globo/cena.ts`). */
const LETRAS = "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワン0123456789$%+=<>*#"
/** Distância entre as letras em volta da moeda, em pixels. */
const ENTRE_LETRAS = 8.5

export interface Moeda { x: number; y: number; raio: number }
export interface Quadro {
  opacidade: number
  chao: { x0: number; x1: number; y: number }
  moedas: Moeda[]
  /** Pontos da linha de alta já percorridos; vazia enquanto as moedas caem. */
  linha: [number, number][]
}

const limitar = (x: number) => Math.max(0, Math.min(1, x))
const suave = (x: number) => { const u = limitar(x); return u * u * (3 - 2 * u) }

const sorte = (n: number) => { const x = Math.sin(n * 91.3458) * 47453.5453; return x - Math.floor(x) }

export interface Letra { x: number; y: number; letra: string; brilho: number; largura: number }

/** As letras da borda da moeda que estão de frente, aos `s` segundos. `largura` (0 a 1) é o
 *  quanto a letra se estreita ao virar para o lado. */
export function letrasDaMoeda({ x, y, raio }: Moeda, semente: number, s: number): Letra[] {
  const quantas = Math.round((Math.PI * 2 * raio) / ENTRE_LETRAS)
  const giro = s * 0.5 + sorte(semente) * Math.PI * 2
  const letras: Letra[] = []
  for (let i = 0; i < quantas; i++) {
    const angulo = (i / quantas) * Math.PI * 2 + giro
    const frente = Math.cos(angulo)
    if (frente < 0.15) continue
    const n = semente * 53 + i
    // O brilho do globo: uma cabeça clara que desce pela pilha e deixa cauda.
    const volta = s * 0.45 + sorte(Math.round(x)) - y / 150
    const cabeca = Math.exp(-(volta - Math.floor(volta)) * 5)
    letras.push({
      x: x + raio * Math.sin(angulo),
      y: y - ESPESSURA / 2 + raio * ACHATADO * frente,
      letra: LETRAS[Math.floor(sorte(n + Math.floor(s * 1.4 + sorte(n) * 10) * 7) * LETRAS.length)],
      brilho: Math.min(1, 0.35 + 0.65 * frente) * (0.55 + 0.45 * cabeca),
      largura: frente,
    })
  }
  return letras
}

/** Quanto ampliar o desenho para encher uma tela de `largura` por `altura` pixels, a largura que
 *  sobra nas medidas dele e o respiro em cima (o chão fica sempre embaixo). */
export function enquadrar(largura: number, altura: number) {
  const escala = Math.min(altura / ALTURA, largura / LARGURA_MINIMA)
  return { escala, largura: largura / escala, topo: altura - ALTURA * escala }
}

/** O desenho aos `s` segundos, para uma tela com `largura` (nas medidas do desenho). */
export function quadro(largura: number, s: number): Quadro {
  const t = s % CICLO
  const util = Math.min(largura - 40, 520)
  const x0 = (largura - util) / 2
  const passo = util / PILHAS.length
  const raio = Math.min(30, passo * 0.42)
  const centro = (i: number) => x0 + passo * (i + 0.5)

  const moedas: Moeda[] = []
  let ordem = 0
  PILHAS.forEach((altura, i) => {
    for (let j = 0; j < altura; j++, ordem++) {
      const queda = (t - ordem * ENTRE_MOEDAS) / QUEDA
      if (queda <= 0) continue
      const u = limitar(queda)
      const pouso = BASE - j * DEGRAU
      moedas.push({ x: centro(i), y: pouso - (1 - u * u) * (pouso + 12), raio })
    }
  })

  const linha: [number, number][] = []
  const andou = suave(t - TOTAL * ENTRE_MOEDAS - 0.3) * (PILHAS.length - 1)
  if (andou > 0) {
    const pontos = PILHAS.map((altura, i): [number, number] => [centro(i), BASE - altura * DEGRAU - 22])
    linha.push(pontos[0])
    for (let i = 1; i < pontos.length && andou > i - 1; i++) {
      const u = limitar(andou - i + 1)
      const [ax, ay] = pontos[i - 1]
      const [bx, by] = pontos[i]
      linha.push([ax + (bx - ax) * u, ay + (by - ay) * u])
    }
  }
  return {
    opacidade: 1 - suave((t - 6.3) / 0.6),
    chao: { x0, x1: x0 + util, y: BASE + DEGRAU },
    moedas, linha,
  }
}
