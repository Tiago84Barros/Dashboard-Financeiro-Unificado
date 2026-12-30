import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { KpiCard } from "@/kit/KpiCard"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { dataCompleta, decimal, mesAno, percentualDeFracao } from "@/lib/format"
import { useRota } from "@/lib/rota"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { SecaoRelatorioAnalista } from "@/kit/RelatorioAnalista"
import { buscarBuscaFii, buscarChatAtivoFii, buscarRelatorioFii, enviarChatAtivoFii, limparChatAtivoFii } from "./api"
import type { BuscaFii, ImoveisFii, LinhaImovel, PontoSerie } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

// Realce de cada KPI, o mesmo `_ACENTO_KPI_BUSCA` de views/fiis.py (só apresentação).
const ACENTO_KPI: Record<string, string> = {
  pvp: "#B084F6", dy: "#00C896", vpa: "#4A9EFF", cotistas: "#4A9EFF", vacancia: "#F6C90E",
}
const ACENTO_PADRAO = "#00C896"

const COLUNAS_IMOVEIS: Coluna<LinhaImovel>[] = [
  { chave: "imovel", rotulo: "Imóvel", valor: (l) => l.imovel },
  { chave: "area", rotulo: "Área (m²)", valor: (l) => l.area, alinhar: "dir" },
  { chave: "vacancia", rotulo: "Vacância", valor: (l) => l.vacancia, alinhar: "dir" },
  { chave: "cidade", rotulo: "Cidade", valor: (l) => l.cidade },
  { chave: "uf", rotulo: "UF", valor: (l) => l.uf },
  { chave: "regiao", rotulo: "Região", valor: (l) => l.regiao },
  { chave: "segmento", rotulo: "Segmento", valor: (l) => l.segmento },
  { chave: "receita", rotulo: "% Receita", valor: (l) => l.receita, alinhar: "dir" },
  { chave: "fonte", rotulo: "Fonte", valor: (l) => l.fonte },
]

const inteiro = (v: number | null) => (v === null ? "—" : String(Math.round(v)))
const pontos = (s: PontoSerie[], rotular: (iso: string) => string) => s.map((p) => ({ data: rotular(p.data), valor: p.valor }))

function Subtitulo({ children }: { children: string }) {
  return <h4 className="border-b pb-1 font-semibold" style={borda}>{children}</h4>
}

function Legenda({ children }: { children: string }) {
  return <p className="text-xs" style={suave}>{children}</p>
}

function Historico({ d }: { d: BuscaFii }) {
  const h = d.historico
  if (!h) return null
  return (
    <section aria-label="Histórico fundamentalista" className="space-y-2">
      <Subtitulo>📈 Histórico fundamentalista</Subtitulo>
      {h.vazio ? <p style={suave}>{h.vazio}</p> : (
        <div className="grid gap-4 lg:grid-cols-2">
          <div>
            <Legenda>{d.rotulos.pvp}</Legenda>
            {h.pvp_indisponivel ? <p className="text-xs" style={suave}>{h.pvp_indisponivel}</p> : (
              <GraficoLinha rotulo={d.rotulos.pvp} dados={pontos(h.pvp, mesAno)} categoria="data"
                            series={[{ chave: "valor", nome: "P/VP" }]} formatar={decimal} formatarEixo={decimal} altura={240} />
            )}
          </div>
          <div>
            <Legenda>{d.rotulos.vpa}</Legenda>
            <GraficoLinha rotulo={d.rotulos.vpa} dados={pontos(h.vpa, mesAno)} categoria="data"
                          series={[{ chave: "valor", nome: "VPA" }]} altura={240} />
          </div>
        </div>
      )}
      {d.proventos.length > 0 && (
        <div>
          <Legenda>{d.rotulos.proventos}</Legenda>
          <GraficoBarras rotulo={d.rotulos.proventos} dados={pontos(d.proventos, dataCompleta)} categoria="data"
                         series={[{ chave: "valor", nome: "Provento" }]} altura={240} />
        </div>
      )}
    </section>
  )
}

function Composicao({ d }: { d: BuscaFii }) {
  if (d.composicao.length === 0) return null
  return (
    <section aria-label="Composição de ativos" className="space-y-2">
      <Subtitulo>🧩 Composição de ativos</Subtitulo>
      <Legenda>{d.rotulos.composicao}</Legenda>
      <GraficoBarras rotulo={d.rotulos.composicao} dados={d.composicao} categoria="classe"
                     series={[{ chave: "valor", nome: "Composição" }]} horizontal
                     formatar={(v) => percentualDeFracao(v)} formatarEixo={(v) => percentualDeFracao(v, 0)} altura={220} />
    </section>
  )
}

function Imoveis({ im, rotuloRegiao }: { im: ImoveisFii; rotuloRegiao: string }) {
  return (
    <section aria-label="Imóveis do fundo" className="space-y-2">
      <Subtitulo>🏢 Imóveis do fundo</Subtitulo>
      {!im.detem ? (
        <p role="note" className="rounded-md border px-3 py-2 text-sm" style={{ borderColor: "var(--cor-info)" }}>{im.texto}</p>
      ) : (
        <>
          {im.resumo && (
            <div className="grid gap-3 sm:grid-cols-3">
              <KpiCard id="imoveis-n" titulo="Nº de imóveis" valor={String(im.resumo.n)} detalhe="" tom="texto" cor="#00C896" />
              <KpiCard id="imoveis-regioes" titulo="Regiões" valor={String(im.resumo.regioes)} detalhe="" tom="texto" cor="#B084F6" />
              <KpiCard id="imoveis-area" titulo="Área total (m²)" valor={im.resumo.area} detalhe="" tom="texto" cor="#4A9EFF" />
            </div>
          )}
          {im.linhas.length > 0 && (
            <Tabela rotulo="Imóveis do fundo" colunas={COLUNAS_IMOVEIS} linhas={im.linhas}
                    idLinha={(l) => String(l.id)} alturaMax={420} />
          )}
          {im.por_regiao.length > 0 && (
            <div>
              <Legenda>{rotuloRegiao}</Legenda>
              <GraficoBarras rotulo={rotuloRegiao} dados={im.por_regiao} categoria="regiao"
                             series={[{ chave: "n", nome: "Imóveis" }]} formatar={inteiro} formatarEixo={(v) => inteiro(v)} altura={220} />
            </div>
          )}
        </>
      )}
    </section>
  )
}

function Painel({ d, ticker }: { d: BuscaFii; ticker: string }) {
  const selecionado = ticker !== "" && ticker === d.ticker
  const { mudarParams } = useRota()
  return (
    <div className="space-y-5">
      <p className="text-xs" style={suave}>{d.legenda}</p>
      {d.opcoes.length > 0 && (
        <label className="flex max-w-xl flex-col gap-1 text-xs" style={suave}>
          FII
          <select value={selecionado ? ticker : ""} onChange={(e) => mudarParams({ ticker: e.target.value })}
                  className="rounded-md border px-2 py-1.5 text-sm"
                  style={{ ...borda, background: "var(--cartao)", color: "var(--texto)" }}>
            <option value="">Selecione um FII</option>
            {d.opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
          </select>
        </label>
      )}
      <Avisos avisos={d.avisos} />
      {d.vazio && <p style={suave}>{d.vazio}</p>}
      {selecionado && !d.vazio && (
        <>
          <header>
            <h3 className="text-lg font-semibold">{d.cabecalho}</h3>
            {d.tags && <p className="text-xs" style={suave}>{d.tags}</p>}
          </header>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {d.kpis.map((k, i) => (
              <KpiCard key={k.id} id={k.id} titulo={k.rotulo} valor={k.valor} detalhe={k.sub ?? ""} tom="texto"
                       cor={ACENTO_KPI[k.id] ?? ACENTO_PADRAO} atrasoMs={i * 30} />
            ))}
          </div>
          <Historico d={d} />
          <Composicao d={d} />
          {d.imoveis && <Imoveis im={d.imoveis} rotuloRegiao={d.rotulos.por_regiao} />}
          <SecaoRelatorioAnalista buscar={() => buscarRelatorioFii(ticker)} chave={`relatorio-fii-${ticker}`} />
          <ChatAtivo ticker={ticker} />
        </>
      )}
      {selecionado && <DetalhesTecnicos detalhes={d.detalhes} />}
    </div>
  )
}

/** O chat do FII fecha a Busca, como no Streamlit; uma conversa por fundo. */
function ChatAtivo({ ticker }: { ticker: string }) {
  return (
    <CarregaDados discreto buscar={() => buscarChatAtivoFii(ticker)} chave={`chat-ativo-fii-${ticker}`}>
      {(info) => (
        <Chat
          info={info}
          rotulo={`Chat sobre ${ticker}`}
          enviar={(pergunta) => enviarChatAtivoFii(ticker, pergunta)}
          limpar={() => limparChatAtivoFii(ticker)}
        />
      )}
    </CarregaDados>
  )
}

/** Aba 🔎 Busca de ativo (etapa 7b): o FII escolhido fica na URL (`?ticker=`); só leitura. */
export function BuscaAtivoFii() {
  const { params } = useRota()
  const ticker = (params.get("ticker") ?? "").trim().toUpperCase()
  return (
    <div className="space-y-4">
      <CarregaDados buscar={() => buscarBuscaFii(ticker)} chave={ticker}>
        {(d) => <Painel d={d} ticker={ticker} />}
      </CarregaDados>
    </div>
  )
}

