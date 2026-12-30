/**
 * As contas da animação de carregamento: um gráfico de velas feito com as letras do globo.
 *
 * Tudo é função do tempo, sem estado guardado: um carregamento que termina e dá lugar a outro
 * continua o mesmo gráfico, em vez de recomeçar do zero. Os preços são inventados.
 */

/** O mesmo alfabeto das letras do globo (`globo/cena.ts`). */
export const LETRAS = "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワン0123456789$%+=<>*#"

/** Cada vela ocupa duas colunas de letras e deixa uma livre. */
export const COLUNAS_POR_VELA = 3
const VELAS_POR_SEGUNDO = 1.5

export function sorte(n: number): number {
  const x = Math.sin(n * 91.3458) * 47453.5453
  return x - Math.floor(x)
}

/** Preço inventado, de 0 a 1, no instante `t` (em velas). */
export function preco(t: number): number {
  const onda = Math.sin(t * 0.21) * 0.34 + Math.sin(t * 0.083 + 1.7) * 0.3 + Math.sin(t * 1.9 + 0.4) * 0.22 + Math.sin(t * 2.7) * 0.12
  return Math.min(1, Math.max(0, 0.5 + onda * 0.52))
}

export interface Vela { abre: number; fecha: number; alta: number; baixa: number }

/** Vela de número `i`; `parte` (0 a 1) é quanto dela já se formou. */
export function vela(i: number, parte = 1): Vela {
  const abre = preco(i)
  const fecha = preco(i + parte)
  return {
    abre, fecha,
    alta: Math.min(1, Math.max(abre, fecha) + 0.14 * parte * sorte(i + 3)),
    baixa: Math.max(0, Math.min(abre, fecha) - 0.14 * parte * sorte(i + 11)),
  }
}

export type Papel = "chuva" | "sobe" | "desce" | "agora"
export interface Celula { coluna: number; linha: number; letra: string; papel: Papel; brilho: number }

/** Todas as letras de um quadro, para uma grade de `colunas` × `linhas`, aos `s` segundos. */
export function quadro(colunas: number, linhas: number, s: number): Celula[] {
  const celulas: Celula[] = []
  const t = s * VELAS_POR_SEGUNDO
  const atual = Math.floor(t)
  // Margem de cima e de baixo, para o gráfico não encostar na borda.
  const linhaDo = (p: number) => Math.round(1 + (1 - p) * (linhas - 3))
  const linhaAgora = linhaDo(preco(t))

  for (let coluna = 0; coluna < colunas; coluna++) {
    // A vela em formação fica perto da direita; as anteriores andam para a esquerda.
    const daDireita = colunas - 1 - COLUNAS_POR_VELA - coluna
    const atras = Math.floor(daDireita / COLUNAS_POR_VELA)
    const posicao = ((daDireita % COLUNAS_POR_VELA) + COLUNAS_POR_VELA) % COLUNAS_POR_VELA
    const v = atras >= 0 && posicao < 2 ? vela(atual - atras, atras === 0 ? t - atual : 1) : null
    const topo = v ? linhaDo(Math.max(v.abre, v.fecha)) : 0
    const fundo = v ? linhaDo(Math.min(v.abre, v.fecha)) : -1
    const alta = v ? linhaDo(v.alta) : 0
    const baixa = v ? linhaDo(v.baixa) : -1

    for (let linha = 0; linha < linhas; linha++) {
      const semente = coluna * 53 + linha
      const letra = LETRAS[Math.floor(sorte(semente + Math.floor(s * 1.4 + sorte(semente) * 10) * 7) * LETRAS.length)]
      // A mesma chuva do globo: uma cabeça clara que desce e deixa cauda.
      const volta = s * (0.10 + 0.14 * sorte(coluna)) + sorte(coluna + 7) - linha / linhas
      const cabeca = Math.exp(-(volta - Math.floor(volta)) * 7)

      if (v && linha >= topo && linha <= fundo) {
        celulas.push({ coluna, linha, letra, papel: atras === 0 ? "agora" : v.fecha >= v.abre ? "sobe" : "desce",
                       brilho: 0.72 + 0.28 * cabeca })
      } else if (v && posicao === 1 && linha >= alta && linha <= baixa) {
        celulas.push({ coluna, linha, letra: "|", papel: atras === 0 ? "agora" : v.fecha >= v.abre ? "sobe" : "desce", brilho: 0.6 })
      } else if (linha === linhaAgora && coluna % 2 === 0) {
        celulas.push({ coluna, linha, letra: "-", papel: "agora", brilho: 0.45 })
      } else {
        const brilho = 0.05 + 0.4 * cabeca
        if (brilho > 0.07) celulas.push({ coluna, linha, letra, papel: "chuva", brilho })
      }
    }
  }
  return celulas
}
