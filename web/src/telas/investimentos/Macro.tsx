import { useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { Cartao } from "@/kit/Cartao"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoBarrasFaixa } from "@/kit/GraficoBarrasFaixa"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { casasFixas } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { buscarDependencias, buscarMacro } from "./api"
import { valorKpi } from "./valorKpi"
import type { AtivosMacro, DependenciasInvest, LinhaAtivoMacro, MacroInvest } from "./tipos"

const suave = { color: "var(--texto-suave)" }

function Caixa({ tom, rotulo, texto }: { tom: "info" | "alerta"; rotulo: string; texto: string }) {
  return (
    <div role="note" aria-label={rotulo} className="mb-3 rounded-md border-l-4 px-3 py-2"
         style={{ borderColor: corDoTom(tom), background: "var(--cartao)" }}>
      <TextoSimples texto={texto} />
    </div>
  )
}

function CenarioMacro({ m }: { m: MacroInvest }) {
  return (
    <Secao titulo={m.titulo} subtitulo={m.subtitulo}>
      <div className="grid gap-3 [grid-template-columns:repeat(auto-fill,minmax(11rem,1fr))]">
        {m.kpis.map((k, i) => (
          <KpiCard key={k.id} id={k.id} titulo={k.titulo} valor={valorKpi(k, "indisponível")} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />
        ))}
      </div>
      <details className="mt-2 text-xs" style={suave}>
        <summary className="cursor-pointer">Detalhe técnico</summary>
        <p className="mt-1">{m.fontes}</p>
      </details>
      <Avisos avisos={m.avisos} />
    </Secao>
  )
}

function Dependencias({ d }: { d: DependenciasInvest }) {
  if (d.vazio) {
    return (
      <Secao titulo={d.titulo} subtitulo={d.subtitulo}>
        <p className="text-sm" style={suave}>{d.vazio}</p>
      </Secao>
    )
  }
  return (
    <Secao titulo={d.titulo} subtitulo={d.subtitulo}>
      {d.explicacao && <Caixa tom="info" rotulo="Como ler as barras" texto={d.explicacao} />}
      {d.alerta && <Caixa tom="alerta" rotulo="Alerta de concentração" texto={d.alerta} />}
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2"><Cartao>
          <GraficoBarrasFaixa rotulo="Dependências macro por fator" dominio={[0, 128]} marcas={[0, 25, 50, 75, 100]}
                              dica={d.dica_grafico}
                              dados={d.fatores.map((f) => ({ nome: f.fator, valor: f.exposicao, tom: f.tom, texto: f.texto }))} />
        </Cartao></div>
        <Cartao titulo="Leitura por fator">
          <ul aria-label="Leitura por fator" className="text-sm">
            {d.leitura.map((f) => (
              <li key={f.fator} className="flex justify-between gap-3 border-b py-1.5" style={{ borderColor: "var(--borda)" }}>
                <span style={suave}>{f.fator}</span>
                <span className="whitespace-nowrap font-bold" style={{ color: corDoTom(f.tom) }}>{f.texto}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs" style={suave}>
            {d.legenda_faixas.map((l, i) => (
              <span key={l.rotulo}>
                {i > 0 && " · "}
                <span aria-hidden="true" style={{ color: corDoTom(l.tom) }}>■</span> <span>{l.rotulo}</span>
              </span>
            ))}
          </p>
        </Cartao>
      </div>
      {d.como_calcula && <p className="mt-2 text-xs" style={suave}>{d.como_calcula}</p>}
      {d.ativos && <AtivosExpostos a={d.ativos} />}
      <Avisos avisos={d.avisos} />
    </Secao>
  )
}

type LinhaComId = LinhaAtivoMacro & { id: string }

function AtivosExpostos({ a }: { a: AtivosMacro }) {
  const [fator, setFator] = useState(a.fator_padrao)
  const dados = a.por_fator[fator] ?? a.por_fator[a.fator_padrao]
  const linhas: LinhaComId[] = dados.linhas.map((l, i) => ({ ...l, id: String(i) }))
  const colunas: Coluna<LinhaComId>[] = [
    { chave: "ativo", rotulo: "Ativo", valor: (l) => l.ativo },
    { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
    { chave: "classe", rotulo: "Classe", valor: (l) => l.classe },
    { chave: "peso", rotulo: "Peso na carteira", valor: (l) => l.peso, ajuda: a.ajuda.peso,
      formatar: (v) => `${casasFixas(v as number, 2)}%` },
    { chave: "sensibilidade", rotulo: "Sensib. classe", valor: (l) => l.sensibilidade, ajuda: a.ajuda.sensibilidade,
      formatar: (v) => `${casasFixas(v as number, 0)}/100` },
    { chave: "contribuicao", rotulo: "Contribuição (p.p.)", valor: (l) => l.contribuicao, ajuda: a.ajuda.contribuicao,
      formatar: (v) => `${casasFixas(v as number, 2)} p.p.` },
  ]
  return (
    <div className="mt-8">
      <h3 className="text-lg font-semibold">{a.titulo}</h3>
      <p className="mb-3 text-sm" style={suave}>{a.subtitulo}</p>
      <label className="mb-3 flex max-w-sm flex-col gap-1 text-sm">
        <span>Fator macro</span>
        <select value={fator} onChange={(e) => setFator(e.target.value)} className="rounded-md border px-2 py-1.5"
                style={{ borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }}>
          {a.fatores.map((f) => <option key={f} value={f}>{f}</option>)}
        </select>
      </label>
      <Caixa tom="info" rotulo="Como ler os números" texto={dados.explicacao} />
      <div className="grid gap-4 xl:grid-cols-2">
        <Cartao>
          <GraficoBarrasFaixa rotulo={`Contribuição dos ativos: ${fator}`} larguraCategoria={190}
                              dados={dados.linhas.map((l) => ({ nome: l.rotulo, valor: l.contribuicao, tom: l.tom,
                                                                 texto: `${casasFixas(l.contribuicao, 2)} p.p.` }))} />
        </Cartao>
        <Cartao>
          <Tabela rotulo="Ativos expostos ao fator" colunas={colunas} linhas={linhas} idLinha={(l) => l.id} alturaMax={420} />
        </Cartao>
      </div>
      <p className="mt-2 text-xs" style={suave}>{a.nota}</p>
    </div>
  )
}

/** Seções macro da aba Dashboard: cenário (indicadores) e dependências macro da carteira. */
export function Macro({ mostrarDependencias = true }: { mostrarDependencias?: boolean }) {
  return (
    <>
      <CarregaDados buscar={buscarMacro}>{(m) => <CenarioMacro m={m} />}</CarregaDados>
      {mostrarDependencias && (
        <CarregaDados buscar={buscarDependencias}>{(d) => <Dependencias d={d} />}</CarregaDados>
      )}
    </>
  )
}
