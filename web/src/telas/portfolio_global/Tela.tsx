import { useMemo, useState } from "react"
import { useDados } from "@/hooks/useDados"
import { ProgressoPortfolio } from "@/kit/ProgressoPortfolio"
import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import type { Coluna } from "@/kit/Tabela"
import { GloboEmpresas } from "@/kit/GloboEmpresas"
import { LogoAtivo } from "@/kit/LogoAtivo"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { Analise, Cartoes } from "./Analise"
import { buscarChatPortfolioGlobal, buscarPortfolioGlobal, enviarChatPortfolioGlobal, limparChatPortfolioGlobal } from "./api"
import { Aporte } from "./Aporte"
import { BlackLitterman } from "./BlackLitterman"
import { EditorAlocacao } from "./EditorAlocacao"
import { Recomendacoes } from "./Recomendacoes"
import type { AlocacaoPg, AlvoMotor, AtivoPg, CartaoPg, LeituraPg, LinhaDimensao, PortfolioGlobal } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
// Fixos aqui: o cabeçalho aparece antes de os dados chegarem.
const TITULO = "🌐 Portfólio Global"
const SUBTITULO = "As três carteiras lidas como um único patrimônio."

function Alocacao({ a }: { a: AlocacaoPg }) {
  if (a.alvos.length === 0) return null
  return (
    <Secao titulo="Alocação-alvo salva">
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
      <LogoAtivo symbol={a.symbol} logo={a.logo} />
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

/** Os Top N são apenas percentuais-resumo; não precisam da altura dos KPIs analíticos. */
function CartoesTop({ cartoes }: { cartoes: CartaoPg[] }) {
  return (
    <div data-testid="top" className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
      {cartoes.map((c) => (
        <div key={c.id} data-testid={`kpi-top-${c.id}`} title={c.ajuda}
             className="rounded-lg border px-3 py-2"
             style={{ background: "var(--cartao)", ...borda, borderLeft: `4px solid ${c.cor}` }}>
          <div className="text-[0.68rem] uppercase tracking-wide" style={suave}>{c.titulo}</div>
          <div className="mt-0.5 text-xl font-bold">{c.valor}</div>
        </div>
      ))}
    </div>
  )
}

function Leitura({ l }: { l: LeituraPg }) {
  return (
    <>
      <Secao titulo="Concentração">
        <Cartoes id="concentracao" cartoes={l.concentracao} colunas="sm:grid-cols-3 lg:grid-cols-5" />
        {l.top_n.length > 0 && (
          <div className="mt-3"><CartoesTop cartoes={l.top_n} /></div>
        )}
      </Secao>
      <Secao titulo="Métricas do patrimônio">
        <Cartoes id="metricas" cartoes={l.metricas.cartoes} colunas="sm:grid-cols-3" />
      </Secao>
      <Secao titulo="Qualidade por classe">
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

const ativosDe = (p: PortfolioGlobal | null): AtivoPg[] => p?.leitura?.composicao.classes.flatMap((c) => c.ativos) ?? []

interface PropsConteudo {
  p: PortfolioGlobal
  aoTrocarAlvo: (a: AlvoMotor) => void
  aporte: number
  aoMudarAporte: (v: number) => void
}

/** Avisos de dado que faltou (análise, Black-Litterman, recomendações): recolhidos, mas sempre declarados. */
function AvisosAnalise({ avisos }: { avisos: string[] }) {
  if (avisos.length === 0) return null
  return (
    <details className="rounded-lg border" style={borda}>
      <summary className="cursor-pointer px-3 py-2 text-sm" style={{ color: "var(--cor-alerta)" }}>
        ⚠️ Dados que faltaram nesta análise ({avisos.length})
      </summary>
      <div className="px-3 pb-3"><Avisos avisos={avisos} /></div>
    </details>
  )
}

function Conteudo({ p, aoTrocarAlvo, aporte, aoMudarAporte }: PropsConteudo) {
  const logos = useMemo(() => new Map(ativosDe(p).map((a) => [a.symbol, a.logo])), [p])
  return (
    <>
      <Abas rotulo="Seções do Portfólio Global" nome="secao_portfolio" abas={[
      {
        id: "visao",
        rotulo: "📊 Visão geral",
        conteudo: <div className="space-y-4">
          {p.info && <p role="status" className="rounded-lg border px-3 py-2 text-sm" style={borda}>{p.info}</p>}
          {p.alocacao && <Alocacao a={p.alocacao} />}
          {p.leitura && <Leitura l={p.leitura} />}
        </div>,
      },
      {
        id: "estrategia",
        rotulo: "⚖️ Risco e estratégia",
        conteudo: <div className="space-y-4">
          {p.analise && <><h3 className="text-lg font-semibold">Correlação, fatores e risco</h3><Analise a={p.analise} logos={logos} /></>}
          {p.black_litterman && <BlackLitterman bl={p.black_litterman} />}
          {p.recomendacoes && <Recomendacoes r={p.recomendacoes} aoTrocarAlvo={aoTrocarAlvo} logos={logos} />}
          {/* A seção que falhou some da tela; o motivo fica declarado aqui. */}
          <AvisosAnalise avisos={p.avisos} />
        </div>,
      },
      {
        id: "aporte",
        rotulo: "💰 Aportes",
        conteudo: p.leitura ? <Aporte aporte={aporte} aoMudarAporte={aoMudarAporte} /> : null,
      },
      {
        id: "detalhes",
        rotulo: "🔎 Detalhes",
        conteudo: <div className="space-y-4">
          <AvisosAnalise avisos={p.avisos} />
          <DetalhesTecnicos detalhes={p.detalhes} />
        </div>,
      },
      ]} />
    </>
  )
}

export function TelaPortfolioGlobal() {
  const [alvo, setAlvo] = useState<AlvoMotor>("tilt")
  const [aporte, setAporte] = useState(0)
  const [chave, setChave] = useState(() => crypto.randomUUID())
  const reler = () => setChave(crypto.randomUUID())
  const { estado } = useDados(() => buscarPortfolioGlobal(alvo, chave), chave)
  const p = estado.tipo === "ok" ? estado.dados : null
  const selecionadas = ativosDe(p).map((a) => ({ ticker: a.symbol, peso: a.peso_num }))
  // O chat fica fora do carregamento que depende do alvo do motor: trocar Tilt/Black-Litterman
  // recarrega a tela, mas não apaga a conversa, o rascunho nem a resposta em espera.
  const [chat, setChat] = useState<TelaDoChat | null>(null)
  if (p) {
    const atual = p.conversa && p.versao ? { conversa: p.conversa, versao: p.versao } : null
    if (chat?.conversa !== atual?.conversa || chat?.versao !== atual?.versao) setChat(atual)
  }
  return (
    <div className="space-y-4">
      <header>
        <h2 className="text-2xl font-semibold">{TITULO}</h2>
        <p className="text-sm" style={suave}>{SUBTITULO}</p>
      </header>
      {estado.tipo === "carregando" && (
        <ProgressoPortfolio key={chave} modo="global" chave={chave} nota="Carregando o Portfólio Global…" />
      )}
      {estado.tipo === "erro" && (
        <div role="alert" style={{ color: "var(--cor-negativo)" }}>
          <p>Não foi possível carregar: {estado.mensagem}</p>
          <button type="button" onClick={reler} className="mt-2 rounded-md border px-3 py-1.5 text-sm" style={borda}>
            Tentar de novo
          </button>
        </div>
      )}
      <GloboEmpresas mercado="global" selecionadas={selecionadas}
                     fase={estado.tipo === "carregando" ? "rodando" : estado.tipo === "erro" ? "erro"
                       : selecionadas.length ? "pronto" : "ocioso"} />
      <EditorAlocacao aoGravar={reler} />
      {p && <Conteudo p={p} aoTrocarAlvo={(a) => { setAlvo(a); reler() }}
                        aporte={aporte} aoMudarAporte={setAporte} />}
      {chat && <ChatPortfolioGlobal conversa={chat.conversa} versao={chat.versao} alvo={alvo} />}
    </div>
  )
}
