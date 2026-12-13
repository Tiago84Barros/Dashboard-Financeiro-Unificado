import { useMemo, useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { buscarMapa } from "./api"
import type { Mapa, NoMapa } from "./tipos"

/**
 * 🗺️ Mapa do App, desenhado em React a partir do mesmo `docs/mapa_app/mapa.json`
 * que o iframe do Streamlit usa. Espelha o `docs/mapa_app/modelo.html`: números
 * do topo, busca sem acento, trilha com "‹ Voltar", cartão do nível atual e
 * caixas dos filhos ("partes ›" abre outro nível; "ler"/"fechar" mostra a
 * explicação da folha). Só descreve o app: não lê banco nem muda nada.
 */

interface No {
  id: number
  dado: NoMapa
  pai: No | null
  nivel: number
  /** Cor da tela do menu (nível 1), herdada pelos ramos abaixo dela. */
  rampa: number
  /** Funciona por trás: o próprio nó ou um ancestral tem `bastidores`. */
  tracejada: boolean
  texto: string
  filhos: No[]
}

const normal = (s: string | undefined) => (s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
const partes = (k: number) => (k === 1 ? "1 parte" : `${k} partes`)
const nomeCurto = (n: No) => (n.nivel === 0 ? "Dashboard Financeiro" : n.dado.nome)
const corDa = (n: No) => `var(--cat-${(n.rampa % 10) + 1})`

function preparar(raiz: NoMapa): No[] {
  const nos: No[] = []
  const visitar = (dado: NoMapa, pai: No | null, rampa: number, nivel: number): No => {
    const n: No = {
      id: nos.length, dado, pai, nivel,
      rampa: nivel === 1 ? dado.cor ?? 0 : rampa,
      tracejada: dado.bastidores || Boolean(pai?.tracejada),
      texto: normal([dado.nome, dado.resumo, dado.explicacao].join(" ")),
      filhos: [],
    }
    nos.push(n)
    n.filhos = dado.filhos.map((f) => visitar(f, n, n.rampa, nivel + 1))
    return n
  }
  visitar(raiz, null, 0, 0)
  return nos
}

function caminho(n: No): No[] {
  const c: No[] = []
  for (let x: No | null = n; x; x = x.pai) c.unshift(x)
  return c
}

function procurar(nos: No[], termoBruto: string): No[] | null {
  const termo = normal(termoBruto.trim())
  if (termo.length < 2) return null
  const naNome = (n: No) => (normal(n.dado.nome).includes(termo) ? 0 : 1)
  return nos
    .filter((n) => n.nivel > 0 && n.texto.includes(termo))
    .sort((a, b) => naNome(a) - naNome(b) || a.id - b.id)
}

const estiloSuave = { color: "var(--texto-suave)" }

function SoAdmin() {
  return (
    <span className="mx-1 rounded-full border px-2 py-0.5 text-[11px] font-medium"
          style={{ borderColor: "var(--cor-alerta)", color: "var(--cor-alerta)" }}>
      só administrador
    </span>
  )
}

function Explorador({ mapa }: { mapa: Mapa }) {
  const nos = useMemo(() => preparar(mapa.raiz), [mapa])
  const [atualId, setAtualId] = useState(0)
  const [lendo, setLendo] = useState<Set<number>>(new Set())
  const [destaque, setDestaque] = useState<number | null>(null)
  const [busca, setBusca] = useState("")
  const atual = nos[atualId]
  const achados = useMemo(() => procurar(nos, busca), [nos, busca])

  const irPara = (n: No, foco?: No) => {
    setAtualId(n.id)
    setLendo(new Set(foco ? [foco.id] : []))
    setDestaque(foco ? foco.id : null)
  }
  const alternar = (id: number) => setLendo((s) => {
    const novo = new Set(s)
    if (novo.has(id)) novo.delete(id)
    else novo.add(id)
    return novo
  })
  const cam = caminho(atual)

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-3 gap-3">
        {[
          ["mapa-telas", mapa.numeros.telas, "telas no menu"],
          ["mapa-partes", mapa.numeros.partes, "partes no mapa"],
          ["mapa-admin", mapa.numeros.so_admin, "só para administrador"],
        ].map(([id, valor, rotulo]) => (
          <div key={id} data-testid={id} className="rounded-lg border p-3"
               style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
            <div className="text-2xl font-semibold">{valor}</div>
            <div className="text-xs" style={estiloSuave}>{rotulo}</div>
          </div>
        ))}
      </div>

      <div className="relative">
        <input type="search" value={busca} onChange={(e) => setBusca(e.target.value)}
               aria-label="Procurar no mapa" placeholder="Procurar no mapa (ex.: dividendos, extrato, carteira)"
               className="w-full rounded-md border px-3 py-2 text-sm"
               style={{ borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }} />
        {achados && (
          <div data-testid="mapa-achados" className="mt-1 rounded-md border p-2"
               style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
            <p className="px-1 pb-1 text-xs" style={estiloSuave}>
              {achados.length === 0 ? "Nada encontrado. Tente outra palavra."
                : achados.length === 1 ? "1 parte encontrada" : `${achados.length} partes encontradas`}
            </p>
            <ul>
              {achados.slice(0, 40).map((n) => (
                <li key={n.id}>
                  <button type="button" className="w-full rounded px-1 py-1 text-left text-sm hover:underline"
                          onClick={() => { setBusca(""); irPara(n.pai ?? n, n) }}>
                    <span>{n.dado.nome}</span>
                    <span className="ml-2 text-xs" style={estiloSuave}>
                      {caminho(n).slice(1, -1).map((x) => x.dado.nome).join(" › ") || "Tela do menu"}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <nav aria-label="Caminho no mapa" className="flex flex-wrap items-center gap-1 text-sm">
        {cam.length > 1 && (
          <button type="button" className="mr-2 rounded-md border px-2 py-0.5"
                  style={{ borderColor: "var(--borda)" }} onClick={() => irPara(atual.pai ?? atual)}>
            ‹ Voltar
          </button>
        )}
        {cam.map((n, i) => (
          <span key={n.id} className="flex items-center gap-1">
            {i > 0 && <span style={estiloSuave}>›</span>}
            {i < cam.length - 1
              ? <button type="button" className="underline-offset-2 hover:underline" style={{ color: "var(--cor-info)" }}
                        onClick={() => irPara(n)}>{nomeCurto(n)}</button>
              : <span aria-current="location" className="font-medium">{nomeCurto(n)}</span>}
          </span>
        ))}
      </nav>

      <section data-testid="mapa-atual" className="rounded-lg border p-4"
               style={{
                 borderColor: "var(--borda)", borderLeftColor: atual.nivel > 0 ? corDa(atual) : "var(--borda)", background: "var(--cartao)",
                 borderStyle: atual.tracejada ? "dashed" : "solid", borderLeftWidth: atual.nivel > 0 ? 4 : 1,
               }}>
        {atual.nivel === 1 && atual.dado.grupo && <p className="text-xs uppercase tracking-wide" style={estiloSuave}>{atual.dado.grupo}</p>}
        <h3 className="text-lg font-semibold">{atual.dado.nome}{atual.dado.so_admin && <SoAdmin />}</h3>
        {atual.dado.resumo && <p className="mt-1 text-sm">{atual.dado.resumo}</p>}
        {atual.dado.explicacao && <p className="mt-2 text-sm" style={estiloSuave}>{atual.dado.explicacao}</p>}
        {atual.filhos.length > 0 && <p className="mt-2 text-xs" style={estiloSuave}>{partes(atual.filhos.length)} abaixo</p>}
      </section>

      {atual.filhos.length === 0
        ? <p style={estiloSuave}>Esta é a última parte deste ramo.</p>
        : (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {atual.filhos.map((f) => {
              const aberto = lendo.has(f.id)
              return (
                <li key={f.id} data-testid={`mapa-caixa-${f.id}`} className="flex flex-col rounded-lg border p-3"
                    style={{
                      borderColor: "var(--borda)", borderLeftColor: corDa(f), background: "var(--cartao)", borderLeftWidth: 4,
                      borderStyle: f.tracejada ? "dashed" : "solid",
                      outline: destaque === f.id ? "2px solid var(--cor-info)" : undefined,
                    }}>
                  {f.nivel === 1 && f.dado.grupo && <p className="text-xs uppercase tracking-wide" style={estiloSuave}>{f.dado.grupo}</p>}
                  <p className="font-medium">{f.dado.nome}{f.dado.so_admin && <SoAdmin />}</p>
                  {f.dado.resumo && <p className="mt-1 text-sm" style={estiloSuave}>{f.dado.resumo}</p>}
                  {aberto && f.filhos.length === 0 && f.dado.explicacao && (
                    <p className="mt-2 text-sm">{f.dado.explicacao}</p>
                  )}
                  <div className="mt-auto pt-2 text-right text-sm">
                    {f.filhos.length > 0
                      ? <button type="button" style={{ color: "var(--cor-info)" }} onClick={() => irPara(f)}
                                aria-label={`Abrir ${f.dado.nome}: ${partes(f.filhos.length)}`}>
                          {partes(f.filhos.length)} ›
                        </button>
                      : <button type="button" style={{ color: "var(--cor-info)" }} aria-expanded={aberto}
                                aria-label={`${aberto ? "Fechar" : "Ler"} ${f.dado.nome}`} onClick={() => alternar(f.id)}>
                          {aberto ? "fechar" : "ler"}
                        </button>}
                  </div>
                </li>
              )
            })}
          </ul>
        )}

      <ul className="space-y-1 text-xs" style={estiloSuave}>
        <li>{'caixa com "partes ›": abre outro fluxograma'}</li>
        <li><span className="mr-1 inline-block h-3 w-6 rounded border border-dashed align-middle"
                  style={{ borderColor: "var(--texto-suave)" }} />tracejada: funciona por trás, sem tela própria</li>
        <li><SoAdmin /> aparece só para quem administra o app</li>
      </ul>
      <footer className="text-xs" style={estiloSuave}>
        {mapa.data_mapa && <p>Montado a partir do código do Dashboard Financeiro em {mapa.data_mapa}.</p>}
        <p>O mapa só descreve o app. Ele não abre o app nem muda nada nele.</p>
      </footer>
    </div>
  )
}

export function MapaApp() {
  return (
    <>
      <p className="mb-3 text-sm" style={estiloSuave}>
        Todas as telas do app num fluxograma só, em linguagem simples. Toque numa caixa para ver o que existe dentro dela.
      </p>
      <h3 className="text-lg font-semibold">Mapa do Dashboard Financeiro</h3>
      <p className="mb-3 text-sm" style={estiloSuave}>
        O fluxograma começa pelas telas do menu. Toque numa caixa para abrir o fluxograma do que existe dentro dela;
        caixas marcadas com “ler” são a última parte do ramo e mostram a explicação ali mesmo. Para voltar, use o
        caminho logo acima do desenho.
      </p>
      <CarregaDados buscar={buscarMapa}>{(mapa) => <Explorador mapa={mapa} />}</CarregaDados>
    </>
  )
}
