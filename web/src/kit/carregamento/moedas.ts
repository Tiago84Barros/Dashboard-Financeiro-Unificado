/**
 * As contas da animação de carregamento: moedas caem, formam pilhas cada vez mais altas e
 * uma linha de alta passa por cima delas. É ilustração, sem dado nenhum do usuário.
 *
 * Tudo é função do tempo: quem desenha só passa os segundos e recebe onde cada coisa está.
 */

/** Altura do desenho, em pixels. A largura se adapta à tela. */
export const ALTURA = 210
/** Segundos de uma volta: as pilhas sobem, a linha passa, tudo some e recomeça. */
export const CICLO = 7
/** Instante em que o desenho está completo; é o que vê quem pediu menos movimento. */
export const PRONTO = 5.8

export const PILHAS = [2, 3, 3, 5, 6, 8, 10]
const TOTAL = PILHAS.reduce((a, b) => a + b, 0)
const ENTRE_MOEDAS = 0.1
const QUEDA = 0.4
const BASE = 178
const DEGRAU = 9
/** Espessura da moeda. */
export const ESPESSURA = 7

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

/** O desenho aos `s` segundos, para uma tela com `largura` pixels. */
export function quadro(largura: number, s: number): Quadro {
  const t = s % CICLO
  const util = Math.min(largura - 40, 520)
  const x0 = (largura - util) / 2
  const passo = util / PILHAS.length
  const raio = Math.min(26, passo * 0.4)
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
