import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { GraficoRadar } from "@/kit/GraficoRadar"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { corDoTom } from "@/lib/tons"
import { buscarScoreB3 } from "./api"
import type { ScoreB3 } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

type Criterio = NonNullable<ScoreB3["dossie"]>["criterios"][number]
type Evento = NonNullable<ScoreB3["dossie"]>["eventos"][number]

// Só exibição: a nota chega pronta da API; aqui só o separador decimal.
const umaCasa = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 })
const nota = (v: number | string | null) => (typeof v === "number" && Number.isFinite(v) ? umaCasa.format(v) : "N/D")
const pctInteiro = (v: number | string | null) => (typeof v === "number" && Number.isFinite(v) ? `${Math.round(v)}%` : "N/D")

const COLUNAS_CRITERIOS: Coluna<Criterio>[] = [
  { chave: "trilha", rotulo: "Trilha", valor: (c) => c.trilha },
  { chave: "pontuacao", rotulo: "Pontuação", valor: (c) => c.pontuacao, formatar: nota, alinhar: "dir" },
  { chave: "cobertura", rotulo: "Cobertura (%)", valor: (c) => c.cobertura, formatar: pctInteiro, alinhar: "dir" },
  { chave: "indicadores", rotulo: "Indicadores B3", valor: (c) => c.indicadores },
]
const COLUNAS_EVENTOS: Coluna<Evento>[] = [
  { chave: "data", rotulo: "Data", valor: (e) => e.data },
  { chave: "categoria", rotulo: "Categoria", valor: (e) => e.categoria },
  { chave: "titulo", rotulo: "Título", valor: (e) => e.titulo },
]

function Lista({ titulo, itens }: { titulo: string; itens: string[] }) {
  return (
    <div>
      <p className="text-sm font-semibold">{titulo}</p>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
        {itens.map((t) => <li key={t}>{t}</li>)}
      </ul>
    </div>
  )
}

/** "📄 Dossiê, classificação e critérios avançados": fechado ao abrir, como o expander do Streamlit. */
function Dossie({ s }: { s: ScoreB3 }) {
  const d = s.dossie
  if (!d) return null
  return (
    <details data-testid="dossie-b3" className="rounded-md border px-3 py-2" style={borda}>
      <summary className="cursor-pointer text-sm font-semibold">📄 Dossiê, classificação e critérios avançados</summary>
      <div className="mt-3 space-y-4">
        {s.selo && (
          <span className="inline-block rounded-full border px-3 py-1 text-xs font-semibold"
                style={{ borderColor: corDoTom(s.selo.tom), color: corDoTom(s.selo.tom) }}>
            {s.selo.rotulo}
          </span>
        )}
        <p className="text-xs" style={suave}>{d.classificacao}</p>
        {d.erro && <Avisos avisos={[d.erro]} />}
        {d.flags.risco.map((f) => (
          <p key={f} role="alert" className="rounded-md border px-3 py-2 text-sm"
             style={{ borderColor: "var(--cor-alerta)", color: "var(--cor-alerta)" }}>{f}</p>
        ))}
        {d.flags.contexto.map((f) => (
          <p key={f} className="rounded-md border px-3 py-2 text-sm"
             style={{ borderColor: "var(--cor-info)", color: "var(--cor-info)" }}>{f}</p>
        ))}
        {d.flags.cobertura.length > 0 && <Avisos avisos={d.flags.cobertura} />}
        <div className="grid gap-4 sm:grid-cols-2">
          <Lista titulo="Tese / pontos fortes" itens={d.pontos_fortes} />
          <Lista titulo="Condições de invalidação" itens={d.invalidacao} />
        </div>
        <div>
          <p className="mb-2 text-sm font-semibold">Critérios avançados da classificação</p>
          <Tabela rotulo="Critérios avançados da classificação" colunas={COLUNAS_CRITERIOS} linhas={d.criterios}
                  idLinha={(c) => c.trilha} />
        </div>
        {d.juros && (
          <div>
            <p className="text-sm font-semibold">Sensibilidade aos juros brasileiros</p>
            <p className="text-xs" style={suave}>{d.juros}</p>
          </div>
        )}
        {d.eventos.length > 0 && (
          <div>
            <p className="mb-2 text-sm font-semibold">Eventos societários recentes (CVM)</p>
            <Tabela rotulo="Eventos societários recentes (CVM)" colunas={COLUNAS_EVENTOS} linhas={d.eventos}
                    idLinha={(e) => `${e.data}|${e.categoria}|${e.titulo}`} />
          </div>
        )}
      </div>
    </details>
  )
}

export function ConteudoScoreB3({ s }: { s: ScoreB3 }) {
  if (s.vazio) {
    return (
      <div className="space-y-3">
        <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{s.vazio}</p>
        <Avisos avisos={s.avisos} />
        <DetalhesTecnicos detalhes={s.detalhes} />
      </div>
    )
  }
  return (
    <div className="space-y-3">
      <Avisos avisos={s.avisos} />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {(s.cards ?? []).map((c, i) => (
          <div key={c.rotulo} className="space-y-2">
            <KpiCard id={`score-b3-${i}`} titulo={c.rotulo} valor={c.valor} detalhe="" tom="texto" />
            {i === 0 && s.selo && (
              <span data-testid="selo-score" className="inline-block rounded-full border px-3 py-1 text-xs font-semibold"
                    style={{ borderColor: corDoTom(s.selo.tom), color: corDoTom(s.selo.tom) }}>
                {s.selo.rotulo}
              </span>
            )}
          </div>
        ))}
      </div>
      {(s.radar ?? []).length > 0 && (
        <GraficoRadar rotulo={`Notas por trilha de ${s.ticker}`} eixos={s.radar ?? []} maximo={100} altura={360} />
      )}
      {s.referencia && <p className="text-xs" style={suave}>Referência da comparação: {s.referencia}.</p>}
      <p className="text-xs" style={suave}>{s.aviso_escala}</p>
      <Dossie s={s} />
      <DetalhesTecnicos detalhes={s.detalhes} />
    </div>
  )
}

/** Seção 🏆 Score e critérios de avaliação: carrega à parte, a análise da empresa não espera por ela. */
export function ScoreEmpresaB3({ ticker }: { ticker: string }) {
  return (
    <Secao titulo="🏆 Score e critérios de avaliação">
      <CarregaDados buscar={() => buscarScoreB3(ticker)} chave={`score-b3-${ticker}`}>
        {(s) => <ConteudoScoreB3 s={s} />}
      </CarregaDados>
    </Secao>
  )
}
