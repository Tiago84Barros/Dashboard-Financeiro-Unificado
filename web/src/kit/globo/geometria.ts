/** Contas do globo, sem three.js nem React: dá para testar sem placa de vídeo. */

export interface DadoGlobo {
  disponivel: true
  gerado_em: string
  fonte: string
  lugares: [nome: string, lat: number, lon: number][]
  setores: string[]
  /**
   * [tickers separados por espaço, nome, índice do setor (-1 = sem), índice do lugar, detalhe?, lugares?]
   * `lugares` só existe nos fundos: todos os estados com imóvel e a parte (0 a 1) do fundo em cada um, o principal primeiro.
   * As partes podem somar menos que 1: o que falta é o que o fundo não diz onde fica.
   */
  empresas: [string, string, number, number, string?, [lugar: number, parte: number | null][]?, tipo?: string][]
  sem_lugar: string[]
}

export interface Selecionada { ticker: string; peso: number | null }

export interface Ponto {
  tickers: string
  nome: string
  setor: string | null
  lugar: string
  detalhe: string | null
  lat: number
  lon: number
  /** 0 a 1; no portfólio cresce com o peso e com a parte do fundo neste lugar. */
  tamanho: number
  /** Parte do fundo neste lugar, na medida que `detalhe` explica; `null` quando é uma sede ou quando o fundo não declara. */
  parte: number | null
  /** Falso nos demais estados de um fundo que já tem o seu ponto principal. */
  principal: boolean
}

/** Onde cada fundo tem imóvel, para escrever ao lado do globo. */
export interface Distribuicao {
  tickers: string
  lugares: [nome: string, parte: number | null][]
  /** Parte do fundo sem estado informado; 0 quando é só arredondamento. */
  semEstado: number
  /** O que há nos lugares, quando não é imóvel do fundo. */
  tipo: string | null
}

export type Ligacao = [de: number, para: number]
export type Vetor = [number, number, number]

const GRAU = Math.PI / 180
const ANGULO_AUREO = Math.PI * (3 - Math.sqrt(5))

/** Longitude 0 fica de frente para +z; o norte é +y. */
export function posicao(lat: number, lon: number, raio = 1): Vetor {
  const c = Math.cos(lat * GRAU) * raio
  return [c * Math.sin(lon * GRAU), Math.sin(lat * GRAU) * raio, c * Math.cos(lon * GRAU)]
}

/** O mais perto que a roda do mouse chega; o globo tem raio 1. */
export const PERTO = 1.5

/** Nova distância da câmera depois de um giro da roda: de `PERTO` até a distância normal do país. */
export function ampliar(distancia: number, normal: number, giro: number): number {
  // Na altura sobre o chão, e não no centro: cada giro aproxima na mesma proporção.
  const altura = (distancia - 1) * Math.exp(giro * 0.0015)
  return Math.min(normal, Math.max(PERTO, 1 + altura))
}

/** Quantos radianos separam o centro do globo do ponto dele visto a `angulo` do meio da tela. */
export function anguloNoGlobo(distancia: number, angulo: number): number {
  return Math.asin(Math.max(-1, Math.min(1, distancia * Math.sin(angulo)))) - angulo
}

/**
 * Giro do globo (graus) que mantém debaixo do mouse o mesmo ponto quando a câmera vai de `de` para `para`.
 * `x` e `y` são as tangentes da direção do mouse a partir do meio da tela, para a direita e para cima.
 */
export function ancorar(
  lat: number, lon: number, de: number, para: number, x: number, y: number,
): { lat: number; lon: number } {
  const r = Math.hypot(x, y)
  if (!r) return { lat, lon }
  // O ponto da esfera que o mouse vê, com a câmera em cada distância.
  const visto = (distancia: number) => {
    const angulo = anguloNoGlobo(distancia, Math.atan(r))
    return { x: Math.sin(angulo) * x / r, y: Math.sin(angulo) * y / r, z: Math.cos(angulo) }
  }
  // O mesmo ponto sem a inclinação do globo: a altura só depende da latitude, a volta só da longitude.
  const semInclinar = (p: { x: number; y: number; z: number }, inclinacao: number) => {
    const c = Math.cos(inclinacao), s = Math.sin(inclinacao)
    return { altura: c * p.y + s * p.z, volta: Math.atan2(p.x, c * p.z - s * p.y) }
  }
  const volta = (a: number) => Math.atan2(Math.sin(a), Math.cos(a))
  const antes = lat * Math.PI / 180
  const ponto = semInclinar(visto(de), antes)
  const alvo = visto(para)
  const base = Math.atan2(alvo.y, alvo.z)
  const s = Math.asin(Math.max(-1, Math.min(1, ponto.altura / Math.hypot(alvo.y, alvo.z))))
  // Duas inclinações põem o ponto na mesma altura; vale a que menos mexe no globo.
  const [giro] = [s - base - antes, Math.PI - s - base - antes].map(volta).sort((a, b) => Math.abs(a) - Math.abs(b))
  const nova = Math.max(-70, Math.min(70, lat + giro * 180 / Math.PI))
  const depois = semInclinar(alvo, nova * Math.PI / 180)
  return { lat: nova, lon: lon + volta(ponto.volta - depois.volta) * 180 / Math.PI }
}

/** Grade de 1 grau, 360 x 180 bits, de norte a sul e de oeste a leste. */
export function lerMascara(base64: string): (lat: number, lon: number) => boolean {
  const bits = atob(base64)
  return (lat, lon) => {
    const linha = Math.min(179, Math.max(0, Math.floor(90 - lat)))
    const coluna = ((Math.floor(lon + 180) % 360) + 360) % 360
    const i = linha * 360 + coluna
    return (bits.charCodeAt(i >> 3) >> (i & 7) & 1) === 1
  }
}

/** Vários mercados num globo só. Setores e lugares seguem separados: cada mercado tem a sua régua. */
export function juntarDados(dados: DadoGlobo[]): DadoGlobo {
  const junto: DadoGlobo = {
    disponivel: true, gerado_em: dados.map((d) => d.gerado_em).sort()[0] ?? "",
    fonte: dados.map((d) => d.fonte).join(" · "), lugares: [], setores: [], empresas: [], sem_lugar: [],
  }
  for (const d of dados) {
    const setores = junto.setores.length, lugares = junto.lugares.length
    for (const [tickers, nome, setor, lugar, detalhe, locais, tipo] of d.empresas) {
      junto.empresas.push([tickers, nome, setor < 0 ? -1 : setor + setores, lugar + lugares, detalhe,
        locais?.map(([onde, parte]) => [onde + lugares, parte]), tipo])
    }
    junto.lugares.push(...d.lugares)
    junto.setores.push(...d.setores)
    junto.sem_lugar.push(...d.sem_lugar)
  }
  return junto
}

/** Linhas em diferenças inteiras viram pares de pontos (segmentos) sobre a esfera. */
export function segmentos(linhas: number[][], escala: number, raio: number): Float32Array {
  const saida: number[] = []
  for (const linha of linhas) {
    let x = 0, y = 0
    let anterior: Vetor | null = null
    for (let i = 0; i < linha.length; i += 2) {
      x += linha[i]
      y += linha[i + 1]
      const atual = posicao(y / escala, x / escala, raio)
      if (anterior) saida.push(...anterior, ...atual)
      anterior = atual
    }
  }
  return new Float32Array(saida)
}

/** Colunas de caracteres sobre a terra. O passo dobra perto dos polos para não amontoar. */
export function caracteres(terra: (lat: number, lon: number) => boolean, passo = 1.5) {
  const pontos: { lat: number; lon: number; coluna: number }[] = []
  for (let lat = 84; lat > -84; lat -= passo) {
    const salto = Math.abs(lat) < 50 ? 1 : Math.abs(lat) < 70 ? 2 : 4
    for (let coluna = 0; coluna * passo < 360; coluna += salto) {
      const lon = coluna * passo - 180
      if (terra(lat, lon)) pontos.push({ lat, lon, coluna })
    }
  }
  return pontos
}

/** Quem divide o mesmo lugar é arrumado em espiral em volta do centro dele. */
export function espalhar(lat: number, lon: number, i: number, passo: number): [number, number] {
  const raio = passo * Math.sqrt(i)
  const angulo = i * ANGULO_AUREO
  return [lat + raio * Math.sin(angulo), lon + raio * Math.cos(angulo) / Math.max(0.2, Math.cos(lat * GRAU))]
}

/** Um ponto por empresa e, nos fundos, um por estado com imóvel. */
function montar(dado: DadoGlobo, indices: number[], passo: number, tamanho: (i: number) => number): Ponto[] {
  const ocupados = new Map<number, number>()
  return indices.flatMap((i) => {
    const [tickers, nome, setor, lugar, detalhe, locais] = dado.empresas[i]
    return (locais ?? [[lugar, null] as [number, null]]).map(([onde, parte], k): Ponto => {
      const n = ocupados.get(onde) ?? 0
      ocupados.set(onde, n + 1)
      const [rotulo, latCentro, lonCentro] = dado.lugares[onde]
      // O ponto do fundo diz o estado: mais junto, para não cair no estado vizinho.
      const [lat, lon] = espalhar(latCentro, lonCentro, n, locais ? Math.min(passo, 0.9) : passo)
      return {
        tickers, nome, lugar: rotulo, lat, lon, parte, principal: k === 0,
        tamanho: tamanho(i) * (locais ? Math.sqrt(parte ?? 0.05) : 1),
        setor: setor >= 0 ? dado.setores[setor] : null, detalhe: detalhe || null,
      }
    })
  })
}

/** "58%"; fatia pequena não vira "0%". */
export const porcento = (parte: number) => (parte < 0.005 ? "menos de 1%" : `${Math.round(parte * 100)}%`)

/** Quantas empresas ou fundos há nos pontos: um fundo tem um ponto por estado. */
export const contarEmpresas = (pontos: Ponto[]) => pontos.filter((p) => p.principal).length

export function todasAsEmpresas(dado: DadoGlobo): Ponto[] {
  return montar(dado, dado.empresas.map((_, i) => i), 0.17, () => 0)
}

/** O mesmo corte de `FALTA_MINIMA` em `scripts/gerar_globo_empresas.py`. */
const FALTA_MINIMA = 0.05

const limpo = (ticker: string) => ticker.trim().toUpperCase().replace(/\.SA$/, "")

/** Só as escolhidas, da mais pesada para a mais leve; quem não tem lugar é devolvida à parte. */
export function empresasEscolhidas(dado: DadoGlobo, escolhidas: Selecionada[]) {
  const onde = new Map<string, number>()
  dado.empresas.forEach(([tickers], i) => { for (const t of tickers.split(" ")) onde.set(t, i) })
  const pesos = new Map<number, number | null>()
  const semLugar: string[] = []
  for (const { ticker, peso } of escolhidas) {
    const i = onde.get(limpo(ticker))
    if (i === undefined) semLugar.push(limpo(ticker))
    else pesos.set(i, pesos.has(i) ? (pesos.get(i) ?? 0) + (peso ?? 0) : peso)
  }
  const maior = Math.max(0, ...[...pesos.values()].map((p) => p ?? 0))
  const ordem = [...pesos.keys()].sort((a, b) => (pesos.get(b) ?? 0) - (pesos.get(a) ?? 0))
  const pontos = montar(dado, ordem, 2.2, (i) => {
    const peso = pesos.get(i)
    return peso == null || maior <= 0 ? 0.5 : Math.sqrt(Math.max(0, peso) / maior)
  })
  const distribuicao = ordem.flatMap((i): Distribuicao[] => {
    const [tickers, , , , , locais, tipo] = dado.empresas[i]
    if (!locais) return []
    const falta = 1 - locais.reduce((soma, [, parte]) => soma + (parte ?? 0), 0)
    return [{
      tickers, lugares: locais.map(([onde, parte]) => [dado.lugares[onde][0], parte]),
      tipo: tipo ?? null,
      semEstado: falta >= FALTA_MINIMA && falta < 1 ? falta : 0,
    }]
  })
  return { pontos, semLugar, distribuicao }
}

/** Antes de gerar: liga lugares diferentes do mesmo setor, começando pelos setores maiores. */
export function ligacoesPorSetor(pontos: Ponto[], limite = 70): Ligacao[] {
  const setores = new Map<string, Map<string, number[]>>()
  pontos.forEach((p, i) => {
    if (!p.setor) return
    const lugares = setores.get(p.setor) ?? new Map<string, number[]>()
    lugares.set(p.lugar, [...(lugares.get(p.lugar) ?? []), i])
    setores.set(p.setor, lugares)
  })
  const porSetor = [...setores.values()].map((lugares) => {
    const grupos = [...lugares.values()].sort((a, b) => b.length - a.length)
    // A mesma cidade lidera vários setores: cada lugar entra com uma empresa do setor.
    return grupos.slice(1).map((g): Ligacao => [grupos[0][0], g[0]])
  }).filter((l) => l.length).sort((a, b) => b.length - a.length)
  const saida: Ligacao[] = []
  for (let volta = 0; saida.length < limite && porSetor.some((l) => l.length > volta); volta++) {
    for (const lista of porSetor) {
      if (saida.length < limite && lista[volta]) saida.push(lista[volta])
    }
  }
  return saida
}

/**
 * Depois de gerar: a de maior peso liga a todas, e as vizinhas fecham a rede.
 * Os outros estados de um fundo ligam-se só ao principal dele.
 */
export function ligacoesDaCarteira(pontos: Ponto[]): Ligacao[] {
  const saida = new Map<string, Ligacao>()
  const ligar = (a: number, b: number) => {
    if (a !== b) saida.set(`${Math.min(a, b)}-${Math.max(a, b)}`, [a, b])
  }
  const principais = pontos.flatMap((p, i) => (p.principal ? [i] : []))
  let doFundo = 0
  pontos.forEach((p, i) => { if (p.principal) doFundo = i; else ligar(doFundo, i) })
  for (const i of principais) ligar(0, i)
  const volta = [...principais].sort((a, b) => pontos[a].lon - pontos[b].lon)
  volta.forEach((a, k) => ligar(a, volta[(k + 1) % volta.length]))
  return [...saida.values()]
}

/** Arco de círculo máximo que sobe com a distância e volta ao chão nas pontas. */
export function arco(a: Vetor, b: Vetor, passos = 28): Vetor[] {
  const dot = Math.min(1, Math.max(-1, a[0] * b[0] + a[1] * b[1] + a[2] * b[2]))
  const angulo = Math.acos(dot)
  const seno = Math.sin(angulo)
  const altura = 0.02 + 0.28 * (angulo / Math.PI) + 0.1 * Math.min(1, angulo * 2)
  return Array.from({ length: passos + 1 }, (_, k) => {
    const t = k / passos
    const pa = seno < 1e-6 ? 1 - t : Math.sin((1 - t) * angulo) / seno
    const pb = seno < 1e-6 ? t : Math.sin(t * angulo) / seno
    const r = 1 + altura * 4 * t * (1 - t)
    return [0, 1, 2].map((e) => (a[e] * pa + b[e] * pb) * r) as Vetor
  })
}

/** Lugares com mais empresas, para a legenda e para o leitor de tela. */
export function lugaresMaiores(pontos: Ponto[], quantos = 3): [string, number][] {
  const conta = new Map<string, number>()
  for (const p of pontos) conta.set(p.lugar, (conta.get(p.lugar) ?? 0) + 1)
  return [...conta].sort((a, b) => b[1] - a[1]).slice(0, quantos)
}
