import { useState, type ReactNode } from "react"
import { Cartao } from "@/kit/Cartao"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { GraficoRadar } from "@/kit/GraficoRadar"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { moeda } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { buscarDashboard } from "./api"
import { Correlacao } from "./Correlacao"
import { DependenciasMacro, Macro } from "./Macro"
import { ProgressoDivisao } from "./ProgressoDivisao"
import { valorKpi } from "./valorKpi"
import type { DashboardInvest, Evolucao } from "./tipos"

const suave = { color: "var(--texto-suave)" }

function AnaliseExpansivel({ titulo, children }: { titulo: string; children: ReactNode }) {
  const [carregada, setCarregada] = useState(false)
  return (
    <details className="rounded-xl border" style={{ borderColor: "var(--borda)" }}
             onToggle={e => { if (e.currentTarget.open) setCarregada(true) }}>
      <summary className="cursor-pointer rounded-xl px-4 py-3 font-semibold" style={{ background: "var(--cartao)" }}>
        {titulo}
      </summary>
      {carregada && <div className="px-4 pb-4">{children}</div>}
    </details>
  )
}

function EvolucaoGrafico({ evolucao }: { evolucao: Evolucao }) {
  if (evolucao.tipo === "snapshots") {
    const ultimo = evolucao.serie[evolucao.serie.length - 1]
    return (
      <>
        <GraficoLinha rotulo="Evolução patrimonial" dados={evolucao.serie.map((p) => ({ ...p }))} categoria="rotulo"
                      series={[{ chave: "mercado", nome: "Valor de Mercado" }, { chave: "investido", nome: "Valor Investido", pontos: true }]} />
        {ultimo?.proventos != null && (
          <p className="mt-1 text-xs" style={suave}>Proventos acumulados em {ultimo.rotulo}: {moeda(ultimo.proventos)}</p>
        )}
      </>
    )
  }
  if (evolucao.tipo === "fluxo") {
    return <GraficoLinha rotulo="Evolução patrimonial" dados={evolucao.serie.map((p) => ({ ...p }))} categoria="rotulo"
                         series={[{ chave: "valor", nome: "Patrimônio estimado" }]} />
  }
  return null
}

function Conteudo({ dash }: { dash: DashboardInvest }) {
  const { estado, evolucao, radar, acoes, distribuicao } = dash
  return (
    <>
      {/* Colunas pela largura do cartão, não da janela: com o menu lateral,
          quatro colunas a 1024 px cortavam patrimônios de seis dígitos. */}
      <div className="grid gap-3 [grid-template-columns:repeat(auto-fill,minmax(15rem,1fr))] min-[112.5rem]:[grid-template-columns:repeat(auto-fill,minmax(13rem,1fr))]">
        {dash.kpis.map((k, i) => (
          <KpiCard key={k.id} id={k.id} titulo={k.titulo} valor={valorKpi(k)} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />
        ))}
      </div>

      <div className="mt-6"><ProgressoDivisao /></div>

      <Secao titulo="🗂️ Visão Geral">
        <div className="grid gap-4 lg:grid-cols-2">
          <Cartao titulo="🌐 Estado da Carteira">
            {estado.aviso && (
              <p className="mb-2 rounded-md border px-3 py-2 text-sm" role="note"
                 style={{ borderColor: "var(--cor-alerta)", color: "var(--cor-alerta)" }}>{estado.aviso}</p>
            )}
            <ul className="space-y-2">
              {estado.itens.map((it, i) => (
                <li key={i} className="border-l-4 pl-3 text-sm" style={{ borderColor: corDoTom(it.tipo) }}>
                  <div className="text-xs font-semibold uppercase" style={{ color: corDoTom(it.tipo) }}>{it.titulo}</div>
                  <div>{it.texto}</div>
                </li>
              ))}
            </ul>
          </Cartao>
          <Cartao titulo="📐 Evolução Patrimonial">
            <EvolucaoGrafico evolucao={evolucao} />
            <p className="mt-2 text-xs" style={suave}>{evolucao.nota}</p>
          </Cartao>
        </div>
      </Secao>

      <Secao titulo="🎯 Análise de Risco">
        {/* Duas colunas só em telas bem largas: o radar precisa de largura
            para os rótulos dos eixos não saírem cortados. */}
        <div className="grid gap-4 xl:grid-cols-2">
          <Cartao titulo="🎯 Radar de Risco">
            <GraficoRadar rotulo="Radar de risco" eixos={radar.eixos} />
            <p className="mt-1 text-xs" style={suave}>{radar.legenda}</p>
          </Cartao>
          <Cartao titulo="✅ Ações Sugeridas">
            <ul className="space-y-2">
              {acoes.map((a, i) => (
                <li key={i} className="border-l-4 pl-3 text-sm" style={{ borderColor: corDoTom(a.tom) }}>
                  <div className="font-semibold">{a.tag} {a.titulo}</div>
                  <div style={suave}>{a.texto}</div>
                </li>
              ))}
            </ul>
          </Cartao>
        </div>
      </Secao>

      <Secao titulo="🟠 Distribuição do Portfólio" subtitulo="Por tipo de investimento. Valores de mercado atuais.">
        {distribuicao.length === 0 ? (
          <p style={suave}>Sem dados de alocação por classe.</p>
        ) : (
          <div className="grid gap-4 lg:grid-cols-2">
            <Cartao><GraficoPizza rotulo="Por tipo de investimento" dados={distribuicao} /></Cartao>
            <Cartao>
              <GraficoBarras rotulo="Valores de mercado por tipo" dados={distribuicao.map((d) => ({ ...d }))} categoria="nome"
                             series={[{ chave: "valor", nome: "Valor de mercado" }]} coresPorCategoria />
            </Cartao>
          </div>
        )}
      </Secao>

      <Macro />
      <div className="mt-4 space-y-3">
        <AnaliseExpansivel titulo="Dependências macro e ativos expostos">
          <DependenciasMacro />
        </AnaliseExpansivel>
        <AnaliseExpansivel titulo="Correlação entre ativos e relações entre os pares">
          <Correlacao />
        </AnaliseExpansivel>
      </div>

      <Avisos avisos={dash.avisos} />
    </>
  )
}

export function Dashboard() {
  return <CarregaDados buscar={buscarDashboard}>{(dash) => <Conteudo dash={dash} />}</CarregaDados>
}
