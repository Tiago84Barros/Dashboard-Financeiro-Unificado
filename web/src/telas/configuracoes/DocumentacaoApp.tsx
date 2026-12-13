import { useState, useSyncExternalStore } from "react"
import type { CSSProperties, ReactNode } from "react"
import { Abas } from "@/kit/Abas"
import { CarregaDados } from "@/kit/CarregaDados"
import { buscarDocumentacao, buscarVisaoGeral } from "./api"
import type { Documentacao, FluxoDoc } from "./tipos"

/**
 * 📚 Documentação, desenhada em React a partir do mesmo texto que o Streamlit
 * desenha (`core/documentacao_conteudo.py`, via `/api/configuracoes/documentacao`):
 * as 16 subabas na mesma ordem, cada fluxograma com a etapa clicável e o painel
 * explicativo, e o dicionário de indicadores com o filtro por grupo. A Visão
 * geral é o mesmo HTML do iframe do Streamlit, num iframe isolado (`sandbox=""`:
 * sem script, sem acesso à página). Só descreve o app: não lê banco nem muda nada.
 */

const suave: CSSProperties = { color: "var(--texto-suave)" }
const cartao: CSSProperties = { borderColor: "var(--borda)", background: "var(--cartao)" }
const ALTURA_VISAO_GERAL = 900

/** Segue a classe `dark` da raiz, que o botão de tema troca. */
function inscreverTema(aviso: () => void) {
  const obs = new MutationObserver(aviso)
  obs.observe(document.documentElement, { attributes: true, attributeFilter: ["class"] })
  return () => obs.disconnect()
}
const temaAtual = (): "dark" | "light" => (document.documentElement.classList.contains("dark") ? "dark" : "light")
const useTemaPagina = () => useSyncExternalStore(inscreverTema, temaAtual)

const idDaAba = (aba: Documentacao["abas"][number]) =>
  aba.tipo === "fluxo" ? aba.fluxo.chave : aba.tipo === "visao_geral" ? "visao-geral" : "indicadores"

function Intro({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div className="mb-4 rounded-lg border p-4" style={cartao}>
      <h3 className="text-base font-semibold">{titulo}</h3>
      <p className="mt-1 text-sm" style={suave}>{children}</p>
    </div>
  )
}

function VisaoGeral() {
  const tema = useTemaPagina()
  return (
    <CarregaDados buscar={() => buscarVisaoGeral(tema)} chave={tema}>
      {(v) => (
        <iframe title="Visão geral do app" srcDoc={v.html} sandbox=""
                className="w-full rounded-lg border" style={{ ...cartao, height: ALTURA_VISAO_GERAL }} />
      )}
    </CarregaDados>
  )
}

function Campo({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <div className="mt-3">
      <div className="text-xs font-semibold uppercase tracking-wide" style={suave}>{rotulo}</div>
      <div className="mt-1 text-sm">{children}</div>
    </div>
  )
}

function Bloco({ texto }: { texto: string }) {
  return (
    <pre className="mt-1 whitespace-pre-wrap rounded-md border p-3 text-xs"
         style={{ ...cartao, fontFamily: "ui-monospace, SFMono-Regular, Consolas, monospace" }}>
      {texto}
    </pre>
  )
}

function Fluxo({ fluxo, intro }: { fluxo: FluxoDoc; intro: string }) {
  const [selecionada, setSelecionada] = useState(fluxo.padrao)
  const etapa = fluxo.etapas.find((e) => e.id === selecionada) ?? fluxo.etapas.find((e) => e.id === fluxo.padrao)
  const d = etapa?.detalhe
  return (
    <div>
      <Intro titulo={fluxo.titulo}>{fluxo.subtitulo} {intro}</Intro>
      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        <nav aria-label="Sequência do fluxo" className="rounded-lg border p-3" style={cartao}>
          <div className="mb-2 text-sm font-semibold">Sequência do fluxo</div>
          <ol className="space-y-1">
            {fluxo.etapas.map((e, i) => {
              const ativa = e.id === etapa?.id
              return (
                <li key={e.id}>
                  <button type="button" aria-pressed={ativa} onClick={() => setSelecionada(e.id)}
                          className="w-full rounded-md border px-3 py-2 text-left text-sm"
                          style={ativa
                            ? { borderColor: "var(--cor-info)", background: "var(--cor-info)", color: "#fff", fontWeight: 600 }
                            : { borderColor: "var(--borda)", color: "var(--texto)" }}>
                    {e.camada}: {e.rotulo}
                  </button>
                  {i < fluxo.etapas.length - 1 && <div aria-hidden className="text-center text-xs" style={suave}>↓</div>}
                </li>
              )
            })}
          </ol>
        </nav>
        {d && (
          <section aria-label="Etapa selecionada" data-testid="doc-etapa" className="rounded-lg border p-4" style={cartao}>
            <div className="text-xs uppercase tracking-wide" style={suave}>Etapa selecionada</div>
            <h4 className="text-lg font-semibold">{d.titulo}</h4>
            <Campo rotulo="Objetivo">{d.objetivo}</Campo>
            <Campo rotulo="Dados utilizados">{d.dados}</Campo>
            <Campo rotulo="Fórmula matemática ou regra de cálculo"><Bloco texto={d.formula} /></Campo>
            <Campo rotulo="Exemplo numérico simplificado"><Bloco texto={d.exemplo} /></Campo>
            <Campo rotulo="Interpretação">{d.interpretacao}</Campo>
            <Campo rotulo="Impacto no fluxo">{d.impacto}</Campo>
            <div role="note" className="mt-4 rounded-md border p-3 text-sm"
                 style={{ borderColor: "var(--cor-alerta)", color: "var(--texto)" }}>
              {d.limitacao}
            </div>
            {fluxo.notas.map((n) => <p key={n} className="mt-2 text-xs" style={suave}>{n}</p>)}
          </section>
        )}
      </div>
    </div>
  )
}

function Indicadores({ dados }: { dados: Documentacao["indicadores"] }) {
  const [grupo, setGrupo] = useState("Todos")
  const itens = dados.itens.filter((i) => grupo === "Todos" || i.grupo === grupo)
  const titulo = (t: string) => <h4 className="mb-2 mt-6 text-sm font-semibold">{t}</h4>
  return (
    <div>
      <Intro titulo={dados.titulo}>{dados.intro}</Intro>
      {titulo("Indicadores usados no score e nas análises")}
      <div role="group" aria-label="Grupo" className="mb-3 flex flex-wrap gap-1">
        {dados.grupos.map((g) => (
          <button key={g} type="button" aria-pressed={g === grupo} onClick={() => setGrupo(g)}
                  className="rounded-full border px-3 py-1 text-xs"
                  style={g === grupo ? { borderColor: "var(--cor-info)", color: "var(--cor-info)", fontWeight: 600 } : { ...cartao, ...suave }}>
            {g}
          </button>
        ))}
      </div>
      <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {itens.map((i) => (
          <li key={i.indicador} data-testid="doc-indicador" className="rounded-lg border p-4"
              style={{ ...cartao, borderTop: `3px solid var(--cor-${i.tom})` }}>
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-semibold">{i.indicador}</span>
              <span className="text-xs" style={{ color: `var(--cor-${i.tom})` }}>{i.grupo}</span>
            </div>
            <Campo rotulo="O que mede">{i.o_que_mede}</Campo>
            <Campo rotulo="Importância na análise">{i.importancia}</Campo>
            <Campo rotulo="Como interpretar">{i.leitura}</Campo>
            <p className="mt-3 text-xs italic" style={suave}>{i.autores}</p>
          </li>
        ))}
      </ul>
      {titulo("Demonstrações financeiras e bases auxiliares")}
      <ul className="grid gap-3 md:grid-cols-2">
        {dados.demonstracoes.map((d) => (
          <li key={d.demonstracao} className="rounded-lg border p-4" style={cartao}>
            <div className="font-semibold">{d.demonstracao}</div>
            <Campo rotulo="Componentes">{d.componentes}</Campo>
            <Campo rotulo="Importância">{d.importancia}</Campo>
            <Campo rotulo="Cuidados">{d.cuidados}</Campo>
          </li>
        ))}
      </ul>
      {titulo("Como os autores entram na leitura")}
      <ul className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {dados.autores.map((a) => (
          <li key={a.autor} className="rounded-lg border p-4" style={cartao}>
            <div className="font-semibold">{a.autor}</div>
            <p className="mt-1 text-sm" style={suave}>{a.texto}</p>
          </li>
        ))}
      </ul>
      <p className="mt-3 text-xs" style={suave}>{dados.nota_autores}</p>
    </div>
  )
}

function Corpo({ doc }: { doc: Documentacao }) {
  return (
    <Abas rotulo="Documentação" nome="subaba" abas={doc.abas.map((aba) => ({
      id: idDaAba(aba),
      rotulo: aba.rotulo,
      conteudo: aba.tipo === "fluxo"
        ? <Fluxo key={aba.fluxo.chave} fluxo={aba.fluxo} intro={doc.intro_fluxo} />
        : aba.tipo === "visao_geral" ? <VisaoGeral /> : <Indicadores dados={doc.indicadores} />,
    }))} />
  )
}

export function DocumentacaoApp() {
  return (
    <CarregaDados buscar={buscarDocumentacao} vazio={(d) => d.abas.length === 0}
                  mensagemVazio="A documentação não tem abas para mostrar.">
      {(doc) => <Corpo doc={doc} />}
    </CarregaDados>
  )
}
