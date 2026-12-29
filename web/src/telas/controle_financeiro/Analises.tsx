import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { Cartao } from "@/kit/Cartao"
import { FiltroSelecao } from "@/kit/Filtros"
import { GraficoBarras } from "@/kit/GraficoBarras"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { KpiCard } from "@/kit/KpiCard"
import { Recolhivel } from "@/kit/Recolhivel"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { Tabela, type Coluna, type Valor } from "@/kit/Tabela"
import { moeda, percentual, percentualDeFracao } from "@/lib/format"
import { useRota } from "@/lib/rota"
import { buscarAnalises, buscarChatPessoal, enviarChatPessoal, limparChatPessoal } from "./api"
import type { Analises as Dados, Serie12Meses } from "./tipos"

const mudo = { color: "var(--texto-suave)" } as const

const celulaMoeda = (v: Valor): string => moeda(typeof v === "number" ? v : null)
const celulaPct = (v: Valor): string => percentual(typeof v === "number" ? v : null)

/** Ano na URL: só inteiro na faixa que a API aceita; qualquer outra coisa cai no padrão da API. */
function lerAno(bruto: string | null): number | undefined {
  if (bruto === null || !/^\d{4}$/.test(bruto)) return undefined
  const n = Number(bruto)
  return n >= 2000 && n <= 2100 ? n : undefined
}

/** Anos do seletor: os da API mais o consultado (a API aceita ano fora da lista), do mais novo ao mais antigo. */
const opcoesAno = (disponiveis: number[], atual: number) =>
  [...new Set([...disponiveis, atual])].sort((a, b) => b - a).map((a) => ({ valor: String(a), rotulo: String(a) }))

function SeletorAno({ nome, rotulo, disponiveis, atual }: { nome: string; rotulo: string; disponiveis: number[]; atual: number }) {
  return (
    <div className="mb-3">
      <FiltroSelecao nome={nome} rotulo={rotulo} opcoes={opcoesAno(disponiveis, atual)} padrao={String(atual)} />
    </div>
  )
}

type Item = Dados["categorias_ano"]["itens"][number]
type AnoComp = Dados["comparativo"]["anos"][number]
type MesCartao = Dados["cartao"]["meses"][number]
type AnoPat = Dados["patrimonio"][number]
type Mes12 = Serie12Meses["meses"][number]

const linhaMedia = (media: number | null) =>
  media == null ? undefined : { valor: media, rotulo: `Média: ${moeda(media)}` }

function CategoriasAno({ cat }: { cat: Dados["categorias_ano"] }) {
  if (cat.itens.length === 0) {
    return (
      <p style={mudo}>
        {cat.indisponivel
          ? `Não foi possível confirmar as despesas de ${cat.ano}: a fonte está indisponível (veja os avisos).`
          : `Sem despesas registradas em ${cat.ano}.`}
      </p>
    )
  }
  const colunas: Coluna<Item>[] = [
    { chave: "nome", rotulo: "Categoria", valor: (c) => c.nome },
    { chave: "gasto", rotulo: "Gasto (R$)", valor: (c) => c.gasto, formatar: celulaMoeda },
    { chave: "pct_total", rotulo: "% do total", valor: (c) => c.pct_total, formatar: celulaPct },
  ]
  return (
    <div className="grid gap-4">
      <div className="grid gap-4 md:grid-cols-2">
        <GraficoPizza rotulo="Distribuição de despesas por categoria" dados={cat.grafico.map((c) => ({ nome: c.nome, valor: c.gasto }))} />
        <GraficoBarras rotulo="Despesas por categoria (anual)" dados={cat.grafico} categoria="nome"
                       series={[{ chave: "gasto", nome: "Gasto" }]} coresPorCategoria />
      </div>
      <Recolhivel>
        <Tabela rotulo="Despesas por categoria no ano" colunas={colunas} linhas={cat.itens} idLinha={(c) => c.nome} />
      </Recolhivel>
    </div>
  )
}

function Comparativo({ comparativo }: { comparativo: Dados["comparativo"] }) {
  if (comparativo.aviso !== null) return <p style={mudo}>{comparativo.aviso}</p>
  const colunas: Coluna<AnoComp>[] = [
    { chave: "ano", rotulo: "Ano", valor: (a) => String(a.ano) },
    { chave: "receitas", rotulo: "Receitas", valor: (a) => a.receitas, formatar: celulaMoeda },
    { chave: "despesas", rotulo: "Despesas", valor: (a) => a.despesas, formatar: celulaMoeda },
    { chave: "investimentos", rotulo: "Investimentos", valor: (a) => a.investimentos, formatar: celulaMoeda },
  ]
  return (
    <div className="grid gap-4">
      <GraficoBarras larguraEixo={76} rotulo="Comparativo ano a ano" dados={comparativo.anos.map((a) => ({ ...a, ano: String(a.ano) }))} categoria="ano"
                     series={[{ chave: "receitas", nome: "Receitas", cor: "var(--cor-positivo)" },
                              { chave: "despesas", nome: "Despesas", cor: "var(--cor-negativo)" },
                              { chave: "investimentos", nome: "Investimentos", cor: "var(--cor-info)" }]} />
      <Recolhivel>
        <Tabela rotulo="Comparativo ano a ano" colunas={colunas} linhas={comparativo.anos} idLinha={(a) => String(a.ano)} />
      </Recolhivel>
    </div>
  )
}

function CartaoMensal({ cartao }: { cartao: Dados["cartao"] }) {
  if (cartao.meses.length === 0) {
    return (
      <p style={mudo}>
        {cartao.indisponivel
          ? `Não foi possível confirmar os lançamentos de cartão de ${cartao.ano}: a fonte está indisponível (veja os avisos).`
          : `Sem lançamentos de 'Pagamento de Cartão' para ${cartao.ano}.`}
      </p>
    )
  }
  const colunas: Coluna<MesCartao>[] = [
    { chave: "rotulo", rotulo: "Mês", valor: (m) => m.rotulo },
    { chave: "total", rotulo: "Total (R$)", valor: (m) => m.total, formatar: celulaMoeda },
  ]
  return (
    <div className="grid gap-4">
      <GraficoBarras larguraEixo={76} rotulo="Gastos com pagamento de cartão (mensal)" dados={cartao.meses.map((m) => ({ ...m }))} categoria="rotulo"
                     series={[{ chave: "total", nome: "Total relacionado a cartão", cor: "var(--cor-gasto-cartao)" }]}
                     referencia={linhaMedia(cartao.media)} />
      <Recolhivel>
        <Tabela rotulo="Pagamento de cartão por mês" colunas={colunas} linhas={cartao.meses} idLinha={(m) => String(m.mes)} />
      </Recolhivel>
    </div>
  )
}

/** O kit não combina barras e linha no mesmo gráfico: o investido do ano e o acumulado vão em dois gráficos simples. */
function Patrimonio({ patrimonio, aviso }: { patrimonio: Dados["patrimonio"]; aviso: string | null }) {
  if (patrimonio.length === 0) return <p style={mudo}>{aviso ?? "Sem dados históricos disponíveis."}</p>
  const dados = patrimonio.map((p) => ({ ...p, ano: String(p.ano) }))
  const colunas: Coluna<AnoPat>[] = [
    { chave: "ano", rotulo: "Ano", valor: (p) => String(p.ano) },
    { chave: "investido", rotulo: "Investido no ano (R$)", valor: (p) => p.investido, formatar: celulaMoeda },
    { chave: "acumulado", rotulo: "Acumulado investido (R$)", valor: (p) => p.acumulado, formatar: celulaMoeda },
  ]
  return (
    <div className="grid gap-4">
      <div className="grid gap-4 md:grid-cols-2">
        <GraficoBarras larguraEixo={76} rotulo="Investido por ano" dados={dados} categoria="ano"
                       series={[{ chave: "investido", nome: "Investido no ano", cor: "var(--cor-info)" }]} />
        <GraficoLinha larguraEixo={76} rotulo="Acumulado investido" dados={dados} categoria="ano"
                      series={[{ chave: "acumulado", nome: "Acumulado investido", cor: "var(--cor-positivo)" }]} />
      </div>
      <Recolhivel>
        <Tabela rotulo="Evolução do patrimônio investido" colunas={colunas} linhas={patrimonio} idLinha={(p) => String(p.ano)} />
      </Recolhivel>
    </div>
  )
}

interface PropsSerie12 {
  serie: Serie12Meses
  /** Nome do gráfico (o mesmo do título da seção). */
  rotulo: string
  nomeSerie: string
  cor: string
  tabela: string
  coluna: string
  /** O que falta quando não há mês: "despesas", "receitas" (no feminino: a frase diz "registradas"). */
  dado: string
}

/** Barras dos últimos 12 meses com a linha da média dos meses mostrados. */
function Serie12({ serie, rotulo, nomeSerie, cor, tabela, coluna, dado }: PropsSerie12) {
  if (serie.meses.length === 0) {
    return (
      <p style={mudo}>
        {serie.indisponivel
          ? `Não foi possível confirmar as ${dado} dos últimos 12 meses: a fonte está indisponível (veja os avisos).`
          : `Sem ${dado} registradas nos últimos 12 meses.`}
      </p>
    )
  }
  const colunas: Coluna<Mes12>[] = [
    { chave: "rotulo", rotulo: "Mês", valor: (m) => m.rotulo },
    { chave: "valor", rotulo: coluna, valor: (m) => m.valor, formatar: celulaMoeda },
  ]
  return (
    <div className="grid gap-2">
      <GraficoBarras larguraEixo={76} rotulo={rotulo} dados={serie.meses.map((m) => ({ ...m }))} categoria="rotulo"
                     series={[{ chave: "valor", nome: nomeSerie, cor }]}
                     referencia={linhaMedia(serie.media)} />
      <p className="text-sm" style={mudo}>{serie.descricao}</p>
      <Recolhivel>
        <Tabela rotulo={tabela} colunas={colunas} linhas={serie.meses} idLinha={(m) => `${m.ano}-${m.mes}`} />
      </Recolhivel>
    </div>
  )
}

export function Analises({ ano, mes }: { ano: number; mes: number }) {
  const { params } = useRota()
  const anoCat = lerAno(params.get("ano_cat"))
  const anoCartao = lerAno(params.get("ano_cartao"))
  return (
    <CarregaDados chave={`${ano}-${mes}-${anoCat ?? ""}-${anoCartao ?? ""}`}
                  buscar={() => buscarAnalises(ano, mes, anoCat, anoCartao)}>
      {(d) => {
        const k = d.kpis
        return (
          <>
            <p className="mb-3 flex flex-wrap items-center gap-2 text-sm">
              <SeloFonte rotulo={d.meta.fonte_rotulo} tom={d.meta.fonte_tom} />
            </p>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <KpiCard id="poupanca" titulo="Taxa de Poupança"
                       valor={percentualDeFracao(k.poupanca.valor == null ? null : k.poupanca.valor / 100, 2)}
                       detalhe={k.poupanca.descricao} tom={k.poupanca.tom} />
              <KpiCard id="despesa-dia" titulo="Despesa Média / Dia" valor={moeda(k.despesa_dia.valor)}
                       detalhe={k.despesa_dia.descricao} tom="info" />
              <KpiCard id="maior-categoria" titulo="Maior Categoria" valor={k.maior_categoria.nome ?? "N/D"} quebraValor
                       detalhe={k.maior_categoria.descricao} tom={k.maior_categoria.tom} />
              <KpiCard id="saldo" titulo="Saldo Acumulado" valor={moeda(k.saldo.valor)}
                       detalhe={k.saldo.descricao} tom={k.saldo.tom} />
            </div>
            <Secao titulo="Distribuição de despesas por categoria (anual)">
              <SeletorAno nome="ano_cat" rotulo="Ano das categorias" disponiveis={d.categorias_ano.anos_disponiveis} atual={d.categorias_ano.ano} />
              <Cartao><CategoriasAno cat={d.categorias_ano} /></Cartao>
            </Secao>
            <Secao titulo="Comparativo ano a ano">
              <Cartao><Comparativo comparativo={d.comparativo} /></Cartao>
            </Secao>
            <Secao titulo="Renda por mês (últimos 12 meses)">
              <Cartao>
                <Serie12 serie={d.renda_12m} rotulo="Renda por mês (últimos 12 meses)" nomeSerie="Renda"
                         cor="var(--cor-positivo)" tabela="Renda por mês" coluna="Renda (R$)" dado="receitas" />
              </Cartao>
            </Secao>
            <Secao titulo="Despesas por mês (últimos 12 meses)">
              <Cartao>
                <Serie12 serie={d.despesa_12m} rotulo="Despesas por mês (últimos 12 meses)" nomeSerie="Despesas"
                         cor="var(--cor-negativo)" tabela="Despesas por mês" coluna="Despesas (R$)" dado="despesas" />
              </Cartao>
            </Secao>
            <Secao titulo="Transferido para investimentos por mês (últimos 12 meses)">
              <Cartao>
                <Serie12 serie={d.investimentos_12m} rotulo="Transferido para investimentos por mês (últimos 12 meses)" nomeSerie="Transferido"
                         cor="var(--cor-info)" tabela="Transferido para investimentos por mês" coluna="Transferido (R$)" dado="transferências para investimentos" />
              </Cartao>
            </Secao>
            <Secao titulo="Gastos com pagamento de cartão (mensal)">
              <SeletorAno nome="ano_cartao" rotulo="Ano do cartão" disponiveis={d.cartao.anos_disponiveis} atual={d.cartao.ano} />
              <Cartao><CartaoMensal cartao={d.cartao} /></Cartao>
            </Secao>
            <Secao titulo="Despesa média por dia (últimos 12 meses)">
              <Cartao>
                <Serie12 serie={d.despesa_dia_12m} rotulo="Despesa média por dia (últimos 12 meses)" nomeSerie="Despesa por dia"
                         cor="var(--cor-despesa-dia)" tabela="Despesa média por dia por mês" coluna="Despesa por dia (R$)" dado="despesas" />
              </Cartao>
            </Secao>
            <Secao titulo="Evolução do patrimônio investido (ano a ano)">
              <Cartao><Patrimonio patrimonio={d.patrimonio} aviso={d.comparativo.aviso} /></Cartao>
            </Secao>
            <ChatPessoal ano={ano} mes={mes} />
            <Avisos avisos={d.avisos} />
          </>
        )
      }}
    </CarregaDados>
  )
}

/** Chat "Analista Financeiro Pessoal": vem por último, como no Streamlit. */
function ChatPessoal({ ano, mes }: { ano: number; mes: number }) {
  return (
    <CarregaDados chave={`chat-pessoal-${ano}-${mes}`} buscar={() => buscarChatPessoal(ano, mes)}>
      {(info) => (
        <Chat key={`${ano}-${mes}`} info={{ ...info, intro: "", sugestoes: [] }} rotulo="Chat financeiro"
              enviar={(pergunta) => enviarChatPessoal(pergunta, ano, mes)}
              limpar={() => limparChatPessoal(ano, mes)} />
      )}
    </CarregaDados>
  )
}
