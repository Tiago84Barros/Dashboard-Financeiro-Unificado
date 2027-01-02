import { Group, PerspectiveCamera, Raycaster, Sphere, Vector2, Vector3 } from "three"
import { expect, test } from "vitest"
import mundo from "./mundo.json"
import {
  PERTO, ampliar, ancorar, anguloNoGlobo, arco, caracteres, contarEmpresas, empresasEscolhidas, espalhar, juntarDados, lerMascara, ligacoesDaCarteira, ligacoesPorSetor, lugaresMaiores,
  posicao, segmentos, todasAsEmpresas,
} from "./geometria"
import type { DadoGlobo } from "./geometria"

const dado: DadoGlobo = {
  disponivel: true, gerado_em: "2026-01-01", fonte: "teste",
  lugares: [["Alfa", 10, 20], ["Beta", -10, -40]], setores: ["Energia", "Bancos"],
  empresas: [["AAA3 AAA4", "Empresa A", 0, 0], ["BBB3", "Empresa B", 0, 1], ["CCC3", "Empresa C", -1, 0],
             ["DDD3", "Empresa D", 1, 0]],
  sem_lugar: ["ZZZ3"],
}
test("juntar mercados mantém cada empresa no seu lugar e no seu setor", () => {
  const outro: DadoGlobo = {
    disponivel: true, gerado_em: "2025-12-31", fonte: "outra", lugares: [["Gama", 5, 6]], setores: ["Logística"],
    empresas: [["EEE11", "Fundo E", 0, 0], ["FFF11", "Fundo F", -1, 0]], sem_lugar: ["YYY11"],
  }
  const junto = juntarDados([dado, outro])
  expect(junto.fonte).toBe("teste · outra")
  expect(junto.gerado_em).toBe("2025-12-31")
  expect(junto.sem_lugar).toEqual(["ZZZ3", "YYY11"])
  const de = (t: string) => {
    const e = junto.empresas.find((x) => x[0] === t)!
    return [junto.setores[e[2]] ?? null, junto.lugares[e[3]][0]]
  }
  expect(de("BBB3")).toEqual(["Energia", "Beta"])
  expect(de("EEE11")).toEqual(["Logística", "Gama"])
  expect(de("FFF11")).toEqual([null, "Gama"])
  expect(dado.empresas).toHaveLength(4)
})

const tamanho = (v: number[]) => Math.hypot(...v)

test("posição: norte para cima, longitude zero de frente, leste à direita", () => {
  expect(posicao(90, 0)[1]).toBeCloseTo(1)
  expect(posicao(0, 0)[2]).toBeCloseTo(1)
  expect(posicao(0, 90)[0]).toBeCloseTo(1)
})

test("máscara separa terra, mar e país", () => {
  const terra = lerMascara(mundo.terra), brasil = lerMascara(mundo.brasil), eua = lerMascara(mundo.eua)
  expect([terra(-15, -47), brasil(-15, -47), eua(-15, -47)]).toEqual([true, true, false])
  expect([terra(39, -98), brasil(39, -98), eua(39, -98)]).toEqual([true, false, true])
  // Atlântico e Pacífico: a faixa de Fiji não pode virar terra.
  expect([terra(0, -25), terra(-16.5, -140), terra(-16.5, 170)]).toEqual([false, false, false])
  expect(caracteres(terra).every((p) => terra(p.lat, p.lon))).toBe(true)
})

test("segmentos desfazem as diferenças e ficam na esfera", () => {
  const s = segmentos([[0, 0, 90, 0, 0, 90]], 1, 2)
  expect(s).toHaveLength(12)
  expect(s[3]).toBeCloseTo(2)
  expect(tamanho([...s.slice(9)])).toBeCloseTo(2)
})

test("a primeira do lugar fica no centro e as outras em volta", () => {
  expect(espalhar(10, 20, 0, 1)).toEqual([10, 20])
  const [a, , c] = todasAsEmpresas(dado)
  expect([a.lat, a.lon, a.lugar]).toEqual([10, 20, "Alfa"])
  expect(c.lat === a.lat && c.lon === a.lon).toBe(false)
  expect(c.setor).toBeNull()
})

test("escolhidas: acha pelo ticker, soma classes, ordena por peso e declara quem falta", () => {
  const { pontos, semLugar } = empresasEscolhidas(dado, [
    { ticker: "bbb3.SA", peso: 0.6 }, { ticker: "AAA3", peso: 0.05 }, { ticker: "AAA4", peso: 0.1 },
    { ticker: "ZZZ3", peso: 0.2 }, { ticker: "QQQ3", peso: null },
  ])
  expect(pontos.map((p) => p.nome)).toEqual(["Empresa B", "Empresa A"])
  expect(pontos[0].tamanho).toBe(1)
  expect(pontos[1].tamanho).toBeCloseTo(0.5)
  expect(semLugar).toEqual(["ZZZ3", "QQQ3"])
})

const fundos: DadoGlobo = {
  disponivel: true, gerado_em: "2026-01-01", fonte: "f",
  lugares: [["Alfa", 10, 20], ["Beta", -10, -40], ["Gama", 5, 60]], setores: ["Logística"],
  empresas: [["AAA11", "Fundo A", 0, 0, "d", [[0, 0.64], [1, 0.36], [2, null]]], ["BBB11", "Fundo B", 0, 1, "", [[1, 1]]]],
  sem_lugar: [],
}

test("um ponto por estado do fundo, maior onde ele tem mais, e o nome dos estados à parte", () => {
  const { pontos, distribuicao } = empresasEscolhidas(fundos, [{ ticker: "AAA11", peso: 0.1 }, { ticker: "BBB11", peso: 0.1 }])
  expect(pontos.map((p) => [p.tickers, p.lugar, p.parte])).toEqual(
    [["AAA11", "Alfa", 0.64], ["AAA11", "Beta", 0.36], ["AAA11", "Gama", null], ["BBB11", "Beta", 1]])
  expect(pontos.map((p) => p.principal)).toEqual([true, false, false, true])
  expect(pontos[0].tamanho).toBeCloseTo(0.8)
  expect(pontos[1].tamanho).toBeCloseTo(0.6)
  expect(pontos[2].tamanho).toBeGreaterThan(0)
  expect(pontos[3].tamanho).toBe(1)
  expect(distribuicao).toEqual([
    { tickers: "AAA11", lugares: [["Alfa", 0.64], ["Beta", 0.36], ["Gama", null]], semEstado: 0, tipo: null },
    { tickers: "BBB11", lugares: [["Beta", 1]], semEstado: 0, tipo: null },
  ])
  expect(contarEmpresas(pontos)).toBe(2)
  expect(todasAsEmpresas(fundos)).toHaveLength(4)
  expect(lugaresMaiores(pontos)).toEqual([["Beta", 2], ["Alfa", 1], ["Gama", 1]])
})

test("o que o fundo não diz onde fica é contado à parte, e não repartido", () => {
  const parcial: DadoGlobo = { ...fundos, empresas: [["CCC11", "C", 0, 0, "d", [[0, 0.42], [1, 0.14]]], ["DDD11", "D", 0, 1, "", [[1, 0.97]]]] }
  const { distribuicao } = empresasEscolhidas(parcial, [{ ticker: "CCC11", peso: 1 }, { ticker: "DDD11", peso: 1 }])
  expect(distribuicao[0].semEstado).toBeCloseTo(0.44)
  expect(distribuicao[1].semEstado).toBe(0) // arredondamento do informe
})

test("os estados do fundo ligam-se ao principal, e a rede da carteira só junta os principais", () => {
  const { pontos } = empresasEscolhidas(fundos, [{ ticker: "AAA11", peso: 0.1 }, { ticker: "BBB11", peso: 0.1 }])
  expect(ligacoesDaCarteira(pontos).map(([a, b]) => [a, b].sort().join()).sort()).toEqual(["0,1", "0,2", "0,3"])
})

test("juntar mercados mantém os estados de cada fundo", () => {
  const junto = juntarDados([dado, fundos])
  const { distribuicao } = empresasEscolhidas(junto, [{ ticker: "AAA11", peso: 1 }, { ticker: "AAA3", peso: 1 }])
  expect(distribuicao[0].lugares.map(([nome]) => nome)).toEqual(["Alfa", "Beta", "Gama"])
  expect(distribuicao).toHaveLength(1)
})

test("sem peso conhecido o tamanho é igual para todas", () => {
  const { pontos } = empresasEscolhidas(dado, [{ ticker: "AAA3", peso: null }, { ticker: "BBB3", peso: null }])
  expect(pontos.map((p) => p.tamanho)).toEqual([0.5, 0.5])
})

test("ligações: mesmo setor em lugares diferentes; na carteira, todas ligadas sem repetir", () => {
  const todas = todasAsEmpresas(dado)
  expect(ligacoesPorSetor(todas)).toEqual([[0, 1]])
  expect(ligacoesPorSetor(todas, 0)).toEqual([])
  const rede = ligacoesDaCarteira(todas)
  expect(new Set(rede.flat()).size).toBe(4)
  expect(new Set(rede.map(([a, b]) => [a, b].sort().join())).size).toBe(rede.length)
  expect(ligacoesDaCarteira(todas.slice(0, 1))).toEqual([])
})

test("arco sai do chão, sobe e volta, mesmo entre pontos iguais", () => {
  const a = posicao(0, 0), b = posicao(0, 90)
  const curva = arco(a, b)
  expect(tamanho(curva[0])).toBeCloseTo(1)
  expect(tamanho(curva[curva.length - 1])).toBeCloseTo(1)
  expect(tamanho(curva[14])).toBeGreaterThan(1.1)
  expect(arco(a, a).flat().every(Number.isFinite)).toBe(true)
})

test("a roda do mouse amplia entre o limite de perto e a vista normal", () => {
  const perto = ampliar(3.4, 3.4, -100)
  expect(perto).toBeLessThan(3.4)
  expect(ampliar(perto, 3.4, 100)).toBeCloseTo(3.4)
  expect(ampliar(3.4, 3.4, 100)).toBe(3.4)
  expect(ampliar(3.4, 3.4, -99999)).toBe(PERTO)
  expect(ampliar(PERTO, 3.4, -100)).toBe(PERTO)
})

test("o ponto do globo debaixo do mouse fica mais perto do centro quando a câmera chega", () => {
  expect(anguloNoGlobo(3.4, 0)).toBe(0)
  const longe = anguloNoGlobo(3.4, 0.1), perto = anguloNoGlobo(1.5, 0.1)
  // Conferido pela geometria: o ponto a φ do centro aparece a atan(sen φ / (d - cos φ)).
  expect(Math.atan(Math.sin(longe) / (3.4 - Math.cos(longe)))).toBeCloseTo(0.1)
  expect(Math.atan(Math.sin(perto) / (1.5 - Math.cos(perto)))).toBeCloseTo(0.1)
  expect(perto).toBeLessThan(longe)
  expect(anguloNoGlobo(3.4, 0.5)).toBeCloseTo(Math.PI / 2 - 0.5)
})

test.each([[-15, 0.12, 0.12], [-15, -0.15, 0.1], [34, 0.1, -0.14], [34, -0.12, 0.13], [10, 0, 0.15]])(
  "ampliar com o mouse fora do centro não tira o ponto de debaixo dele (lat %d, mouse %d, %d)", (inicio, x, y) => {
    // A mesma cena do globo, conferida pela projeção do próprio three.
    const camera = new PerspectiveCamera(38, 1, 0.1, 20), globo = new Group()
    let giro = { lat: inicio, lon: -50 }, distancia = 3.4
    const montar = () => {
      globo.rotation.set(giro.lat * Math.PI / 180, -giro.lon * Math.PI / 180, 0)
      camera.position.set(0, 0, distancia)
      globo.updateMatrixWorld()
      camera.updateMatrixWorld()
    }
    montar()
    const meio = Math.tan(19 * Math.PI / 180)
    const raio = new Raycaster()
    raio.setFromCamera(new Vector2(x / meio, y / meio), camera)
    const ponto = globo.worldToLocal(raio.ray.intersectSphere(new Sphere(new Vector3(), 1), new Vector3())!)
    while (distancia > PERTO + 0.001) {
      const nova = Math.max(PERTO, distancia - 0.1)
      giro = ancorar(giro.lat, giro.lon, distancia, nova, x, y)
      distancia = nova
      montar()
    }
    const visto = globo.localToWorld(ponto.clone()).project(camera)
    expect(visto.x * meio).toBeCloseTo(x, 4)
    expect(visto.y * meio).toBeCloseTo(y, 4)
  },
)

test("com o mouse fora do globo, aproximar não gira nada", () => {
  const giro = ancorar(-15, -50, 3.4, 3.3, 0.4, 0.4)
  expect(giro.lat).toBeCloseTo(-15)
  expect(giro.lon).toBeCloseTo(-50)
})

test("o tipo do lugar sobrevive à junção dos mercados", () => {
  const d: DadoGlobo = {
    disponivel: true, gerado_em: "2027-01-01", fonte: "f", lugares: [["MG", 1, 2]], setores: [], sem_lugar: [],
    empresas: [["AAA11", "A", -1, 0, "d", [[0, 1]], "usinas"]],
  }
  expect(empresasEscolhidas(juntarDados([d, d]), [{ ticker: "AAA11", peso: 1 }]).distribuicao[0].tipo).toBe("usinas")
})
