import { useCallback, useEffect, useState } from "react"
import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import type { Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { DetalhesTecnicos } from "@/telas/investimentos/Risco"
import { Analise, Cartoes } from "./Analise"
import { buscarChatPortfolioGlobal, buscarPortfolioGlobal, enviarChatPortfolioGlobal, limparChatPortfolioGlobal } from "./api"
import { Aporte } from "./Aporte"
import { BlackLitterman } from "./BlackLitterman"
import { EditorAlocacao } from "./EditorAlocacao"
import { Recomendacoes } from "./Recomendacoes"
import type { AlocacaoPg, AlvoMotor, AtivoPg, LeituraPg, LinhaDimensao, PortfolioGlobal } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

function Alocacao({ a }: { a: AlocacaoPg }) {
  if (a.alvos.length === 0) return null
  return (
    <Secao titulo="Alocação-alvo salva" subtitulo="Para mudar, use o editor no fim da tela.">
      <div data-testid="alocacao" className="flex flex-wrap gap-2 text-sm">
        {a.alvos.map((x) => (
          <span key={x.id} className="rounded-full border px-3 py-1" style={borda}>
            {x.titulo}: <strong>{x.valor}</strong>
          </span>
        ))}
        {a.renda_fixa && <span className="rounded-full border px-3 py-1" style={borda}>Renda fixa: <strong>{a.renda_fixa}</strong></span>}
        {a.total && <span className="rounded-full border px-3 py-1" style={borda}>Total de referência: <strong>{a.total}</strong></span>}
      </div>
    </Secao>
  )
}

function Ativo({ a }: { a: AtivoPg }) {
  return (
    <div data-testid={`ativo-${a.symbol}`} className="flex items-center gap-3 rounded-md border p-3"
         style={{ background: "var(--cartao)", ...borda, borderLeft: "4px solid #5B8DEF" }}>
      <span className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg text-[0.6rem] font-bold"
            style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
        {a.symbol.slice(0, 4)}
        {a.logo && (
          <img src={a.logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
               onError={(e) => { e.currentTarget.style.display = "none" }} />
        )}
      </span>
      <div className="min-w-0">
        <div className="flex items-baseline gap-2">
          <span className="text-sm font-extrabold">{a.symbol}</span>
          <span className="text-lg font-bold">{a.peso}</span>
        </div>
        <div className="truncate text-xs" style={suave} title={a.apoio}>{a.apoio}</div>
      </div>
    </div>
  )
}

function colunasDimensao(rotulo: string): Coluna<LinhaDimensao>[] {
  return [
    { chave: "rotulo", rotulo, valor: (l) => l.rotulo, alinhar: "esq" },
    { chave: "peso", rotulo: "Peso %", valor: (l) => l.peso },
    { chave: "n_ativos", rotulo: "Ativos", valor: (l) => l.n_ativos, formatar: (v) => String(v ?? "N/D") },
  ]
}

function Dimensao({ rotulo, linhas }: { rotulo: string; linhas: LinhaDimensao[] }) {
  return (
    <Tabela rotulo={`Por ${rotulo.toLowerCase()}`} colunas={colunasDimensao(rotulo)} linhas={linhas}
            idLinha={(l) => l.rotulo ?? "—"} />
  )
}

function Composicao({ c }: { c: LeituraPg["composicao"] }) {
  const porAtivo = c.classes.length === 0
    ? <p style={suave}>Nenhum ativo para exibir.</p>
    : (
      <div className="space-y-4">
        {c.classes.map((cl) => (
          <section key={cl.id} aria-label={cl.titulo}>
            <h4 className="mb-2 text-sm font-semibold">{cl.titulo}</h4>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
              {cl.ativos.map((a) => <Ativo key={a.symbol} a={a} />)}
            </div>
          </section>
        ))}
      </div>
    )
  return (
    <Secao titulo="Composição">
      <Abas rotulo="Composição" abas={[
        { id: "ativo", rotulo: "Por ativo", conteudo: porAtivo },
        { id: "setor", rotulo: "Por setor", conteudo: <Dimensao rotulo="Setor" linhas={c.setores} /> },
        { id: "pais", rotulo: "Por país", conteudo: <Dimensao rotulo="País" linhas={c.paises} /> },
      ]} />
    </Secao>
  )
}

function Leitura({ l }: { l: LeituraPg }) {
  return (
    <>
      <Secao titulo="Concentração">
        <Cartoes id="concentracao" cartoes={l.concentracao} colunas="sm:grid-cols-3 lg:grid-cols-5" />
        {l.top_n.length > 0 && (
          <div className="mt-3"><Cartoes id="top" cartoes={l.top_n} colunas="sm:grid-cols-3" /></div>
        )}
      </Secao>
      <Secao titulo="Métricas do patrimônio">
        <Cartoes id="metricas" cartoes={l.metricas.cartoes} colunas="sm:grid-cols-3" />
        <div className="mt-2 text-xs" style={suave}><TextoSimples texto={l.metricas.nota} /></div>
      </Secao>
      <Secao titulo="Qualidade por classe">
        <div className="mb-2 text-xs" style={suave}><TextoSimples texto={l.qualidade.nota} /></div>
        {l.qualidade.vazio
          ? <p style={suave}>{l.qualidade.vazio}</p>
          : <Cartoes id="qualidade" cartoes={l.qualidade.itens} colunas="sm:grid-cols-3" />}
      </Secao>
      <Composicao c={l.composicao} />
    </>
  )
}

interface TelaDoChat { conversa: string; versao: string }

/** Chat do patrimônio: `conversa` e `versao` são as que a tela devolveu, e a pergunta leva o alvo
 *  do motor escolhido, para a LLM ler as mesmas recomendações mostradas. Limpar usa só a conversa. */
function ChatPortfolioGlobal({ conversa, versao, alvo }: TelaDoChat & { alvo: AlvoMotor }) {
  return (
    <CarregaDados buscar={() => buscarChatPortfolioGlobal(conversa, versao)}
                  chave={`chat-portfolio-global-${conversa}-${versao}`}>
      {(info) => (
        <Chat
          info={info}
          rotulo="Chat do Portfólio Global"
          enviar={(pergunta) => enviarChatPortfolioGlobal(pergunta, conversa, versao, alvo)}
          limpar={() => limparChatPortfolioGlobal(conversa)}
        />
      )}
    </CarregaDados>
  )
}

interface PropsConteudo { p: PortfolioGlobal; aoTrocarAlvo: (a: AlvoMotor) => void; aporte: number; aoMudarAporte: (v: number) => void }

function Conteudo({ p, aoTrocarAlvo, aporte, aoMudarAporte }: PropsConteudo) {
  return (
    <div className="space-y-4">
      <header>
        <h2 className="text-xl font-semibold">{p.titulo}</h2>
        <p className="text-sm" style={suave}>{p.subtitulo}</p>
        <p className="mt-1 text-xs" style={suave}>{p.nota}</p>
      </header>
      {p.info && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{p.info}</p>}
      {p.alocacao && <Alocacao a={p.alocacao} />}
      {p.leitura && <Leitura l={p.leitura} />}
      {p.analise && (
        <>
          <h3 className="pt-2 text-lg font-semibold">Correlação, fatores e risco</h3>
          <Analise a={p.analise} />
        </>
      )}
      {p.black_litterman && <BlackLitterman bl={p.black_litterman} />}
      {p.recomendacoes && <Recomendacoes r={p.recomendacoes} aoTrocarAlvo={aoTrocarAlvo} />}
      {/* Como no Streamlit: o plano de aporte só aparece quando há carteiras-modelo para ler. */}
      {p.leitura && <Aporte aporte={aporte} aoMudarAporte={aoMudarAporte} />}
      {/* Como no Streamlit, o chat fecha a análise. */}
      {p.avisos.length > 0 && (
        // Lista recolhida, como na Inteligência: cada seção já mostra "—" no lugar do dado que faltou.
        <details className="rounded-lg border" style={borda}>
          <summary className="cursor-pointer px-3 py-2 text-sm" style={{ color: "var(--cor-alerta)" }}>
            ⚠️ Dados que faltaram nesta análise ({p.avisos.length})
          </summary>
          <div className="px-3 pb-3"><Avisos avisos={p.avisos} /></div>
        </details>
      )}
      <DetalhesTecnicos detalhes={p.detalhes} />
    </div>
  )
}

/**
 * Tela 🌐 Portfólio Global (etapas 4h1 a 4h3c e 8): só leitura — composição, correlação, fatores, risco, papéis,
 * Black-Litterman, recomendações do motor e plano de aporte — e o chat do patrimônio, que grava só a conversa. Trocar o alvo do motor busca a tela de novo, como o
 * rerun do Streamlit; o valor do aporte fica guardado aqui e sobrevive a essa troca, como o session_state.
 */
/** Passa ao pai a conversa e a versão da leitura mostrada (ou `null` sem patrimônio). */
function LembrarChat({ conversa, versao, aoMudar }: {
  conversa: string | null; versao: string | null; aoMudar: (c: TelaDoChat | null) => void
}) {
  useEffect(() => {
    aoMudar(conversa && versao ? { conversa, versao } : null)
  }, [conversa, versao, aoMudar])
  return null
}

export function TelaPortfolioGlobal() {
  const [alvo, setAlvo] = useState<AlvoMotor>("tilt")
  const [aporte, setAporte] = useState(0)
  // Salvar a alocação-alvo relê a tela inteira: as seções dependem dela.
  const [versaoAlocacao, setVersaoAlocacao] = useState(0)
  // O chat fica fora do carregamento que depende do alvo do motor: trocar Tilt/Black-Litterman
  // recarrega a tela, mas não apaga a conversa, o rascunho nem a resposta em espera.
  const [chat, setChat] = useState<TelaDoChat | null>(null)
  const lembrar = useCallback((novo: TelaDoChat | null) => setChat((atual) =>
    atual?.conversa === novo?.conversa && atual?.versao === novo?.versao ? atual : novo), [])
  return (
    <div className="space-y-4">
      <CarregaDados buscar={() => buscarPortfolioGlobal(alvo)} chave={`${alvo}|${versaoAlocacao}`}>
        {(p) => (
          <>
            <LembrarChat conversa={p.conversa} versao={p.versao} aoMudar={lembrar} />
            <Conteudo p={p} aoTrocarAlvo={setAlvo} aporte={aporte} aoMudarAporte={setAporte} />
          </>
        )}
      </CarregaDados>
      <EditorAlocacao aoGravar={() => setVersaoAlocacao((v) => v + 1)} />
      {chat && <ChatPortfolioGlobal conversa={chat.conversa} versao={chat.versao} alvo={alvo} />}
    </div>
  )
}
