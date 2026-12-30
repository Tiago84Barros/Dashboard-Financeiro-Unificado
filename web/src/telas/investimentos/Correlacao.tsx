import { Avisos } from "@/kit/Avisos"
import { Abas } from "@/kit/Abas"
import { CarregaDados } from "@/kit/CarregaDados"
import { KpiCard } from "@/kit/KpiCard"
import { MapaCalor } from "@/kit/MapaCalor"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { casasFixas } from "@/lib/format"
import { buscarCorrelacao } from "./api"
import type { CorrelacaoDados, ParCorrelacao } from "./tipos"

const suave = { color: "var(--texto-suave)" }

function Detalhe({ texto }: { texto: string }) {
  return (
    <details className="mt-2 text-xs" style={suave}>
      <summary className="cursor-pointer">Detalhe técnico</summary>
      <p className="mt-1">{texto}</p>
    </details>
  )
}

function colunas(ajuda: string): Coluna<ParCorrelacao>[] {
  return [
    { chave: "par", rotulo: "Par", valor: (l) => l.par },
    { chave: "correlacao", rotulo: "Correlação", valor: (l) => l.correlacao, alinhar: "dir",
      formatar: (v) => casasFixas(v as number, 2) },
    { chave: "observacoes", rotulo: "Observações", valor: (l) => l.observacoes, alinhar: "dir",
      formatar: (v) => (v === null ? "N/D" : casasFixas(v as number, 0)) },
    { chave: "intervalo", rotulo: "Intervalo 95%", valor: (l) => l.intervalo, ajuda },
    { chave: "leitura", rotulo: "Leitura", valor: (l) => l.leitura },
  ]
}

function Conteudo({ c }: { c: CorrelacaoDados }) {
  if (c.vazio || !c.matriz) {
    return (
      <Secao titulo={`${c.icone} ${c.titulo}`} subtitulo={c.subtitulo}>
        {c.vazio && <p role="status" className="text-sm" style={suave}>{c.vazio}</p>}
        {c.indisponivel && <p className="mt-2 text-xs" style={suave}>{c.indisponivel}</p>}
      </Secao>
    )
  }
  const cols = colunas(c.ajuda_intervalo)
  return (
    <Secao titulo={`${c.icone} ${c.titulo}`} subtitulo={c.subtitulo}>
      <div className="grid gap-3 [grid-template-columns:repeat(auto-fill,minmax(13rem,1fr))]">
        {c.kpis.map((k, i) => (
          <KpiCard key={k.id} id={`correlacao-${k.id}`} titulo={k.titulo}
                   valor={k.valor === null ? "—" : casasFixas(k.valor, 2)} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />
        ))}
      </div>
      {c.detalhe_ic && <Detalhe texto={c.detalhe_ic} />}
      <div className="mt-4">
        <MapaCalor rotulo="Mapa de correlação entre ativos" ativos={c.matriz.ativos} valores={c.matriz.valores}
                   escalas={c.escala} formatar={(v) => casasFixas(v, 2)} />
      </div>
      {c.grupos.length > 0 && (
        <div className="mt-6">
          <h3 className="mb-2 font-bold">{c.relacoes}</h3>
          <Abas rotulo={c.relacoes} nome="pares"
                abas={c.grupos.map((g) => ({
                  id: g.id, rotulo: g.rotulo,
                  conteudo: <Tabela rotulo={`Pares ${g.rotulo.toLowerCase()}`} colunas={cols} linhas={g.pares} idLinha={(l) => l.par} />,
                }))} />
          <p className="mt-2 text-xs" style={suave}>{c.legenda_intervalo}</p>
        </div>
      )}
      {c.legenda_janela && <p className="mt-3 text-xs" style={suave}>{c.legenda_janela}</p>}
      {c.metodologia && <Detalhe texto={c.metodologia} />}
      <Avisos avisos={c.avisos.filter(aviso => !aviso.startsWith("Fora da matriz de correlação:"))} />
    </Secao>
  )
}

/** Seção "Correlação entre ativos" da aba Dashboard: cartões, mapa de calor e pares. */
export function Correlacao() {
  return <CarregaDados discreto buscar={buscarCorrelacao}>{(c) => <Conteudo c={c} />}</CarregaDados>
}
