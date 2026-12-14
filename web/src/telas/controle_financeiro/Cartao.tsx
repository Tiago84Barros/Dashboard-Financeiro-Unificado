import { useCallback, useEffect, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { useRota } from "@/lib/rota"
import { buscarCartao, buscarChatCartao, enviarChatCartao, limparChatCartao, type ParamsCartao } from "./api"
import { paramsCartaoDaUrl } from "./cartaoParams"
import { CartaoFiltros } from "./CartaoFiltros"
import { CartaoForaConsumo } from "./CartaoForaConsumo"
import { CartaoGraficos } from "./CartaoGraficos"
import { CartaoEvolucao, CartaoInsights, CartaoTabelaLancamentos } from "./CartaoLancamentos"
import { CartaoParcelas } from "./CartaoParcelas"
import { CategorizarCartao, EditarLancamentoCartao } from "./CartaoEdicao"
import { CartaoSemFatura, CartaoSemResultado } from "./CartaoVazio"
import { CartaoResumo } from "./CartaoResumo"
import type { Cartao as Dados } from "./tipos"
import { type TomGravacao, type TravaGravacao, useTravaGravacao } from "./useGravacaoLancamento"

const mudo = { color: "var(--texto-suave)" } as const
/** Chat "Analista Financeiro do Cartão": conversa sobre os lançamentos dos filtros da aba.
 *  Filtro novo, conversa nova (como no Streamlit, a chave da conversa leva os filtros). */
function ChatCartao({ p }: { p: ParamsCartao }) {
  const chave = JSON.stringify(p)
  return (
    <CarregaDados chave={`chat-cartao-${chave}`} buscar={() => buscarChatCartao(p)}>
      {(info) => (
        <Chat key={chave} info={info} rotulo="Chat do cartão"
              enviar={(pergunta) => enviarChatCartao(pergunta, p)}
              limpar={() => limparChatCartao(p)} />
      )}
    </CarregaDados>
  )
}

type AoGravar = (mensagem: string, tom: TomGravacao) => void

function Corpo({ d, p, aoGravar, trava }: { d: Dados; p: ParamsCartao; aoGravar: AoGravar; trava: TravaGravacao }) {
  const k = d.kpis
  if (d.sem_resultado || k === null) {
    return <CartaoSemResultado />
  }
  return (
    <>
      <Secao titulo="Resumo executivo da fatura">
        <CartaoResumo kpis={k} />
      </Secao>
      <Secao titulo="Insights automáticos"><CartaoInsights insights={d.insights} /></Secao>
      <Secao titulo="Gráficos principais"><CartaoGraficos categorias={d.categorias} estabelecimentos={d.estabelecimentos} /></Secao>
      <Secao titulo="Compras parceladas"><CartaoParcelas parcelas={d.parcelas} /></Secao>
      <Secao titulo="Tarifas, estornos e pagamentos"><CartaoForaConsumo fora={d.fora_do_consumo} /></Secao>
      <Secao titulo="Evolução mensal dos gastos no cartão"><CartaoEvolucao evolucao={d.evolucao} /></Secao>
      <Secao titulo="Tabela detalhada de lançamentos"><CartaoTabelaLancamentos lancamentos={d.lancamentos} /></Secao>
      <Secao titulo="Editar lançamento da fatura">
        <EditarLancamentoCartao linhas={d.lancamentos.linhas} aoGravar={aoGravar} trava={trava} />
      </Secao>
      <ChatCartao p={p} />
    </>
  )
}

function Resultado({ d, p, aoCarregar, aoGravar }: {
  d: Dados; p: ParamsCartao; aoCarregar: (d: Dados) => void; aoGravar: AoGravar
}) {
  useEffect(() => { aoCarregar(d) }, [d, aoCarregar])
  // Categorizar e editar podem gravar o mesmo lançamento "A revisar": uma trava só para os dois painéis.
  const trava = useTravaGravacao()
  return (
    <>
      <p className="mb-3 flex flex-wrap items-center gap-2 text-sm"><SeloFonte rotulo={d.meta.fonte_rotulo} tom={d.meta.fonte_tom} /></p>
      {d.a_revisar > 0 && <CategorizarCartao total={d.a_revisar} linhas={d.a_revisar_linhas} aoGravar={aoGravar} trava={trava} />}
      {d.vazio
        ? <CartaoSemFatura />
        : <Corpo d={d} p={p} aoGravar={aoGravar} trava={trava} />}
      <Avisos avisos={d.avisos} />
    </>
  )
}

/** Aba Cartão de Crédito: resumo da fatura, categorias, parcelas, estornos e lançamentos; categorizar e editar a fatura. */
export function Cartao({ ano, mes }: { ano: number; mes: number }) {
  const { params } = useRota()
  const p = paramsCartaoDaUrl(params, ano, mes)
  // Última resposta: os filtros ficam montados enquanto uma nova busca roda (senão o campo de busca perde o foco).
  const [ultima, setUltima] = useState<Dados | null>(null)
  // Cada gravação recarrega a aba (a chave muda) e deixa o recado acima dela.
  const [gravacoes, setGravacoes] = useState(0)
  const [gravado, setGravado] = useState<{ texto: string; tom: TomGravacao } | null>(null)
  const gravou = useCallback((texto: string, tom: TomGravacao) => {
    setGravado({ texto, tom })
    setGravacoes((n) => n + 1)
  }, [])

  return (
    <>
      <header className="mb-3">
        <h2 className="text-lg font-semibold">Cartão de Crédito</h2>
        <p className="text-xs" style={mudo}>Controle mensal da fatura, categorias de consumo, parcelas, estornos e tarifas.</p>
      </header>
      {gravado && (
        <p role={gravado.tom === "erro" ? "alert" : "status"} className="mb-3 text-sm"
           style={{ color: gravado.tom === "erro" ? "var(--cor-negativo)" : "var(--cor-positivo)" }}>{gravado.texto}</p>
      )}
      {ultima && !ultima.vazio && <CartaoFiltros opcoes={ultima.opcoes} padroes={ultima.padroes} />}
      <CarregaDados chave={`${JSON.stringify(p)}#${gravacoes}`} buscar={() => buscarCartao(p)}>
        {(d) => <Resultado d={d} p={p} aoCarregar={setUltima} aoGravar={gravou} />}
      </CarregaDados>
    </>
  )
}
