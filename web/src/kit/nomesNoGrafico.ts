// Onde escrever o nome de cada ponto sem um cair em cima do outro. Conta pura, em pixels.

export interface PontoNaTela { x: number; y: number; nome?: string }
export interface Area { x: number; y: number; width: number; height: number }
export interface NomeNaTela { nome: string; x: number; y: number; ancora: "start" | "middle" | "end"; ligado: boolean; deX: number; deY: number }
interface Caixa { x0: number; y0: number; x1: number; y1: number }

const LARGURA_LETRA = 6.6
const ALTURA = 12
const RAIO = 6

const cruza = (a: Caixa, b: Caixa) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1

/** Lugares possíveis, do mais perto para o mais longe do ponto. Longe ganha um traço até o ponto. */
function lugares(p: PontoNaTela, nome: string) {
  const largura = nome.length * LARGURA_LETRA
  const saida: { caixa: Caixa; ancora: NomeNaTela["ancora"]; x: number; y: number; ligado: boolean }[] = []
  const por = (x: number, y: number, ancora: NomeNaTela["ancora"], ligado: boolean) => {
    const x0 = ancora === "start" ? x : ancora === "end" ? x - largura : x - largura / 2
    saida.push({ caixa: { x0, x1: x0 + largura, y0: y - ALTURA / 2, y1: y + ALTURA / 2 }, ancora, x, y, ligado })
  }
  por(p.x + RAIO + 2, p.y, "start", false)
  por(p.x - RAIO - 2, p.y, "end", false)
  por(p.x, p.y - RAIO - 7, "middle", false)
  por(p.x, p.y + RAIO + 7, "middle", false)
  for (const d of [26, 42, 58, 74]) {
    por(p.x, p.y - d, "middle", true)
    por(p.x + d / 2, p.y - d, "start", true)
    por(p.x - d / 2, p.y - d, "end", true)
    por(p.x, p.y + d, "middle", true)
    por(p.x + d / 2, p.y + d, "start", true)
    por(p.x - d / 2, p.y + d, "end", true)
  }
  return saida
}

/** Nunca cobre outro nome nem um ponto com nome; entre o que sobra, escolhe onde cobre menos pontos.
 *  Sem lugar livre, o nome não é escrito: ele continua na dica do ponto e nos cartões. */
export function posicionarNomes(comNome: PontoNaTela[], outros: PontoNaTela[], area: Area): NomeNaTela[] {
  const bola = (p: PontoNaTela): Caixa => ({ x0: p.x - RAIO, x1: p.x + RAIO, y0: p.y - RAIO, y1: p.y + RAIO })
  const fixos = comNome.map(bola)
  const soltos = outros.map(bola)
  const usados: Caixa[] = []
  const saida: NomeNaTela[] = []
  for (const p of [...comNome].sort((a, b) => a.y - b.y)) {
    if (!p.nome) continue
    const livres = lugares(p, p.nome).filter(({ caixa: c }) =>
      c.x0 >= area.x && c.x1 <= area.x + area.width && c.y0 >= area.y && c.y1 <= area.y + area.height
      && !usados.some((u) => cruza(c, u)) && !fixos.some((f) => cruza(c, f)))
    const nota = (l: (typeof livres)[number]) => soltos.filter((s) => cruza(l.caixa, s)).length + (l.ligado ? 1.5 : 0)
    const melhor = livres.reduce<(typeof livres)[number] | null>((m, l) => (m === null || nota(l) < nota(m) ? l : m), null)
    if (!melhor) continue
    usados.push(melhor.caixa)
    saida.push({ nome: p.nome, x: melhor.x, y: melhor.y, ancora: melhor.ancora, ligado: melhor.ligado, deX: p.x, deY: p.y })
  }
  return saida
}
