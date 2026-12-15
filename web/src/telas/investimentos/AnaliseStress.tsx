import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoBarrasFaixa } from "@/kit/GraficoBarrasFaixa"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import type { Coluna, Valor } from "@/kit/Tabela"
import { Tabela } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { casasFixas, decimal, moeda, percentual, valido } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { buscarAnaliseStress } from "./api"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { LinhaStress, StressDisponivel } from "./tipos"

// Iguais a core/investimentos_stress_tela.py::TITULO e SUBTITULO (o Streamlit os desenha antes de ler os dados).
const TITULO = "🌪️ Stress Tests Históricos"
const SUBTITULO = "Quanto a carteira de hoje perderia se cada crise passada se repetisse agora — choques calibrados em "
  + "dados B3/BCB. Evento ainda em curso entra com o choque observado até agora."

const suave = { color: "var(--texto-suave)" }

const num = (v: Valor) => (typeof v === "number" ? v : null)
const fMoeda = (v: Valor) => moeda(num(v))
const fPct = (v: Valor) => percentual(num(v))
const fQueda = (v: Valor) => `-${percentual(num(v))}`
const fDec = (v: Valor) => decimal(num(v))
const fContribuicao = (v: Valor) => `${casasFixas(num(v), 0)}%`
const fRecuperacao = (v: Valor) => { const n = num(v); return valido(n) ? `${casasFixas(n, 0)} meses` : "" }
const nulo = (v: number | null | undefined): Valor => v ?? null

const colTexto = (chave: keyof LinhaStress, rotulo: string): Coluna<LinhaStress> =>
  ({ chave, rotulo, valor: (l) => (l[chave] as string | undefined) ?? "" })
const colNum = (chave: keyof LinhaStress, rotulo: string, formatar: (v: Valor) => string, ajuda?: string): Coluna<LinhaStress> =>
  ({ chave, rotulo, valor: (l) => nulo(l[chave] as number | null | undefined), formatar, alinhar: "dir", ajuda })

function Conteudo({ s }: { s: StressDisponivel }) {
  const colsIndexador: Coluna<LinhaStress>[] = [
    colTexto("indexador", "Indexador"),
    colNum("valor_hoje", "Valor hoje", fMoeda),
    colNum("valor_pos", "Valor pós-choque", fMoeda),
    colNum("queda", "Queda", fPct),
    colNum("duration_anos", "Duration (anos)", fDec),
  ]
  const colsClasse: Coluna<LinhaStress>[] = [
    colTexto("classe", "Classe"),
    colNum("valor_hoje", "Valor hoje", fMoeda),
    colNum("valor_pos", "Valor pós-choque", fMoeda),
    colNum("queda", "Queda", fQueda, s.ajudas.queda_classe),
    colNum("perda", "Perda", fMoeda),
    colNum("contribuicao", "Contribuição", fContribuicao, s.ajudas.contribuicao),
  ]
  const colsCenarios: Coluna<LinhaStress>[] = [
    colTexto("cenario", "Cenário"),
    colTexto("periodo", "Período"),
    colNum("valor_hoje", "Valor hoje", fMoeda),
    colNum("valor_pos", "Valor pós-choque", fMoeda),
    colNum("queda", "Queda", fQueda),
    colNum("perda", "Perda", fMoeda),
    colNum("recuperacao", "Recuperação", fRecuperacao, s.ajudas.recuperacao),
  ]

  return (
    <>
      <Avisos avisos={s.avisos} />

      <div role="note" aria-label={s.banner.rotulo} className="mt-3 rounded-r-md border-l-4 px-4 py-3"
           style={{ borderColor: corDoTom("negativo"), background: "var(--cartao)" }}>
        <div className="text-xs font-semibold uppercase tracking-wide" style={suave}>{s.banner.rotulo}</div>
        <p className="mt-1 text-sm leading-relaxed">
          {s.banner.partes.map((p, i) => {
            const estilo = p.tom ? { color: corDoTom(p.tom) } : undefined
            return p.forte ? <strong key={i} style={estilo}>{p.texto}</strong> : <span key={i} style={estilo}>{p.texto}</span>
          })}
        </p>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        {s.kpis.map((k, i) => (
          <KpiCard key={k.id} id={`stress-${k.id}`} titulo={k.titulo} valor={k.valor} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />
        ))}
      </div>

      <h4 className="mt-6 mb-2 text-base font-semibold">{s.titulo_grafico}</h4>
      <GraficoBarrasFaixa rotulo={s.titulo_grafico} dados={s.barras} formatarEixo={(v) => `${casasFixas(v, 0)}%`} />
      <p className="mt-1 text-xs" style={suave}>{s.titulo_eixo}</p>

      {s.notas_em_curso.map((n, i) => <div key={i} className="mt-2"><TextoSimples texto={n} /></div>)}

      {s.indexador && (
        <>
          <h4 className="mt-6 mb-2 text-base font-semibold">{s.indexador.titulo}</h4>
          <Tabela rotulo={s.indexador.titulo} colunas={colsIndexador} linhas={s.indexador.linhas} idLinha={(l) => l.indexador ?? ""} />
        </>
      )}

      {s.classes && (
        <>
          <h4 className="mt-6 mb-2 text-base font-semibold">{s.classes.titulo}</h4>
          <div className="mb-2" style={suave}><TextoSimples texto={s.classes.legenda} /></div>
          <Tabela rotulo={s.classes.titulo} colunas={colsClasse} linhas={s.classes.linhas} idLinha={(l) => l.classe ?? ""} />
        </>
      )}

      <details className="mt-6 rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
        <summary className="cursor-pointer text-sm font-semibold">{s.titulo_cenarios}</summary>
        <div className="mt-2">
          <Tabela rotulo={s.titulo_cenarios} colunas={colsCenarios} linhas={s.cenarios} idLinha={(l) => l.cenario ?? ""} />
        </div>
      </details>

      <details className="mt-3 rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
        <summary className="cursor-pointer text-sm font-semibold">{s.titulo_como}</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
          {s.como_calcula.map((c, i) => <li key={i}><TextoSimples texto={c} /></li>)}
        </ul>
      </details>

      <DetalhesTecnicos detalhes={s.detalhes} />
    </>
  )
}

/** Análise › Stress: crises passadas aplicadas à carteira de hoje (`core/investimentos_stress_tela.py`). */
export function AnaliseStress() {
  return (
    <Secao titulo={TITULO} subtitulo={SUBTITULO}>
      <CarregaDados buscar={buscarAnaliseStress}>
        {(s) => s.disponivel ? <Conteudo s={s} /> : (
          <>
            <Avisos avisos={s.avisos} />
            <p className="mt-3 text-sm" style={suave}>{s.texto}</p>
          </>
        )}
      </CarregaDados>
    </Secao>
  )
}
