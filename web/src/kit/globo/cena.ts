/** A cena 3D do globo. Só three.js: quem conversa com o React é o GloboCena. */
import {
  AdditiveBlending, BufferAttribute, BufferGeometry, CanvasTexture, CatmullRomCurve3, Color, Group,
  LineBasicMaterial, LineSegments, Mesh, NormalBlending, PerspectiveCamera, Points, Raycaster, Scene,
  ShaderMaterial, SphereGeometry, TubeGeometry, Vector2, Vector3, WebGLRenderer,
} from "three"
import { ampliar, ancorar, arco, caracteres, lerMascara, posicao, segmentos } from "./geometria"
import type { Ligacao, Ponto } from "./geometria"
import mundo from "./mundo.json"

export type Pais = "eua" | "brasil" | "americas"
export type Ritmo = "ocioso" | "rodando" | "pronto"
export interface Cores { terra: string; ponto: string; escolhida: string; esfera: string; escuro: boolean }
export interface Alvo { ponto: Ponto; x: number; y: number; largura: number }

const VISTA: Record<Pais, { lat: number; lon: number; distancia: number }> = {
  eua: { lat: 34, lon: -96, distancia: 3.45 },
  brasil: { lat: -15, lon: -50, distancia: 3.4 },
  americas: { lat: 10, lon: -74, distancia: 3.8 },
}
const GRAU = Math.PI / 180
const CAMPO = 36
const LADO_ATLAS = 8

function atlasDeLetras(): CanvasTexture {
  const celula = 64
  const tela = document.createElement("canvas")
  tela.width = tela.height = celula * LADO_ATLAS
  const c = tela.getContext("2d")
  if (c) {
    c.fillStyle = "#fff"
    c.textAlign = "center"
    c.textBaseline = "middle"
    c.font = `700 ${celula * 0.8}px "MS Gothic", "Hiragino Kaku Gothic ProN", "Noto Sans CJK JP", monospace`
    const letras = [..."アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワン0123456789$%+=<>*#"]
    for (let i = 0; i < LADO_ATLAS * LADO_ATLAS; i++) {
      c.fillText(letras[i % letras.length], (i % LADO_ATLAS + 0.5) * celula, (Math.floor(i / LADO_ATLAS) + 0.5) * celula)
    }
  }
  const textura = new CanvasTexture(tela)
  textura.flipY = false
  return textura
}

const LETRAS_VERTICE = /* glsl */`
  attribute float coluna; attribute float semente; attribute float pais;
  uniform float tempo, escala;
  varying float vBrilho, vLetra;
  float sorte(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vec3 normal2 = normalize(normalMatrix * position);
    float frente = smoothstep(0.05, 0.55, dot(normal2, normalize(-mv.xyz)));
    float descida = (1.0 - position.y) * 1.6;
    float cauda = fract(tempo * (0.10 + 0.14 * sorte(coluna)) + sorte(coluna + 7.0) - descida);
    vBrilho = frente * (mix(0.30, 0.55, pais) + mix(0.75, 1.0, pais) * exp(-cauda * 7.0));
    vLetra = floor(sorte(semente + floor(tempo * 1.4 + semente * 10.0)) * 64.0);
    gl_PointSize = 0.030 * escala / -mv.z;
    gl_Position = projectionMatrix * mv;
  }`
const LETRAS_PIXEL = /* glsl */`
  uniform sampler2D letras; uniform vec3 cor; uniform float claro;
  varying float vBrilho, vLetra;
  void main() {
    vec2 celula = vec2(mod(vLetra, 8.0), floor(vLetra / 8.0));
    float a = texture2D(letras, (celula + gl_PointCoord) / 8.0).a;
    vec3 c = mix(cor, vec3(1.0), claro * smoothstep(0.95, 1.6, vBrilho) * 0.6);
    gl_FragColor = vec4(c, a * min(1.0, vBrilho));
    if (gl_FragColor.a < 0.02) discard;
    #include <colorspace_fragment>
  }`
const PONTO_VERTICE = /* glsl */`
  attribute float tamanho; attribute float semente;
  uniform float tempo, escala, lupa, base, extra, apontado, brilho;
  varying float vFrente, vApontado, vBrilho;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vFrente = smoothstep(0.0, 0.35, dot(normalize(normalMatrix * position), normalize(-mv.xyz)));
    vApontado = abs(semente - apontado) < 0.5 ? 1.0 : 0.0;
    // Milhares de pontos somados viram uma mancha branca: cada um cintila por sua vez.
    float cintila = pow(0.5 + 0.5 * sin(tempo * 1.3 + semente * 2.399), 3.0);
    vBrilho = max(vApontado, mix(0.16 + 0.84 * cintila, 1.0, brilho));
    float pulso = 1.0 + 0.18 * sin(tempo * 2.0 + semente * 1.7);
    gl_PointSize = max(2.5, (base + extra * tamanho) * pulso * (1.0 + 2.0 * vApontado * (1.0 - brilho) + vApontado * brilho) * lupa * escala / -mv.z);
    gl_Position = projectionMatrix * mv;
  }`
const PONTO_PIXEL = /* glsl */`
  uniform vec3 cor; uniform float claro, brilho;
  varying float vFrente, vApontado, vBrilho;
  void main() {
    float d = length(gl_PointCoord - 0.5) * 2.0;
    float nucleo = 1.0 - smoothstep(0.34, 0.5, d);
    float halo = pow(max(0.0, 1.0 - d), 2.0) * 0.55;
    gl_FragColor = vec4(mix(cor, vec3(1.0), claro * nucleo * 0.55 * brilho), max(nucleo, halo) * vFrente * vBrilho);
    if (gl_FragColor.a < 0.02) discard;
    #include <colorspace_fragment>
  }`
const ARCO_VERTICE = /* glsl */`
  attribute float trecho; attribute float fase;
  varying float vTrecho, vFase;
  void main() {
    vTrecho = trecho; vFase = fase;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }`
const ARCO_PIXEL = /* glsl */`
  uniform vec3 cor; uniform float tempo, forca, claro;
  varying float vTrecho, vFase;
  void main() {
    float atras = fract(tempo * 0.35 + vFase - vTrecho);
    float pulso = exp(-atras * 9.0);
    gl_FragColor = vec4(mix(cor, vec3(1.0), claro * pulso * 0.5), forca * (0.30 + 0.70 * pulso));
    #include <colorspace_fragment>
  }`
const AURA_VERTICE = /* glsl */`
  varying vec3 vNormal2; varying vec3 vOlho;
  void main() {
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vNormal2 = normalize(normalMatrix * normal); vOlho = normalize(-mv.xyz);
    gl_Position = projectionMatrix * mv;
  }`
const AURA_PIXEL = /* glsl */`
  uniform vec3 cor, fundo; uniform float forca;
  varying vec3 vNormal2; varying vec3 vOlho;
  void main() {
    float borda = pow(1.0 - max(0.0, dot(vNormal2, vOlho)), 3.0);
    gl_FragColor = vec4(mix(fundo, cor, borda * forca), 1.0);
    #include <colorspace_fragment>
  }`

const numeros = (valores: ArrayLike<number>, por: number) => new BufferAttribute(new Float32Array(valores), por)

export function criarCena(
  caixa: HTMLElement, pais: Pais, parado: boolean,
  { aoApontar, aoFalhar }: { aoApontar: (alvo: Alvo | null) => void; aoFalhar: () => void },
) {
  const renderizador = new WebGLRenderer({ antialias: true, alpha: true })
  const tela = renderizador.domElement
  Object.assign(tela.style, { display: "block", width: "100%", height: "100%", cursor: "grab", touchAction: "pan-y" })
  caixa.appendChild(tela)

  const cena = new Scene()
  const camera = new PerspectiveCamera(CAMPO, 1, 0.1, 20)
  const globo = new Group()
  cena.add(globo)
  const tempo = { value: 0 }
  const escala = { value: 1 }
  const lupa = { value: 1 }
  const claro = { value: 1 }
  const corTerra = { value: new Color() }
  const corPonto = { value: new Color() }
  const corFundo = { value: new Color() }

  const esfera = new Mesh(new SphereGeometry(0.985, 64, 48), new ShaderMaterial({
    uniforms: { cor: corTerra, fundo: corFundo, forca: { value: 0.55 } },
    vertexShader: AURA_VERTICE, fragmentShader: AURA_PIXEL,
  }))
  globo.add(esfera)

  const terra = lerMascara(mundo.terra)
  const casas = [
    ...(pais === "brasil" ? [] : [lerMascara(mundo.eua)]), ...(pais === "eua" ? [] : [lerMascara(mundo.brasil)]),
  ]
  const letras = caracteres(terra)
  const gLetras = new BufferGeometry()
  gLetras.setAttribute("position", numeros(letras.flatMap((p) => posicao(p.lat, p.lon)), 3))
  gLetras.setAttribute("coluna", numeros(letras.map((p) => p.coluna), 1))
  gLetras.setAttribute("semente", numeros(letras.map((_, i) => i % 997), 1))
  gLetras.setAttribute("pais", numeros(letras.map((p) => (casas.some((c) => c(p.lat, p.lon)) ? 1 : 0)), 1))
  const atlas = atlasDeLetras()
  const mLetras = new ShaderMaterial({
    uniforms: { tempo, escala, claro, cor: corTerra, letras: { value: atlas } },
    vertexShader: LETRAS_VERTICE, fragmentShader: LETRAS_PIXEL, transparent: true, depthWrite: false,
  })
  globo.add(new Points(gLetras, mLetras))

  const linhas = ([
    [mundo.contornos, 0.35],
    ...(pais === "brasil" ? [] : [[mundo.divisas_eua, 0.3]]),
    ...(pais === "eua" ? [] : [[mundo.divisas_brasil, 0.3]]),
  ] as [number[][], number][]).map(([traco, opacity]) => {
    const g = new BufferGeometry()
    g.setAttribute("position", new BufferAttribute(segmentos(traco, mundo.escala, 0.996), 3))
    const m = new LineBasicMaterial({ transparent: true, opacity, depthWrite: false })
    globo.add(new LineSegments(g, m))
    return m
  })

  const base = { value: 0.02 }
  const extra = { value: 0 }
  const apontado = { value: -1 }
  const brilho = { value: 0 } // 0: nuvem que cintila; 1: pontos acesos do portfólio
  const mPontos = new ShaderMaterial({
    uniforms: { tempo, escala, lupa, claro, base, extra, apontado, brilho, cor: corPonto },
    vertexShader: PONTO_VERTICE, fragmentShader: PONTO_PIXEL, transparent: true, depthWrite: false,
  })
  const pontos3d = new Points(new BufferGeometry(), mPontos)
  pontos3d.visible = false
  const forca = { value: 0.5 }
  const mArcos = new ShaderMaterial({
    uniforms: { tempo, claro, forca, cor: corPonto },
    vertexShader: ARCO_VERTICE, fragmentShader: ARCO_PIXEL, transparent: true, depthWrite: false,
  })
  const arcos3d = new Mesh(new BufferGeometry(), mArcos)
  arcos3d.visible = false
  globo.add(arcos3d, pontos3d)

  const vista = VISTA[pais]
  let cores: Cores | null = null
  let empresas: Ponto[] = []
  let escolhidas = false
  let ritmo: Ritmo = "ocioso"
  let lon = vista.lon - (parado ? 0 : 70)
  let lat = vista.lat
  let distancia = parado ? vista.distancia : vista.distancia + 1.4
  let destino = vista.distancia // até onde a roda do mouse levou a câmera
  let ancorado = false // a roda está no comando: o ponto debaixo do mouse não sai do lugar
  let pressa = 2.2
  let velocidade = 0
  let solta = 0 // segundos até o giro automático voltar depois de um arrasto
  let chegando = !parado
  let quadro = 0
  let anterior = 0
  let visivel = true
  let arrasto: { x: number; y: number; id: number } | null = null
  let ponteiro: { x: number; y: number } | null = null
  const raio = new Raycaster()

  /** 1 na vista normal, menor quanto mais perto do chão. */
  const altura = () => Math.min(1, (distancia - 1) / (vista.distancia - 1))

  /** Leva a câmera sem tirar do lugar o ponto do globo que está debaixo do mouse. */
  function aproximar(nova: number) {
    const { width, height } = tela.getBoundingClientRect()
    if (ancorado && ponteiro && !arrasto && width && height) {
      const meio = Math.tan(camera.fov * GRAU / 2)
      const x = (ponteiro.x / width * 2 - 1) * meio * camera.aspect
      const y = (1 - ponteiro.y / height * 2) * meio
      ;({ lat, lon } = ancorar(lat, lon, distancia, nova, x, y))
    }
    distancia = nova
    // De volta à vista normal, a roda solta o globo e o giro automático recomeça.
    if (destino === vista.distancia && Math.abs(distancia - destino) < 0.002) {
      distancia = destino
      ancorado = false
    }
  }

  /** Desfaz a ampliação e devolve o globo à vista de origem; sem animação, de uma vez. */
  function voltar() {
    destino = vista.distancia
    solta = 0
    ancorado = false
    chegando = !parado // com animação, o giro leva o globo de volta ao país
    if (parado) { lat = vista.lat; lon = vista.lon; distancia = vista.distancia }
  }

  function apontar() {
    if (!ponteiro || !pontos3d.visible) return
    const { width, height } = tela.getBoundingClientRect()
    if (!width || !height) return
    raio.setFromCamera(new Vector2(ponteiro.x / width * 2 - 1, 1 - ponteiro.y / height * 2), camera)
    raio.params.Points.threshold = (escolhidas ? 0.035 : 0.014) * lupa.value
    const melhor = raio.intersectObject(pontos3d, false)
      .filter((h) => h.index !== undefined && h.point.dot(camera.position.clone().sub(h.point)) > 0)
      .sort((a, b) => (a.distanceToRay ?? 0) - (b.distanceToRay ?? 0))[0]
    const indice = melhor?.index ?? -1
    if (indice === apontado.value && indice < 0) return
    apontado.value = indice
    aoApontar(indice >= 0 ? { ponto: empresas[indice], x: ponteiro.x, y: ponteiro.y, largura: width } : null)
  }

  function desenhar() {
    globo.rotation.set(lat * GRAU, -lon * GRAU, 0)
    camera.position.set(0, 0, distancia)
    // De perto os pontos crescem menos que o mapa: vizinhos amontoados se separam.
    lupa.value = Math.sqrt(altura())
    globo.updateMatrixWorld()
    camera.updateMatrixWorld()
    apontar()
    renderizador.render(cena, camera)
  }

  function passo(agora: number) {
    quadro = visivel ? requestAnimationFrame(passo) : 0
    const dt = Math.min(0.05, (agora - anterior) / 1000 || 0)
    anterior = agora
    tempo.value += dt * (ritmo === "rodando" ? 2.6 : 1)
    const longe = ((vista.lon - lon) % 360 + 540) % 360 - 180
    const suave = 1 - Math.exp(-dt * 2.2)
    solta = Math.max(0, solta - dt)
    // Ampliado, o globo fica parado: quem chegou perto quer olhar aquele lugar.
    if (!arrasto && solta === 0 && !ancorado) {
      if (ritmo === "rodando") velocidade += (55 - velocidade) * suave
      else if (chegando || ritmo === "pronto") {
        // Volta para o país e fica balançando de leve em volta dele.
        const alvo = chegando ? longe : longe + 14 * Math.sin(tempo.value * 0.25)
        velocidade = Math.max(-140, Math.min(140, alvo * 1.8))
        if (chegando && Math.abs(longe) < 1.5) chegando = false
      } else {
        // Gira devagar de frente para o país e apressa do outro lado do mundo.
        const alvo = 3.5 + 26 * (1 - Math.cos(longe * GRAU)) / 2
        velocidade += (alvo - velocidade) * suave
      }
      lat += (vista.lat - lat) * suave
    } else if (!arrasto) velocidade *= Math.exp(-dt * 3)
    if (!arrasto) lon += velocidade * dt
    aproximar(distancia + (destino - distancia) * (1 - Math.exp(-dt * pressa)))
    desenhar()
  }

  function pedir() {
    if (parado) desenhar()
    else if (visivel && !quadro) { anterior = performance.now(); quadro = requestAnimationFrame(passo) }
  }

  function medir() {
    const { clientWidth: l, clientHeight: a } = caixa
    if (!l || !a) return
    renderizador.setPixelRatio(Math.min(2, window.devicePixelRatio || 1))
    renderizador.setSize(l, a, false)
    camera.aspect = l / a
    // Em tela estreita quem manda é a largura: abre o campo para o globo caber.
    camera.fov = l >= a ? CAMPO : 2 * Math.atan(Math.tan(CAMPO * GRAU / 2) * a / l) / GRAU
    camera.updateProjectionMatrix()
    escala.value = tela.height / (2 * Math.tan(camera.fov * GRAU / 2))
    desenhar()
  }

  const noQuadro = (e: MouseEvent) => {
    const r = tela.getBoundingClientRect()
    return { x: e.clientX - r.left, y: e.clientY - r.top }
  }
  const aoDescer = (e: PointerEvent) => {
    arrasto = { x: e.clientX, y: e.clientY, id: e.pointerId }
    velocidade = 0
    chegando = false
    tela.setPointerCapture?.(e.pointerId)
    tela.style.cursor = "grabbing"
    ponteiro = noQuadro(e)
    if (parado) desenhar()
  }
  const aoMover = (e: PointerEvent) => {
    ponteiro = noQuadro(e)
    if (arrasto && arrasto.id === e.pointerId) {
      const { width } = tela.getBoundingClientRect()
      const porPixel = 110 / Math.max(1, Math.min(width, tela.clientHeight)) * altura()
      const dx = (e.clientX - arrasto.x) * porPixel
      lon -= dx
      lat = Math.max(-70, Math.min(70, lat + (e.clientY - arrasto.y) * porPixel))
      velocidade = Math.max(-120, Math.min(120, -dx * 25))
      arrasto = { x: e.clientX, y: e.clientY, id: e.pointerId }
    }
    if (parado) desenhar()
  }
  const aoSoltar = () => { if (arrasto) solta = 4; arrasto = null; tela.style.cursor = "grab" }
  const aoSair = () => { ponteiro = null; apontado.value = -1; aoApontar(null); if (parado) desenhar() }
  const aoRolar = (e: WheelEvent) => {
    // Mouse que conta em linhas ou páginas; pinça do touchpad chega como ctrl, em passos miúdos.
    const passoRoda = e.deltaMode === 1 ? 33 : e.deltaMode === 2 ? 400 : e.ctrlKey ? 8 : 1
    const novo = ampliar(destino, vista.distancia, e.deltaY * passoRoda)
    // No limite a roda volta a rolar a página, sem prender quem só está passando.
    if (novo === destino) { if (e.ctrlKey) e.preventDefault(); return }
    e.preventDefault()
    ponteiro = noQuadro(e)
    destino = novo
    ancorado = true
    pressa = 8
    velocidade = 0
    chegando = false
    if (parado) { aproximar(destino); desenhar() }
  }
  const aoDobrar = () => { voltar(); pedir() }
  const aoPerder = (e: Event) => { e.preventDefault(); aoFalhar() }
  tela.addEventListener("pointerdown", aoDescer)
  tela.addEventListener("pointermove", aoMover)
  tela.addEventListener("pointerup", aoSoltar)
  tela.addEventListener("pointercancel", aoSoltar)
  tela.addEventListener("pointerleave", aoSair)
  tela.addEventListener("wheel", aoRolar, { passive: false })
  tela.addEventListener("dblclick", aoDobrar)
  tela.addEventListener("webglcontextlost", aoPerder)

  const tamanho = new ResizeObserver(medir)
  tamanho.observe(caixa)
  const naTela = new IntersectionObserver(([e]) => {
    visivel = e.isIntersecting
    if (visivel) pedir()
    else { cancelAnimationFrame(quadro); quadro = 0 }
  })
  naTela.observe(caixa)

  function pintar() {
    if (!cores) return
    corTerra.value.set(cores.terra)
    corPonto.value.set(escolhidas ? cores.escolhida : cores.ponto)
    corFundo.value.set(cores.esfera)
    claro.value = cores.escuro ? 1 : 0
    for (const m of linhas) m.color.set(cores.terra)
    // Somar luz só funciona em fundo escuro; no claro apagaria tudo.
    for (const m of [mLetras, mPontos, mArcos]) m.blending = cores.escuro ? AdditiveBlending : NormalBlending
  }

  medir()
  pedir()

  return {
    definirCores(novas: Cores) { cores = novas; pintar(); if (parado) desenhar() },
    definirRitmo(novo: Ritmo) { ritmo = novo; voltar(); if (novo !== "ocioso") chegando = false; pedir() },
    definirEmpresas(novas: Ponto[], ligacoes: Ligacao[], daCarteira: boolean) {
      empresas = novas
      escolhidas = daCarteira
      apontado.value = -1
      aoApontar(null)
      brilho.value = escolhidas ? 1 : 0
      base.value = escolhidas ? 0.038 : 0.011
      extra.value = escolhidas ? 0.055 : 0
      forca.value = escolhidas ? 0.85 : 0.7
      pintar()

      const g = new BufferGeometry()
      g.setAttribute("position", numeros(novas.flatMap((p) => posicao(p.lat, p.lon, 1.008)), 3))
      g.setAttribute("tamanho", numeros(novas.map((p) => p.tamanho), 1))
      g.setAttribute("semente", numeros(novas.map((_, i) => i), 1))
      pontos3d.geometry.dispose()
      pontos3d.geometry = g
      pontos3d.visible = novas.length > 0

      const posicoes: number[] = [], trechos: number[] = [], fases: number[] = [], indices: number[] = []
      ligacoes.forEach(([a, b], n) => {
        const pontosDoArco = arco(posicao(novas[a].lat, novas[a].lon), posicao(novas[b].lat, novas[b].lon))
        const tubo = new TubeGeometry(new CatmullRomCurve3(pontosDoArco.map((p) => new Vector3(...p))),
                                      32, escolhidas ? 0.0036 : 0.0024, 5)
        const inicio = posicoes.length / 3
        posicoes.push(...tubo.attributes.position.array)
        for (let i = 0; i < tubo.attributes.uv.count; i++) {
          trechos.push(tubo.attributes.uv.getX(i))
          fases.push((n * 0.618) % 1)
        }
        for (const i of tubo.index?.array ?? []) indices.push(inicio + i)
        tubo.dispose()
      })
      const gArcos = new BufferGeometry()
      gArcos.setAttribute("position", numeros(posicoes, 3))
      gArcos.setAttribute("trecho", numeros(trechos, 1))
      gArcos.setAttribute("fase", numeros(fases, 1))
      gArcos.setIndex(indices)
      arcos3d.geometry.dispose()
      arcos3d.geometry = gArcos
      arcos3d.visible = indices.length > 0
      if (parado) desenhar()
    },
    destruir() {
      cancelAnimationFrame(quadro)
      visivel = false
      tamanho.disconnect()
      naTela.disconnect()
      tela.removeEventListener("webglcontextlost", aoPerder)
      cena.traverse((o) => {
        if (o instanceof Mesh || o instanceof Points || o instanceof LineSegments) {
          o.geometry.dispose()
          o.material.dispose()
        }
      })
      atlas.dispose()
      renderizador.dispose()
      renderizador.forceContextLoss()
      tela.remove()
    },
  }
}

export type CenaGlobo = ReturnType<typeof criarCena>
