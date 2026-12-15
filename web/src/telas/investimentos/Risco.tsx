import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { TextoSimples } from "@/kit/TextoSimples"
import { dataCompleta, percentualDeFracao } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { buscarRisco } from "./api"
import type { RiscoDisponivel } from "./tipos"

const suave = { color: "var(--texto-suave)" }

/** "Detalhe técnico" dos blocos de risco e atribuição: no Streamlit vai para o registro; aqui fica recolhido. */
export function DetalhesTecnicos({ detalhes }: { detalhes: string[] }) {
  if (detalhes.length === 0) return null
  return (
    <details className="mt-3 text-xs" style={suave}>
      <summary className="cursor-pointer">Detalhe técnico</summary>
      <div className="mt-1 space-y-1 [&_div]:text-xs">
        {detalhes.map((d, i) => <TextoSimples key={i} texto={d} />)}
      </div>
    </details>
  )
}

function Conteudo({ r }: { r: RiscoDisponivel }) {
  // A data vira DD/MM/AAAA para o eixo e a dica (no Streamlit, o hover é %d/%m/%Y).
  const dados = r.serie.map((p) => ({ ...p, data: dataCompleta(p.data) }))
  return (
    <>
      <Avisos avisos={r.avisos} />
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {r.cartoes.map((c, i) => (
          <KpiCard key={c.id} id={`risco-${c.id}`} titulo={c.titulo} valor={c.valor} detalhe={c.detalhe} tom={c.tom} atrasoMs={i * 40} />
        ))}
      </div>
      <div role="note" aria-label="Alerta de queda" data-tom={r.alerta.tom} className="mt-2 rounded-r-md border-l-4 px-3 py-2 text-sm"
           style={{ borderColor: corDoTom(r.alerta.tom), background: "var(--cartao)" }}>
        {r.alerta.texto}
      </div>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-semibold">📖 Como ler estes números, com os valores da sua carteira</summary>
        <div className="mt-2 space-y-3">
          {/* A legenda dos cartões mora aqui, recolhida com as explicações. */}
          <p className="text-xs" style={suave}>{r.legenda}</p>
          {r.explicacoes.map((e) => (
            <div key={e.titulo}>
              <h4 className="font-semibold">{e.titulo}</h4>
              <TextoSimples texto={e.texto} />
            </div>
          ))}
        </div>
      </details>
      {dados.length > 0 && (
        <div className="mt-3">
          <GraficoLinha rotulo="TWR acumulado e queda desde o pico" dados={dados} categoria="data"
                        series={[{ chave: "twr", nome: "TWR acumulado" },
                                 { chave: "queda", nome: "Queda desde o pico", area: true, cor: "var(--cor-negativo)" }]}
                        formatar={(v) => percentualDeFracao(v, 2)} formatarEixo={(v) => percentualDeFracao(v, 0)} altura={260} />
        </div>
      )}
      <DetalhesTecnicos detalhes={r.detalhes} />
    </>
  )
}

/** Risco da carteira (fim da aba Histórico): números e textos prontos da API; aqui só o desenho. */
export function Risco() {
  return (
    <Secao titulo="Risco da carteira">
      <CarregaDados buscar={buscarRisco}>
        {(r) => r.disponivel ? <Conteudo r={r} /> : (
          <>
            <Avisos avisos={r.avisos} />
            <p className="mt-3 text-sm" style={suave}>{r.texto}</p>
          </>
        )}
      </CarregaDados>
    </Secao>
  )
}
