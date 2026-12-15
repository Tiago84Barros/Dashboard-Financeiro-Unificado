import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { corDoTom } from "@/lib/tons"
import { AnaliseDesempenho } from "./AnaliseDesempenho"
import { buscarAnaliseTesouro } from "./api"
import { ChatCarteira } from "./ChatCarteira"
import { PainelVendaTesouro } from "./PainelVendaTesouro"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { AnaliseTesouroPayload, AnoConjuntura, CardTitulo, ConjunturaTesouro, TesouroSemMarcacao } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const caixa = { background: "var(--cartao)", borderColor: "var(--borda)" }
const rotuloPequeno = "text-[0.65rem] uppercase tracking-wide"

function Info({ children, alerta = false, testid }: { children: React.ReactNode; alerta?: boolean; testid?: string }) {
  if (children === null || children === undefined || children === "") return null
  return (
    <p role={alerta ? "alert" : undefined} data-testid={testid} className="rounded-md border px-3 py-2 text-sm"
       style={{ ...caixa, borderLeft: `3px solid ${alerta ? "var(--cor-alerta)" : "var(--cor-info)"}` }}>{children}</p>
  )
}

function Titulo({ c }: { c: CardTitulo }) {
  const cor = corDoTom(c.tom)
  return (
    <div data-testid={`card-titulo-${c.ticker}`} className="rounded-lg border p-4"
         style={{ ...caixa, borderLeft: `4px solid ${cor}` }}>
      <div className="mb-2 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="font-extrabold">{c.titulo}</div>
          <div className="text-xs" style={suave}>{c.sub}</div>
        </div>
        <div className="shrink-0 text-right">
          <div className={`${rotuloPequeno} font-extrabold`} style={{ color: "var(--cor-info)" }}>RETORNO MERCADO/CUSTO</div>
          <div className="text-lg font-extrabold" style={{ color: "var(--cor-info)" }}>{c.retorno}</div>
        </div>
      </div>
      <div className="grid gap-2 border-t py-2" style={{ borderColor: "var(--borda)", gridTemplateColumns: `repeat(${c.celulas.length}, minmax(0, 1fr))` }}>
        {c.celulas.map((cel) => (
          <div key={cel.rotulo}>
            <div className={rotuloPequeno} style={suave}>{cel.rotulo}</div>
            <div className="text-sm font-bold" style={{ color: cel.tom ? corDoTom(cel.tom) : "var(--texto-suave)" }}>{cel.valor}</div>
          </div>
        ))}
      </div>
      <p data-testid="suficiencia" className="text-sm" style={suave}>
        <strong style={{ color: cor }}>{c.suficiencia.icone} {c.suficiencia.label}:</strong> {c.suficiencia.msg}
      </p>
    </div>
  )
}

function SemMarcacao({ s }: { s: TesouroSemMarcacao }) {
  return (
    <>
      <Secao titulo={`🏦 ${s.titulo}`} subtitulo={s.subtitulo}>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {s.kpis.map((k, i) => <KpiCard key={k.id} id={`tesouro-${k.id}`} titulo={k.titulo} valor={k.valor} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />)}
        </div>
        <div className="mt-3"><Info alerta>{s.alerta}</Info></div>
      </Secao>
      <Secao titulo={`📊 ${s.titulo_cards}`}>
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {s.cards.map((c) => <Titulo key={c.ticker} c={c} />)}
        </div>
        <p data-testid="nota-cards" className="mt-2 text-xs" style={suave}>{s.nota_cards}</p>
      </Secao>
    </>
  )
}

const celula = (v: number | string | null) => (v === null || v === undefined ? "—" : String(v))

function Serie({ anos }: { anos: AnoConjuntura[] }) {
  if (anos.length === 0) return null
  return (
    <details data-testid="serie-recente" className="mt-3 rounded-md border px-3 py-2 text-sm" style={caixa}>
      <summary className="cursor-pointer font-semibold">Série recente</summary>
      <table className="mt-2 w-full text-right">
        <thead style={suave}>
          <tr><th className="text-left">Ano</th><th>Selic</th><th>IPCA</th><th>Juro real ex post</th><th>Câmbio</th></tr>
        </thead>
        <tbody>
          {anos.map((a) => (
            <tr key={String(a.ano)}>
              <td className="text-left">{celula(a.ano)}</td><td>{celula(a.selic)}</td><td>{celula(a.ipca)}</td>
              <td>{celula(a.juros_real_ex_ante)}</td><td>{celula(a.cambio)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  )
}

function Conjuntura({ c }: { c: ConjunturaTesouro }) {
  return (
    <Secao titulo={c.titulo}>
      {c.erro && <Info alerta>{c.erro}</Info>}
      {c.cards.length > 0 && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {c.cards.map((k) => (
            <div key={k.rotulo} data-testid={`conjuntura-${k.rotulo}`} className="rounded-md border p-3" style={caixa}>
              <div className={`${rotuloPequeno} font-extrabold`} style={suave}>{k.rotulo}</div>
              <div className="text-xl font-extrabold" style={{ color: "var(--cor-texto)" }}>{k.valor}</div>
              <div className="text-xs" style={suave}>ano {k.ano}</div>
            </div>
          ))}
        </div>
      )}
      <Serie anos={c.anos} />
      {c.nota && <p data-testid="nota-conjuntura" className="mt-2 text-xs" style={suave}>{c.nota}</p>}
    </Secao>
  )
}

function Conteudo({ p }: { p: AnaliseTesouroPayload }) {
  if (!p.tem_titulos) {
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
      {p.painel && <PainelVendaTesouro p={p.painel} />}
      {p.pobre && <SemMarcacao s={p.pobre} />}
      <Secao titulo={p.medias.titulo}>
        <p className="mb-2 text-xs" style={suave}>{p.medias.nota}</p>
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
          {p.medias.cards.map((k) => (
            <div key={k.titulo} data-testid={`media-tesouro-${k.titulo}`} className="rounded-md border p-3" style={caixa}>
              <div className={rotuloPequeno} style={suave}>{k.titulo}</div>
              <div className="text-xl font-bold" style={{ color: corDoTom(k.tom) }}>{k.valor}</div>
              <div className="text-xs" style={suave}>{k.detalhe}</div>
            </div>
          ))}
        </div>
        {p.medias.composicao && <p data-testid="composicao" className="mt-2 text-xs" style={suave}>{p.medias.composicao}</p>}
      </Secao>
      <AnaliseDesempenho subaba="tesouro" />
      {p.conjuntura && <Conjuntura c={p.conjuntura} />}
      <Avisos avisos={p.avisos} />
      <DetalhesTecnicos detalhes={p.detalhes} />
      <ChatCarteira classe="tesouro" />
    </>
  )
}

/** Análise › Tesouro (`views/investimentos.py`): painel de venda (com a marcação dos lotes) ou caminho sem marcação, médias e conjuntura. */
export function AnaliseTesouro() {
  return <CarregaDados buscar={buscarAnaliseTesouro}>{(p) => <Conteudo p={p} />}</CarregaDados>
}
