import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { corDoTom } from "@/lib/tons"
import { buscarAnaliseExterior } from "./api"
import { CardDoAtivo } from "./CardDoAtivo"
import { DetalhesTecnicos } from "./Risco"
import type { AnaliseExteriorPayload, ConfrontoUniverso, GradeMedias, ValuationsClasse } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const caixa = { background: "var(--cartao)", borderColor: "var(--borda)" }

function Info({ children, alerta = false }: { children: React.ReactNode; alerta?: boolean }) {
  return (
    <p role={alerta ? "alert" : undefined} className="rounded-md border px-3 py-2 text-sm"
       style={{ ...caixa, borderLeft: `3px solid ${alerta ? "var(--cor-alerta)" : "var(--cor-info)"}` }}>{children}</p>
  )
}

function Grade({ g, i }: { g: GradeMedias; i: number }) {
  return (
    <div>
      <p className="mb-2 text-sm font-bold">{g.sub}</p>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
        {g.cards.map((c) => (
          <div key={c.chave} data-testid={`media-${i}-${c.chave}`} className="rounded-md border p-2" style={caixa}>
            <div className="text-[0.65rem] uppercase tracking-wide" style={suave}>{c.rotulo}</div>
            <div className="text-lg font-bold" style={{ color: "var(--cor-texto)" }}>{c.valor}</div>
          </div>
        ))}
      </div>
      {g.info && <div className="mt-2"><Info>{g.info}</Info></div>}
    </div>
  )
}

function Medias({ v }: { v: ValuationsClasse }) {
  return (
    <Secao titulo={v.titulo}>
      {!v.disponivel ? (v.info && <Info>{v.info}</Info>) : (
        <>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {v.grades.map((g, i) => <Grade key={g.titulo + i} g={g} i={i} />)}
          </div>
          {v.legenda && <p data-testid="medias-legenda" className="mt-3 text-xs" style={suave}>{v.legenda}</p>}
        </>
      )}
    </Secao>
  )
}

function Confronto({ c }: { c: ConfrontoUniverso }) {
  return (
    <Secao titulo={c.titulo}>
      {c.estado === "erro" && <Info alerta>{c.mensagem}</Info>}
      {c.estado === "vazio" && <Info>{c.mensagem}</Info>}
      {c.estado === "ok" && (
        <div className="space-y-2">
          {c.linhas.map((l) => (
            <div key={l.ticker} data-testid={`confronto-${l.ticker}`} className="flex items-center justify-between gap-3 rounded-md border p-3"
                 style={{ ...caixa, borderLeft: `3px solid ${corDoTom(l.tom)}` }}>
              <div className="min-w-0">
                <div className="font-bold">{l.ticker}</div>
                <div className="text-xs" style={suave}>{l.subtitulo}</div>
                {l.extras.length > 0 && <div className="text-xs" style={suave}>{l.extras.join(" · ")}</div>}
              </div>
              <div className="shrink-0 text-right">
                <span className="text-xl font-bold" style={{ color: corDoTom(l.tom) }}>{l.nota}</span>
                <span className="text-xs" style={suave}>/100</span>
                {l.badge && <div className="text-xs" style={{ color: corDoTom(l.tom) }}>{l.badge}</div>}
              </div>
            </div>
          ))}
        </div>
      )}
      {c.rodape && <p data-testid="confronto-rodape" className="mt-2 text-xs" style={suave}>{c.rodape}</p>}
    </Secao>
  )
}

function Conteudo({ p }: { p: AnaliseExteriorPayload }) {
  if (!p.tem_posicoes) {
    return (
      <>
        <Info>{p.mensagem}</Info>
        <Avisos avisos={p.avisos} />
        <DetalhesTecnicos detalhes={p.detalhes} />
      </>
    )
  }
  return (
    <>
      <Secao titulo={p.titulo} subtitulo={p.subtitulo}>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
          {p.kpis.map((k, i) => <KpiCard key={k.id} id={k.id} titulo={k.titulo} valor={k.valor} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />)}
        </div>
      </Secao>
      <Secao titulo={p.titulo_posicoes}>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {p.cards.map((c) => <CardDoAtivo key={c.ticker} c={c} />)}
        </div>
      </Secao>
      {p.valuations && <Medias v={p.valuations} />}
      {p.confronto && <Confronto c={p.confronto} />}
      <p data-testid="nota-chat" className="mt-6 text-sm" style={suave}>{p.nota_chat}</p>
      <Avisos avisos={p.avisos} />
      <DetalhesTecnicos detalhes={p.detalhes} />
    </>
  )
}

/** Análise › Exterior (`views/investimentos.py`): KPIs, cards, médias de valuation e confronto com o universo dos EUA. */
export function AnaliseExterior() {
  return <CarregaDados buscar={buscarAnaliseExterior}>{(p) => <Conteudo p={p} />}</CarregaDados>
}
