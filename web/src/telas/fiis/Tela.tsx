import { useEffect, useRef, useState } from "react"
import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { FiltroFaixa, FiltroSelecao, useFiltroUrl } from "@/kit/Filtros"
import { useRespostaAtual } from "@/kit/useRespostaAtual"
import { numeroNaFaixa } from "@/lib/faixa"
import { useRota } from "@/lib/rota"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { buscarDisponiveisFii, type FiltrosFii } from "./api"
import { BuscaAtivoFii } from "./Busca"
import { AbaCarteiraFii } from "./Carteira"
import { useMemoriaCarteiraFii } from "./memoriaCarteira"
import { AbaRetrospectivaFii } from "./Retrospectiva"
import type { CardFii, DisponiveisFii, GrupoFii } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }

// Mesmas faixas do `st.slider` de views/fiis.py::_tab_ranking; a API valida as mesmas.
const DY = { min: 0, max: 20, passo: 0.5, padrao: 0 }
const PVP = { min: 0.5, max: 1.5, passo: 0.05, padrao: 1.3 }

// A faixa vem pronta do core (`fii_tela.faixa_do_score`); aqui só vira cor, como as classes fii-sc-*.
const COR_DA_FAIXA: Record<CardFii["faixa"], string> = {
  alto: "var(--cor-positivo)", medio: "var(--cor-alerta)", baixo: "var(--cor-negativo)",
}

/** "N fundo(s)", como o cabeçalho de categoria do Streamlit. */
const rotuloFundos = (n: number) => `${n} ${n === 1 ? "fundo" : "fundos"}`

function Metrica({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <div>
      <div className="text-[0.65rem] uppercase tracking-wide" style={suave}>{rotulo}</div>
      <div className="text-sm font-semibold">{valor}</div>
    </div>
  )
}

function Card({ c }: { c: CardFii }) {
  const { mudarParams } = useRota()
  const cor = COR_DA_FAIXA[c.faixa]
  return (
    <article data-testid={`card-${c.ticker}`} aria-label={`${c.ticker} — ${c.nome}`}
             className="rounded-lg border p-3" style={{ background: "var(--cartao)", ...borda }}>
      <div className="flex items-center gap-3">
        <span className="relative inline-flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-lg text-sm font-bold"
              style={{ background: "color-mix(in srgb, #5B8DEF 25%, var(--cartao))" }}>
          {c.ticker.slice(0, 1)}
          {c.logo && (
            <img src={c.logo} alt="" loading="lazy" className="absolute inset-0 h-full w-full bg-white object-contain"
                 onError={(e) => { e.currentTarget.style.display = "none" }} />
          )}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <span className="text-sm font-extrabold">{c.ticker}</span>
            <span data-testid={`score-${c.ticker}`} data-faixa={c.faixa} title="Score"
                  className="rounded-full px-2 py-0.5 text-[0.66rem] font-extrabold"
                  style={{ color: cor, background: `color-mix(in srgb, ${cor} 15%, transparent)` }}>
              {c.score}
            </span>
          </div>
          <div className="truncate text-sm" title={c.nome}>{c.nome}</div>
        </div>
      </div>
      <div className="mt-2 truncate text-xs" style={suave} title={c.categoria}>{c.categoria}</div>
      <div className="mt-2 grid grid-cols-3 gap-2">
        <Metrica rotulo="DY 12m" valor={c.dy} />
        <Metrica rotulo="P/VP" valor={c.pvp} />
        <Metrica rotulo="Liquidez" valor={c.liquidez} />
      </div>
      {/* Como o botão "Analisar" do card no Streamlit: leva à aba 🔎 Busca de ativo com o FII escolhido. */}
      <button type="button" onClick={() => mudarParams({ aba: "busca", ticker: c.ticker })}
              aria-label={`Analisar ${c.ticker}`}
              className="mt-3 w-full rounded-md border px-3 py-1.5 text-xs font-semibold" style={{ ...borda, color: "var(--texto)" }}>
        Analisar
      </button>
    </article>
  )
}

function Grupo({ g }: { g: GrupoFii }) {
  return (
    <section aria-label={g.titulo} className="space-y-2">
      <div className="flex items-baseline justify-between border-b pb-1" style={borda}>
        <h4 className="font-semibold">{g.titulo}</h4>
        <span className="text-xs" style={suave}>{rotuloFundos(g.total)}</span>
      </div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {g.cards.map((c) => <Card key={c.ticker} c={c} />)}
      </div>
    </section>
  )
}

/** Lista filtrada: avisos, contagem, cards por categoria e "Mostrar mais", todos da mesma resposta. */
function Lista({ d: inicial, filtros, aoResponder }: {
  d: DisponiveisFii; filtros: FiltrosFii; aoResponder: (d: DisponiveisFii) => void
}) {
  const [d, trocar] = useRespostaAtual(inicial)
  const [carregando, setCarregando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  // Resposta que chega depois de a lista sair da tela (filtro novo) não sobe.
  const viva = useRef(true)
  useEffect(() => {
    viva.current = true
    return () => { viva.current = false }
  }, [])
  useEffect(() => { aoResponder(d) }, [d, aoResponder])

  const mostrarMais = () => {
    setCarregando(true)
    setErro(null)
    buscarDisponiveisFii({ ...filtros, limite: d.limite + d.pagina })
      .then((nova) => { if (viva.current) trocar(nova) })
      .catch((e: unknown) => { if (viva.current) setErro(e instanceof Error ? e.message : String(e)) })
      .finally(() => { if (viva.current) setCarregando(false) })
  }

  return (
    <div className="space-y-4">
      <Avisos avisos={d.avisos} />
      {d.vazio ? <p style={suave}>{d.vazio}</p> : (
        <>
          {d.contagem && (
            <p className="text-xs" role={d.grupos.length ? undefined : "status"}
               style={d.grupos.length ? suave : { color: "var(--cor-alerta)" }}>
              {d.contagem}
            </p>
          )}
          <div className="space-y-5">
            {d.grupos.map((g) => <Grupo key={g.titulo} g={g} />)}
          </div>
          {d.restantes > 0 && (
            <button type="button" onClick={mostrarMais} disabled={carregando}
                    className="w-full rounded-md border px-3 py-2 text-sm" style={{ ...borda, background: "var(--cartao)" }}>
              {carregando ? "Carregando…" : `Mostrar mais FIIs (${d.restantes} restantes)`}
            </button>
          )}
          {erro && <p role="alert" style={{ color: "var(--cor-negativo)" }}>Não foi possível carregar: {erro}</p>}
        </>
      )}
      <div className="space-y-1 text-xs" style={suave}>
        {d.rodape && <p>{d.rodape}</p>}
        <p>{d.aviso_escala}</p>
      </div>
      <DetalhesTecnicos detalhes={d.detalhes} />
    </div>
  )
}

function Cabecalho({ d }: { d: DisponiveisFii }) {
  return (
    <header>
      <h2 className="text-xl font-semibold">{d.titulo}</h2>
      <p className="text-sm" style={suave}>{d.subtitulo}</p>
      <div className="mt-2 flex flex-wrap gap-2 text-xs">
        {d.metadados.filter((m) => m.valor).map((m) => (
          <span key={m.rotulo} className="rounded-full border px-3 py-1" style={borda}>
            {m.rotulo}: <strong>{m.valor}</strong>
          </span>
        ))}
      </div>
      <p className="mt-2 text-xs" style={suave}>{d.legenda}</p>
      <p className="mt-1 text-xs" style={suave}>{d.nota}</p>
      {d.aprovado && (
        <p role="status" className="mt-3 rounded-md border px-3 py-2 text-sm"
           style={{ borderColor: "var(--cor-positivo)", color: "var(--cor-positivo)" }}>
          {d.aprovado}
        </p>
      )}
    </header>
  )
}

/**
 * Aba 📋 FIIs Disponíveis (etapa 7a), com os filtros na URL e "Mostrar mais". Opções de filtro ficam da última
 * resposta enquanto um filtro novo carrega.
 */
function Disponiveis({ base, aoResponder }: { base: DisponiveisFii | null; aoResponder: (d: DisponiveisFii) => void }) {
  const [categoriaUrl] = useFiltroUrl("categoria", "")
  const [tipoUrl] = useFiltroUrl("tipo", "")
  const [dyUrl] = useFiltroUrl("dy_min", "")
  const [pvpUrl] = useFiltroUrl("pvp_max", "")
  // Opção que não existe mais no universo vale "todas", como o seletor mostra.
  const categoria = base && !base.filtros.categorias.includes(categoriaUrl) ? "" : categoriaUrl
  const tipo = base && !base.filtros.tipos.includes(tipoUrl) ? "" : tipoUrl
  const filtros: FiltrosFii = {
    categoria: categoria || undefined,
    tipo: tipo || undefined,
    dy_min: numeroNaFaixa(dyUrl, DY.min, DY.max) ?? DY.padrao,
    pvp_max: numeroNaFaixa(pvpUrl, PVP.min, PVP.max) ?? PVP.padrao,
  }
  const chave = JSON.stringify(filtros)

  return (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold">📋 FIIs Disponíveis</h3>
      {base && !base.vazio && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <FiltroSelecao nome="categoria" rotulo="Categoria" padrao=""
                         opcoes={[{ valor: "", rotulo: "(todas)" }, ...base.filtros.categorias.map((c) => ({ valor: c, rotulo: c }))]} />
          <FiltroSelecao nome="tipo" rotulo="Tipo" padrao=""
                         opcoes={[{ valor: "", rotulo: "(todos)" }, ...base.filtros.tipos.map((t) => ({ valor: t, rotulo: t }))]} />
          <FiltroFaixa nome="dy_min" rotulo="DY 12m mín. (%)" {...DY} casas={1} />
          <FiltroFaixa nome="pvp_max" rotulo="P/VP máx." {...PVP} />
          <p className="text-xs sm:col-span-2 lg:col-span-4" style={suave}>
            Tipo: tijolo=imóveis · papel=CRI · fof=cotas de FII · híbrido
          </p>
        </div>
      )}
      <CarregaDados buscar={() => buscarDisponiveisFii(filtros)} chave={chave}>
        {(d) => <Lista d={d} filtros={filtros} aoResponder={aoResponder} />}
      </CarregaDados>
    </div>
  )
}

/**
 * Tela 🏬 Seleção de FIIs: só leitura. Cabeçalho comum e as abas 📋 FIIs Disponíveis (7a), 🔎 Busca de ativo (7b)
 * 💼 Carteira-modelo (7c1, 7c2) e 📈 Retrospectiva (7d);
 * a aba escolhida fica na URL (`?aba=`), e o FII da busca em `?ticker=`.
 */
export function TelaFiis() {
  const [base, setBase] = useState<DisponiveisFii | null>(null)
  // A carteira montada fica aqui, acima das abas: `Abas` desmonta a aba inativa.
  const carteira = useMemoriaCarteiraFii()
  const { params } = useRota()
  const aba = params.get("aba")
  const foraDaLista = aba === "busca" || aba === "retrospectiva"
  // Quem abre direto na Busca ou na Retrospectiva também vê o cabeçalho (data-base, universo): uma leitura com os filtros padrão.
  useEffect(() => {
    if (!foraDaLista || base) return
    let viva = true
    buscarDisponiveisFii({ dy_min: DY.padrao, pvp_max: PVP.padrao })
      .then((d) => { if (viva) setBase(d) })
      .catch(() => { /* cada aba nomeia as próprias falhas; sem cabeçalho, a tela segue */ })
    return () => { viva = false }
  }, [foraDaLista, base])

  return (
    <div className="space-y-4">
      {aba === "carteira" ? <h2 className="text-xl font-semibold">Seleção de FIIs</h2> : base && <Cabecalho d={base} />}
      <Abas rotulo="Seleção de FIIs" abas={[
        { id: "disponiveis", rotulo: "📋 FIIs Disponíveis", conteudo: <Disponiveis base={base} aoResponder={setBase} /> },
        { id: "busca", rotulo: "🔎 Busca de ativo", conteudo: <BuscaAtivoFii /> },
        { id: "carteira", rotulo: "💼 Carteira-modelo", conteudo: <AbaCarteiraFii mem={carteira} /> },
        { id: "retrospectiva", rotulo: "📈 Retrospectiva", conteudo: <AbaRetrospectivaFii mem={carteira} /> },
      ]} />
    </div>
  )
}
