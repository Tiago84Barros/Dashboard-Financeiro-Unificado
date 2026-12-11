// Alocação Black-Litterman e benchmark composto (etapa 4h3a). Todo número e
// texto vem pronto de core.portfolio_global_bl via API; aqui só se exibe.
import { GraficoFronteira } from "@/kit/GraficoFronteira"
import { GraficoLinhasTempo } from "@/kit/GraficoLinhasTempo"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import type { Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import type { Tom } from "@/types"
import type { BenchmarkBl, BlackLittermanPg, CartaoBl, LinhaBl, LinhaClasseBl, TextosBl } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

function tomDe(positivo: boolean | null | undefined): Tom {
  if (positivo === true) return "positivo"
  if (positivo === false) return "negativo"
  return "texto"
}

/** Cartões do Streamlit (`card_metrica`): ajuda no `title`; com delta, o valor leva o tom do sinal. */
function CartoesBl({ id, cartoes, colunas }: { id: string; cartoes: CartaoBl[]; colunas: string }) {
  return (
    <div data-testid={id} className={`grid gap-3 ${colunas}`}>
      {cartoes.map((c, i) => (
        <div key={c.id} title={c.ajuda}>
          <KpiCard id={`${id}-${c.id}`} titulo={c.titulo} valor={c.valor} detalhe={c.delta ?? ""}
                   tom={c.delta ? tomDe(c.positivo) : "texto"} cor={c.cor} atrasoMs={i * 40} />
        </div>
      ))}
    </div>
  )
}

function Indisponivel({ texto }: { texto: string }) {
  return <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{texto}</p>
}

/** Coluna numérica: ordena pelo número, mostra o texto pronto da API. */
function coluna<L extends { textos: TextosBl }>(chave: keyof TextosBl, rotulo: string, valor: (l: L) => number | null, ajuda?: string): Coluna<L> {
  return { chave, rotulo, valor, ajuda, formatar: (_v, l) => l?.textos[chave] ?? "N/D" }
}

const COLUNAS_ATIVO: Coluna<LinhaBl>[] = [
  { chave: "ativo", rotulo: "Ativo", valor: (l) => l.ativo, alinhar: "esq" },
  { chave: "classe", rotulo: "Classe", valor: (l) => l.classe, alinhar: "esq" },
  coluna("meta", "Meta", (l) => l.meta),
  coluna("bl", "Black-Litterman", (l) => l.bl),
  coluna("real", "Real", (l) => l.real),
  coluna("diferenca", "BL − meta (pp)", (l) => l.diferenca),
  coluna("z", "z do score", (l) => l.z),
  coluna("alpha", "α da view", (l) => l.alpha),
  coluna("pi", "π", (l) => l.pi),
  coluna("mu", "μ BL", (l) => l.mu),
]

const COLUNAS_CLASSE: Coluna<LinhaClasseBl>[] = [
  { chave: "classe", rotulo: "Classe", valor: (l) => l.classe, alinhar: "esq" },
  coluna("meta", "Meta", (l) => l.meta),
  coluna("bl", "Black-Litterman", (l) => l.bl),
  coluna("real", "Real (ativos do modelo)", (l) => l.real),
]

function Benchmark({ b }: { b: BenchmarkBl }) {
  return (
    <section aria-label={b.titulo} className="mt-6 space-y-3">
      <h4 className="text-base font-semibold">{b.titulo}</h4>
      {b.pesos && <p className="text-xs" style={suave}>{b.pesos}</p>}
      {b.info ? <Indisponivel texto={b.info} /> : (
        <>
          <CartoesBl id="bl-benchmark" cartoes={b.cartoes} colunas="sm:grid-cols-3" />
          <GraficoLinhasTempo rotulo={`${b.titulo}: ${b.eixo_y}`} series={b.series} pontos={b.pontos} />
          {b.nota && <p className="text-xs" style={suave}>{b.nota}</p>}
        </>
      )}
    </section>
  )
}

/** Painel "Alocação Black-Litterman": mesma ordem do Streamlit. */
export function BlackLitterman({ bl }: { bl: BlackLittermanPg }) {
  return (
    <Secao titulo={bl.titulo}>
      <div data-testid="black-litterman" className="space-y-4">
        <div className="text-xs" style={suave}><TextoSimples texto={bl.intro} /></div>
        {bl.info ? <Indisponivel texto={bl.info} /> : (
          <>
            {bl.aviso_teorico && <div className="text-xs" style={suave}><TextoSimples texto={bl.aviso_teorico} /></div>}
            <CartoesBl id="bl-parametros" cartoes={bl.parametros} colunas="sm:grid-cols-2 lg:grid-cols-4" />
            {bl.confianca.length > 0 && (
              <CartoesBl id="bl-confianca" cartoes={bl.confianca} colunas="sm:grid-cols-3" />
            )}
            <Tabela rotulo="Pesos por ativo" colunas={COLUNAS_ATIVO} linhas={bl.tabela} idLinha={(l) => l.ativo} />
            <div>
              <Tabela rotulo="Pesos por classe" colunas={COLUNAS_CLASSE} linhas={bl.por_classe} idLinha={(l) => l.classe} />
              {bl.nota_por_classe && <p className="mt-2 text-xs" style={suave}>{bl.nota_por_classe}</p>}
            </div>
            {bl.fronteira && (
              <div>
                <GraficoFronteira rotulo={bl.fronteira.rotulo} pontos={bl.fronteira.pontos} marcadores={bl.fronteira.marcadores}
                                  cor={bl.fronteira.cor} rotuloX={bl.fronteira.eixo_x} rotuloY={bl.fronteira.eixo_y} />
                <p className="mt-2 text-xs" style={suave}>{bl.fronteira.nota}</p>
              </div>
            )}
            {bl.como_score && (
              <details className="rounded-lg border" style={borda}>
                <summary className="cursor-pointer px-3 py-2 text-sm">{bl.como_score.titulo}</summary>
                <div className="px-3 pb-3 text-sm"><TextoSimples texto={bl.como_score.texto} /></div>
              </details>
            )}
            {bl.benchmark && <Benchmark b={bl.benchmark} />}
          </>
        )}
      </div>
    </Secao>
  )
}
