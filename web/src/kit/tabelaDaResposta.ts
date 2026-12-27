// Leitura das tabelas Markdown que a IA escreve na conversa. Aqui só se lê o que está no
// texto: o gráfico usa os números da própria tabela, e célula sem valor fica de fora.

export interface TabelaLida { cabecalho: string[]; linhas: string[][] }
export type Trecho = { tipo: "texto"; texto: string } | { tipo: "titulo"; texto: string } | { tipo: "tabela"; tabela: TabelaLida }
export interface Medida { indice: number; nome: string; barras: { rotulo: string; valor: number; texto: string }[] }

const SEPARADOR = /^\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?$/
const AUSENTE = /^(|[-–—]+|n\/?[ad]\.?|s\/d|não (divulgado|informado|disponível|se aplica|consultado)|sem dado|ausente)$/i
const NUMERO = /^(R\$|US\$|\$)?\s*([+\-−]?)\s*(\d[\d.,]*)\s*(%|x|p\.?p\.?|mil|mi|bi|milh(?:ão|ões)|bilh(?:ão|ões)|anos?|meses|dias)?\s*(a\.\s?a\.|a\.\s?m\.|\/dia|ao ano)?$/i
const MAX_BARRAS = 15

const semMarcas = (t: string) => t.replace(/\*\*|`/g, "").trim()

function celulas(linha: string): string[] {
  const miolo = linha.trim().replace(/^\|/, "").replace(/(?<!\\)\|$/, "")
  return miolo.split(/(?<!\\)\|/).map((c) => c.replace(/\\\|/g, "|").replace(/<br\s*\/?>/gi, " ").trim())
}

/** Separa a resposta em texto corrido, títulos e tabelas, na ordem em que aparecem. */
export function trechosDaResposta(texto: string): Trecho[] {
  const linhas = texto.split("\n")
  const trechos: Trecho[] = []
  let corrido: string[] = []
  const fechar = () => {
    if (corrido.some((l) => l.trim())) trechos.push({ tipo: "texto", texto: corrido.join("\n") })
    corrido = []
  }
  for (let i = 0; i < linhas.length; i++) {
    const linha = linhas[i].trim()
    const proxima = (linhas[i + 1] ?? "").trim()
    if (linha.includes("|") && proxima.includes("|") && SEPARADOR.test(proxima)
        && celulas(linha).length === celulas(proxima).length) {
      const cabecalho = celulas(linha)
      const corpo: string[][] = []
      for (i += 2; i < linhas.length && linhas[i].includes("|"); i++) {
        const lidas = celulas(linhas[i])
        // Célula a mais não some: fica junto da última coluna.
        const ultima = lidas.slice(cabecalho.length - 1).join(" | ")
        corpo.push(cabecalho.map((_, j) => (j === cabecalho.length - 1 ? ultima : lidas[j] ?? "")))
      }
      i--
      fechar()
      trechos.push({ tipo: "tabela", tabela: { cabecalho, linhas: corpo } })
      continue
    }
    const titulo = /^#{1,6}\s+(.+?)\s*#*$/.exec(linha) ?? /^\*\*([^*]+)\*\*:?$/.exec(linha)
    if (titulo) {
      fechar()
      trechos.push({ tipo: "titulo", texto: semMarcas(titulo[1]) })
    } else if (!/^(-{3,}|\*{3,}|_{3,})$/.test(linha)) {
      corrido.push(linha.replace(/^[*•]\s+/, "- "))
    }
  }
  fechar()
  return trechos
}

interface Lido { valor: number; unidade: string; milharDuvidoso: boolean; pontoDecimal: boolean; virgulaDecimal: boolean; duvidoso: boolean }

// Vírgula decimal do português: 12,5 ou 1.234,56. O resto com vírgula é inglês (1,000.00) ou
// ambíguo (1,000 pode ser mil ou um) e não vira barra.
const COM_VIRGULA = /^(\d+|\d{1,3}(\.\d{3})+),\d+$/
const MIL_OU_UM = /^[1-9]\d{0,2},\d{3}$/

function lerNumero(texto: string): Lido | null {
  const m = NUMERO.exec(texto)
  if (!m) return null
  const [, moeda = "", sinal, digitos, sufixo = "", periodo = ""] = m
  const temVirgula = digitos.includes(",")
  const temPonto = digitos.includes(".")
  const milhar = /^[1-9]\d{0,2}(\.\d{3})+$/.test(digitos)
  const duvidoso = temVirgula && (!COM_VIRGULA.test(digitos) || MIL_OU_UM.test(digitos))
  const normal = duvidoso ? digitos.replace(/[.,]/g, "") : temVirgula ? digitos.replace(/\./g, "").replace(",", ".") : milhar ? digitos.replace(/\./g, "") : digitos
  const valor = Number(normal)
  if (!Number.isFinite(valor)) return null
  return {
    valor: sinal && sinal !== "+" ? -valor : valor,
    unidade: `${moeda}|${sufixo}|${periodo}`.toLowerCase(),
    milharDuvidoso: milhar && !temVirgula, pontoDecimal: temPonto && !temVirgula && !milhar,
    virgulaDecimal: temVirgula, duvidoso,
  }
}

const ehAusente = (t: string) => AUSENTE.test(semMarcas(t))

/** Coluna só de números (com ou sem ausentes): alinha à direita. */
export function colunaNumerica(t: TabelaLida, indice: number): boolean {
  const cheias = t.linhas.map((l) => semMarcas(l[indice])).filter((c) => !ehAusente(c))
  return cheias.length > 0 && cheias.every((c) => lerNumero(c) !== null)
}

/** Colunas que cabem num gráfico de barras: uma unidade só, sem negativo e sem leitura duvidosa. */
export function medidasDaTabela(t: TabelaLida): Medida[] {
  const rotulos = t.cabecalho.findIndex((_, j) => !colunaNumerica(t, j))
  if (rotulos < 0) return []
  const linhas = t.linhas.filter((l) => !/^(total|média|media|soma|carteira)\b/i.test(semMarcas(l[rotulos])))
  if (linhas.length > MAX_BARRAS) return []
  return t.cabecalho.flatMap((nome, indice): Medida[] => {
    if (indice === rotulos || !colunaNumerica(t, indice)) return []
    const lidos = linhas.flatMap((l) => {
      const texto = semMarcas(l[indice])
      const lido = ehAusente(texto) ? null : lerNumero(texto)
      const rotulo = semMarcas(l[rotulos])
      return lido && !ehAusente(rotulo) ? [{ ...lido, texto, rotulo }] : []
    })
    if (lidos.length < 3 || new Set(lidos.map((l) => l.unidade)).size > 1) return []
    if (lidos.some((l) => l.valor < 0) || lidos.every((l) => l.valor === 0)) return []
    if (lidos.some((l) => l.duvidoso)) return []
    if (lidos.some((l) => l.pontoDecimal) && lidos.some((l) => l.milharDuvidoso || l.virgulaDecimal)) return []
    const semUnidade = lidos[0].unidade === "||"
    if (semUnidade && lidos.every((l) => Number.isInteger(l.valor) && l.valor >= 1900 && l.valor <= 2100)) return []
    if (/^(#|nº|n°|rank|ranking|posição|ano|ordem)$/i.test(semMarcas(nome))) return []
    return [{ indice, nome: semMarcas(nome), barras: lidos.map(({ rotulo, valor, texto }) => ({ rotulo, valor, texto })) }]
  })
}
