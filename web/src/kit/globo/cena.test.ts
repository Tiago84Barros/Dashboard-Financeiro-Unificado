import { Raycaster, Sphere, Vector2, Vector3, type PerspectiveCamera, type Scene } from "three"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { criarCena } from "./cena"

const LADO = 400
const visto = vi.hoisted(() => ({ cena: null as unknown, camera: null as unknown }))

// O jsdom não tem WebGL: só o desenho é de mentira, a câmera e o globo são os de verdade.
vi.mock("three", async (importOriginal) => ({
  ...await importOriginal<typeof import("three")>(),
  WebGLRenderer: class {
    domElement = document.createElement("canvas")
    setPixelRatio() {}
    setSize() {}
    setClearColor() {}
    dispose() {}
    forceContextLoss() {}
    render(cena: unknown, camera: unknown) { visto.cena = cena; visto.camera = camera }
  },
}))

let quadros: FrameRequestCallback[] = []
let agora = 0

beforeEach(() => {
  quadros = []
  agora = 0
  class Observador { observe() {} unobserve() {} disconnect() {} }
  vi.stubGlobal("ResizeObserver", Observador)
  vi.stubGlobal("IntersectionObserver", Observador)
  vi.stubGlobal("requestAnimationFrame", (f: FrameRequestCallback) => quadros.push(f))
  vi.stubGlobal("cancelAnimationFrame", () => {})
  vi.spyOn(performance, "now").mockImplementation(() => agora)
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null)
  vi.spyOn(Element.prototype, "clientWidth", "get").mockReturnValue(LADO)
  vi.spyOn(Element.prototype, "clientHeight", "get").mockReturnValue(LADO)
  vi.spyOn(Element.prototype, "getBoundingClientRect").mockReturnValue(new DOMRect(0, 0, LADO, LADO))
})
afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

function montar(parado: boolean) {
  const caixa = document.createElement("div")
  const cena = criarCena(caixa, "brasil", parado, { aoApontar: () => {}, aoFalhar: () => {} })
  const tela = caixa.querySelector("canvas")!
  return {
    cena,
    rolar: (deltaY: number, x = LADO / 2, y = LADO / 2) =>
      tela.dispatchEvent(new WheelEvent("wheel", { deltaY, clientX: x, clientY: y, cancelable: true })),
    dobrar: () => tela.dispatchEvent(new MouseEvent("dblclick")),
  }
}

const distancia = () => (visto.camera as PerspectiveCamera).position.z

/** Lugar do globo (já descontado o giro) debaixo do ponto da tela. */
function lugar(x: number, y: number) {
  const camera = visto.camera as PerspectiveCamera
  const globo = (visto.cena as Scene).children.find((c) => c.rotation.x || c.rotation.y)!
  const raio = new Raycaster()
  raio.setFromCamera(new Vector2(x / LADO * 2 - 1, 1 - y / LADO * 2), camera)
  const ponto = raio.ray.intersectSphere(new Sphere(new Vector3(), 1), new Vector3())!
  return globo.worldToLocal(ponto)
}

function passar(segundos: number, aCadaQuadro = () => {}) {
  for (let t = 0; t < segundos; t += 1 / 60) {
    agora += 1000 / 60
    for (const f of quadros.splice(0)) f(agora)
    aCadaQuadro()
  }
}

describe("roda do mouse no globo", () => {
  it("afasta até a vista normal sem tirar do lugar o ponto apontado", () => {
    const { rolar } = montar(true)
    const normal = distancia()
    rolar(-600, 250, 170)
    expect(distancia()).toBeLessThan(normal)
    const antes = lugar(250, 170)
    rolar(5000, 250, 170)
    expect(distancia()).toBeCloseTo(normal, 6)
    expect(lugar(250, 170).distanceTo(antes)).toBeLessThan(1e-3)
  })

  it("com animação, também segura o ponto em todo o caminho de volta", () => {
    const { rolar } = montar(false)
    passar(6)
    const normal = distancia()
    rolar(-600, 250, 170)
    passar(3)
    expect(distancia()).toBeLessThan(normal - 0.3)
    const antes = lugar(250, 170)
    rolar(5000, 250, 170)
    let maior = 0
    passar(0.7, () => { maior = Math.max(maior, lugar(250, 170).distanceTo(antes)) })
    expect(maior).toBeLessThan(5e-3)
    // Chegou na vista normal: o giro automático volta sozinho.
    passar(6)
    expect(distancia()).toBeCloseTo(normal, 2)
    expect(lugar(250, 170).distanceTo(antes)).toBeGreaterThan(0.02)
  })

  it("sem animação, gerar o portfólio volta à vista normal e a roda segue aproximando", () => {
    const { cena, rolar } = montar(true)
    const normal = distancia()
    rolar(-600, 250, 170)
    cena.definirRitmo("rodando")
    expect(distancia()).toBeCloseTo(normal, 6)
    rolar(-100, 250, 170)
    expect(distancia()).toBeLessThan(normal)
  })

  it("duplo clique volta à vista de origem", () => {
    const { rolar, dobrar } = montar(true)
    const normal = distancia(), antes = lugar(200, 200)
    rolar(-600, 250, 170)
    dobrar()
    expect(distancia()).toBeCloseTo(normal, 6)
    expect(lugar(200, 200).distanceTo(antes)).toBeLessThan(1e-6)
  })

  it("com animação, duplo clique também traz o país de volta para a frente", () => {
    montar(true)
    const normal = distancia(), casa = lugar(200, 200)
    const { rolar, dobrar } = montar(false)
    passar(25) // o giro automático leva o globo para longe do país
    rolar(-600, 250, 170)
    passar(1)
    expect(lugar(200, 200).distanceTo(casa)).toBeGreaterThan(0.5)
    dobrar()
    let menor = Infinity
    passar(5, () => { menor = Math.min(menor, lugar(200, 200).distanceTo(casa)) })
    expect(menor).toBeLessThan(0.05)
    expect(distancia()).toBeCloseTo(normal, 2)
  })
})
