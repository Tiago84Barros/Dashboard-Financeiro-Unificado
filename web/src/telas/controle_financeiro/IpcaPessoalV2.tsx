import { useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { TextoSimples } from "@/kit/TextoSimples"
import { mesAno, percentualDeFracao, pontosPercentuais } from "@/lib/format"
import { buscarIpcaPessoalV2 } from "./api"
import { CriarCestaIpca } from "./CriarCestaIpca"
import { RetrospectivaIpca } from "./RetrospectivaIpca"
import type { IpcaPessoalV2 as Dados } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const

function Mensagem({ m }: { m: NonNullable<Dados["mensagem"]> }) {
  const alerta = m.tom === "alerta" || m.tom === "negativo"
  return (
    <p role={alerta ? "alert" : "status"} className="mt-4 rounded-md border px-3 py-2 text-sm"
       style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>{m.texto}</p>
  )
}

function Resultado({ d, k }: { d: Dados; k: NonNullable<Dados["kpis"]> }) {
  const dados = d.serie.map((p) => ({ mes: mesAno(p.competencia), pessoal: p.pessoal, oficial: p.oficial }))
  // O acumulado começa no início da vigência da cesta (primeiro mês da janela), não no mês-base.
  const desde = d.janela ? `Acumulado desde ${mesAno(d.janela.inicio)}` : "Acumulado desde o início da vigência"
  return (
    <>
      <div role="group" aria-label="Indicadores do IPCA" className="mt-4 grid gap-4 sm:grid-cols-3">
        <KpiCard id="ipca-pessoal" titulo="IPCA Pessoal (acumulado)" valor={percentualDeFracao(k.pessoal.valor, 2)}
                 detalhe={desde} tom={k.pessoal.tom} />
        <KpiCard id="ipca-oficial" titulo="IPCA Oficial (acumulado)" valor={percentualDeFracao(k.oficial.valor, 2)}
                 detalhe="Mesmos meses da cesta" tom={k.oficial.tom} />
        <KpiCard id="ipca-diferenca" titulo="Diferença" valor={pontosPercentuais(k.diferenca.valor)}
                 detalhe="Pessoal menos oficial" tom={k.diferenca.tom} />
      </div>
      {d.janela && <p className="mt-2 text-xs" style={mudo}>Janela: {mesAno(d.janela.inicio)} a {mesAno(d.janela.fim)}.</p>}
      <Secao titulo="Série mensal" subtitulo="Acumulado desde o início da vigência da cesta: sua cesta contra o IPCA oficial.">
        <GraficoLinha rotulo="Acumulado do IPCA Pessoal e do IPCA oficial" dados={dados} categoria="mes"
                      series={[{ chave: "pessoal", nome: "Sua cesta" }, { chave: "oficial", nome: "IPCA oficial" }]}
                      formatar={(v) => percentualDeFracao(v, 2)} formatarEixo={(v) => percentualDeFracao(v, 1)} />
      </Secao>
    </>
  )
}

function Corpo({ d }: { d: Dados }) {
  return (
    <>
      <p className="mb-3 flex flex-wrap items-center gap-2 text-sm"><SeloFonte rotulo={d.meta.fonte_rotulo} tom={d.meta.fonte_tom} /></p>
      {d.aviso_beta && (
        <div role="note" className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
          <TextoSimples texto={d.aviso_beta} />
        </div>
      )}
      {d.mensagem && <Mensagem m={d.mensagem} />}
      {d.kpis && <Resultado d={d} k={d.kpis} />}
      <details className="mt-6 text-sm">
        <summary className="cursor-pointer font-medium">Limitações e metodologia completa</summary>
        <div className="mt-2"><TextoSimples texto={d.explicacao} /></div>
      </details>
      <details className="mt-3 text-sm">
        <summary className="cursor-pointer font-medium">Pré-registro da validação de identidade</summary>
        <pre tabIndex={0} aria-label="Pré-registro da validação de identidade (JSON)"
             className="mt-2 overflow-x-auto rounded-md border p-3 text-xs" style={{ borderColor: "var(--borda)" }}>
          {JSON.stringify(d.preregistro, null, 2)}
        </pre>
      </details>
      <Avisos avisos={d.avisos} />
    </>
  )
}

/** Aba Inflação pessoal: a cesta mais recente contra o IPCA oficial, e o formulário de uma cesta nova. */
export function IpcaPessoalV2() {
  // Cesta gravada: a leitura busca de novo (o formulário fica fora dela, para o recado não sumir).
  const [versao, setVersao] = useState(0)
  return (
    <>
      <header className="mb-3">
        <h2 className="text-lg font-semibold">Inflação pessoal</h2>
        <p className="text-xs" style={mudo}>A inflação da sua cesta declarada de subitens, medida pelo método Laspeyres puro com variações oficiais do IBGE.</p>
      </header>
      <CarregaDados chave={String(versao)} buscar={buscarIpcaPessoalV2}>{(d) => <Corpo d={d} />}</CarregaDados>
      <RetrospectivaIpca />
      <CriarCestaIpca aoGravar={() => setVersao((v) => v + 1)} />
    </>
  )
}
