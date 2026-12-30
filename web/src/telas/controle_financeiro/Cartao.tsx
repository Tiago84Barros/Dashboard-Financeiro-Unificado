import { type ReactNode, useCallback, useEffect, useState } from "react"
import { Avisos } from "@/kit/Avisos"
import { Cartao as Bloco } from "@/kit/Cartao"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { SeloFonte } from "@/kit/SeloFonte"
import { useRota } from "@/lib/rota"
import { buscarCartao, buscarChatCartao, enviarChatCartao, limparChatCartao, type ParamsCartao } from "./api"
import { paramsCartaoDaUrl } from "./cartaoParams"
import { CartaoCabecalho, CartaoCategorias, CartaoComprometido } from "./CartaoFatura"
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
    <CarregaDados discreto chave={`chat-cartao-${chave}`} buscar={() => buscarChatCartao(p)}>
      {(info) => (
        <Chat key={chave} info={info} rotulo="Chat do cartão"
              enviar={(pergunta) => enviarChatCartao(pergunta, p)}
              limpar={() => limparChatCartao(p)} />
      )}
    </CarregaDados>
  )
}

type AoGravar = (mensagem: string, tom: TomGravacao) => void

/** Gaveta fechada: o detalhe fica a um clique, sem pesar na leitura da fatura. */
function Gaveta({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <details className="rounded-lg border px-4 py-3" style={{ borderColor: "var(--borda)" }}>
      <summary className="cursor-pointer text-sm font-semibold">{titulo}</summary>
      <div className="mt-3">{children}</div>
    </details>
  )
}

/** Fatura em foco: o total e como ele se compara, para onde foi o dinheiro, o que já está comprometido
 *  e os pontos de atenção; o resto (lançamentos, lojas, parcelas, tarifas, evolução, chat) fica em gavetas. */
function Corpo({ d, p, aoGravar, trava }: { d: Dados; p: ParamsCartao; aoGravar: AoGravar; trava: TravaGravacao }) {
  const k = d.kpis
  if (d.sem_resultado || k === null) {
    return <CartaoSemResultado />
  }
  return (
    <>
      <CartaoCabecalho kpis={k} comparativo={d.comparativo} />
      <Secao titulo="Para onde foi o dinheiro">
        <CartaoCategorias categorias={d.categorias} />
      </Secao>
      <div className="mt-8 grid gap-4 lg:grid-cols-2">
        <CartaoComprometido projecao={d.parcelas.projecao} compromisso={d.compromisso} />
        <Bloco titulo="Pontos de atenção"><CartaoInsights insights={d.insights} /></Bloco>
      </div>
      <Secao titulo="Detalhes da fatura">
        <div className="grid gap-3">
          <Gaveta titulo={`Lançamentos da fatura (${d.lancamentos.total})`}>
            <CartaoTabelaLancamentos lancamentos={d.lancamentos} />
            <div className="mt-4">
              <Bloco titulo="Editar lançamento da fatura">
                <EditarLancamentoCartao linhas={d.lancamentos.linhas} aoGravar={aoGravar} trava={trava} />
              </Bloco>
            </div>
          </Gaveta>
          <Gaveta titulo="Categorias e lojas em gráfico">
            <CartaoGraficos categorias={d.categorias} estabelecimentos={d.estabelecimentos} />
          </Gaveta>
          <Gaveta titulo={`Compras parceladas (${d.parcelas.linhas.length})`}>
            <CartaoParcelas parcelas={d.parcelas} />
          </Gaveta>
          <Gaveta titulo="Tarifas, estornos e pagamentos"><CartaoForaConsumo fora={d.fora_do_consumo} /></Gaveta>
          <Gaveta titulo="Evolução mensal dos gastos no cartão"><CartaoEvolucao evolucao={d.evolucao} /></Gaveta>
          <Gaveta titulo="Resumo completo da fatura"><CartaoResumo kpis={k} /></Gaveta>
          <Gaveta titulo="💬 Chat do cartão"><ChatCartao p={p} /></Gaveta>
        </div>
      </Secao>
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

/** Aba Cartão de Crédito: a fatura em foco (total, comparação, categorias, parcelas a vencer, pontos de atenção)
 *  e, em gavetas, lançamentos, lojas, parcelas, estornos e evolução; categorizar e editar a fatura. */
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
