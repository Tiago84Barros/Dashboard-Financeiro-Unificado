import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { ExpandirTodos } from "@/kit/Expansao"
import { useExpansao } from "@/kit/useExpansao"
import { Secao } from "@/kit/Secao"
import { AnaliseDesempenho } from "./AnaliseDesempenho"
import { buscarAnaliseAcoes, buscarAnaliseFiis } from "./api"
import { Confronto, Info, Medias } from "./BlocosClasse"
import { ChatCarteira } from "./ChatCarteira"
import { caixa, suave } from "./estilosClasse"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { AnaliseClassePayload, CardFundamentos, CorChip, TomFundamento } from "./tipos"

const COR_TOM: Record<TomFundamento, string> = {
  neutro: "var(--texto)", positivo: "var(--cor-positivo)", negativo: "var(--cor-negativo)", atencao: "var(--cor-alerta)",
}
const COR_CHIP: Record<CorChip, string> = {
  green: "var(--cor-positivo)", red: "var(--cor-negativo)", yellow: "var(--cor-alerta)", blue: "var(--cor-info)",
}

function Logo({ c }: { c: CardFundamentos }) {
  return (
    <span className="relative inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-lg text-[0.6rem] font-bold"
          style={{ background: "var(--borda)", color: "var(--texto)" }}>
      {c.ticker.slice(0, 4)}
      {c.logo_url && (
        <img src={c.logo_url} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
             onError={(e) => { e.currentTarget.style.display = "none" }} />
      )}
    </span>
  )
}

/**
 * Card de fundamentos montado em `core.investimentos_fundamentos_tela` (o front só desenha).
 * Recolhido, mostra o básico: cabeçalho, etiquetas e a primeira seção (Posição).
 * O botão do rodapé abre as demais seções.
 */
export function CardFundamentosAtivo({ c, aberto, alternar }: { c: CardFundamentos; aberto: boolean; alternar: () => void }) {
  const secoes = c.secoes.filter((s) => s.linhas.length > 0)
  const visiveis = aberto ? secoes : secoes.slice(0, 1)
  const ocultas = secoes.length - 1
  const idDetalhes = `fund-detalhes-${c.ticker}`
  return (
    <article data-testid={`fund-${c.ticker}`} className="rounded-md border p-3" style={caixa}>
      <header className="mb-2 flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-start gap-2">
          <Logo c={c} />
          <div className="min-w-0">
            <div className="font-extrabold">{c.ticker}</div>
            <div className="truncate text-xs" style={suave}>{c.nome}</div>
          </div>
        </div>
        <div className="shrink-0 text-right">
          <div data-testid="fund-preco" className="font-bold">{c.preco_texto}</div>
          <div data-testid="fund-variacao" className="text-xs" style={{ color: COR_TOM[c.variacao.tom] }}>{c.variacao.texto}</div>
          <div data-testid="fund-variacao-custo" className="text-xs" style={{ color: COR_TOM[c.variacao_custo.tom] }}>{c.variacao_custo.texto}</div>
        </div>
      </header>
      <div className="mb-2 flex flex-wrap gap-1">
        {c.chips.map((ch) => (
          <span key={ch.texto} data-testid="fund-chip" className="rounded px-1.5 py-0.5 text-[0.65rem] font-bold"
                style={{ color: COR_CHIP[ch.cor], background: `color-mix(in srgb, ${COR_CHIP[ch.cor]} 15%, transparent)` }}>
            {ch.texto}
          </span>
        ))}
      </div>
      <div id={idDetalhes}>
      {visiveis.map((s) => (
        <section key={s.titulo} className="mt-2">
          <h4 className="mb-1 border-b pb-0.5 text-[0.65rem] font-bold uppercase tracking-wide" style={{ ...suave, borderColor: "var(--borda)" }}>
            {s.titulo}
          </h4>
          <dl className="space-y-0.5 text-sm">
            {s.linhas.map((l, i) => (
              <div key={`${l.chave}-${i}`} data-testid="fund-linha" className="flex items-baseline justify-between gap-2">
                <dt className="text-xs" style={suave}>{l.chave}</dt>
                <dd className="font-semibold" style={{ color: COR_TOM[l.tom] }}>{l.valor}</dd>
              </div>
            ))}
          </dl>
        </section>
      ))}
      </div>
      {ocultas > 0 && (
        <button type="button" data-testid="fund-expandir" aria-expanded={aberto} aria-controls={idDetalhes} onClick={alternar}
                className="mt-2 text-xs font-semibold underline-offset-2 hover:underline" style={{ color: "var(--cor-info)" }}>
          {aberto ? "Recolher" : `Ver detalhes (${ocultas} ${ocultas === 1 ? "seção" : "seções"})`}
        </button>
      )}
    </article>
  )
}

/** Grade de cards, todos recolhidos de início; abre um a um ou todos de uma vez. */
function GradeCards({ cards, titulo }: { cards: CardFundamentos[]; titulo: string }) {
  const exp = useExpansao(cards.map((c) => c.ticker))
  return (
    <>
      <div className="mb-3 flex justify-end">
        <ExpandirTodos todosAbertos={exp.todosAbertos} definirTodos={exp.definirTodos} rotulo={titulo} />
      </div>
      <div className="grid grid-cols-1 items-start gap-3 md:grid-cols-2 xl:grid-cols-3">
        {cards.map((c) => <CardFundamentosAtivo key={c.ticker} c={c} aberto={exp.aberto(c.ticker)} alternar={() => exp.alternar(c.ticker)} />)}
      </div>
    </>
  )
}

function Conteudo({ p, titulo, classe }: { p: AnaliseClassePayload; titulo: string; classe: "acoes" | "fiis" }) {
  if (!p.tem_posicoes) {
    return (
      <>
        <Info>{p.mensagem}</Info>
        <Avisos avisos={p.avisos} />
        <DetalhesTecnicos detalhes={p.detalhes} />
      </>
    )
  }
  return (
    <>
      <Secao titulo={titulo}>
        <GradeCards cards={p.cards} titulo={titulo} />
      </Secao>
      <AnaliseDesempenho subaba={classe} />
      {p.valuations && <Medias v={p.valuations} />}
      {p.confronto && <Confronto c={p.confronto} />}
      <Avisos avisos={p.avisos} />
      <DetalhesTecnicos detalhes={p.detalhes} />
      <ChatCarteira classe={classe} />
    </>
  )
}

/** Análise › Ações (`views/investimentos.py`): cards de fundamentos, médias de valuation e confronto com o universo. */
export function AnaliseAcoes() {
  return <CarregaDados buscar={buscarAnaliseAcoes}>{(p) => <Conteudo p={p} titulo="📈 Ações" classe="acoes" />}</CarregaDados>
}

/** Análise › FIIs: cards de fundamentos, médias de valuation e confronto com o universo de FIIs. */
export function AnaliseFiis() {
  return <CarregaDados buscar={buscarAnaliseFiis}>{(p) => <Conteudo p={p} titulo="🏢 FIIs" classe="fiis" />}</CarregaDados>
}
