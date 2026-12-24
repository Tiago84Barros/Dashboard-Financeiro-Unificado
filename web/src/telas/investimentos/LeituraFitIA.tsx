import { useState } from "react"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { gerarLeituraFitIA } from "./api"
import { COR_TOM_IA as COR } from "./coresIA"
import type { AvisoCenarioIA, BotaoRelatoriosIA, LeituraFitIA as Leitura } from "./tipos"

// 🤖 Leitura de Portfolio Fit por LLM (etapa 4g6), como views/inteligencia_ativos_fit.py.
// O botão chama a LLM paga pela API, um ativo por vez; a API devolve os cartões prontos
// (core.inteligencia_ativos_detalhe.leitura_fit) e a tela só desenha. A leitura fica nesta
// tela, por ativo, como na sessão do Streamlit. Diferente do Streamlit, nada é gravado no
// servidor: nem a foto da leitura no histórico.

const suave = { color: "var(--texto-suave)" } as const
const borda = { borderColor: "var(--borda)" } as const

export function ListaFit({ titulo, itens, cor, vazio }: { titulo: string; itens: string[]; cor: string; vazio: string }) {
  return (
    <div className="mt-2">
      <div className="text-xs font-bold" style={{ color: cor }}>{titulo}</div>
      {itens.length > 0
        ? <ul className="list-disc space-y-0.5 pl-5 text-sm">{itens.map((x, i) => <li key={i}>{x}</li>)}</ul>
        : <p className="text-sm" style={suave}>{vazio}</p>}
    </div>
  )
}

/** Aviso de revisão do cenário (os sinais dos dados e, com a leitura, o que ela apontou). Só avisa: nada muda. */
export function AvisoCenario({ c }: { c: AvisoCenarioIA }) {
  return (
    <section role="status" className="rounded-lg border p-3" style={{ borderColor: COR.atencao, background: "var(--cartao)" }}>
      <div className="text-sm font-bold" style={{ color: COR.atencao }}>{c.frase}</div>
      <ListaFit titulo="Por quê" itens={c.motivos} cor="var(--texto)" vazio="" />
      <p className="mt-1.5 text-xs" style={suave}>{c.nota}</p>
    </section>
  )
}

function Caixa({ titulo, sub, cor, children }: { titulo: string; sub?: string; cor?: string; children: React.ReactNode }) {
  return (
    <section aria-label={titulo} className="rounded-lg border p-3"
             style={{ ...borda, ...(cor ? { borderColor: cor } : {}), background: "var(--cartao)" }}>
      <h5 className="text-sm font-bold">{titulo}</h5>
      {sub && <p className="text-xs" style={suave}>{sub}</p>}
      {children}
    </section>
  )
}

function Paragrafo({ titulo, texto, mudo }: { titulo: string; texto: string; mudo: boolean }) {
  return (
    <div className="mt-2">
      <div className="text-xs font-bold" style={suave}>{titulo}</div>
      <p className="text-sm leading-relaxed" style={mudo ? suave : undefined}>{texto}</p>
    </div>
  )
}

interface Props {
  ticker: string
  versao: string | null
  b: BotaoRelatoriosIA
  aviso: AvisoCenarioIA | null
  leitura: Leitura | undefined
  aoLer: (l: Leitura) => void
}

export function LeituraFitIA({ ticker, versao, b, aviso, leitura, aoLer }: Props) {
  const [rodando, setRodando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)

  const ler = async () => {
    if (!versao) return
    setRodando(true)
    setErro(null)
    try {
      aoLer(await gerarLeituraFitIA(ticker, versao))
    } catch (e) {
      setErro(e instanceof Error ? e.message : String(e))
    } finally {
      setRodando(false)
    }
  }

  // Com a leitura, o aviso de cenário é o dela (inclui o que a LLM apontou), como no Streamlit.
  const avisoAtual = leitura ? leitura.aviso_cenario : aviso
  return (
    <div className="space-y-3">
      {!versao ? null : !b.disponivel
        ? <p className="text-xs" style={suave}>{b.indisponivel}</p>
        : (
          <button type="button" disabled={rodando} onClick={ler}
                  className="rounded-lg border px-3 py-1.5 text-sm font-semibold disabled:opacity-60"
                  style={{ ...borda, background: "var(--cartao)" }}>
            {leitura ? b.botao_de_novo : b.botao}
          </button>
        )}
      {versao && b.aviso_ia && <p className="text-xs" style={suave}>{b.aviso_ia}</p>}
      {rodando && <p role="status" className="text-sm" style={suave}>⏳ {b.espera}</p>}
      {erro && <p role="alert" className="text-sm" style={{ color: "var(--cor-alerta)" }}>{erro}</p>}
      {avisoAtual && <AvisoCenario c={avisoAtual} />}
      {leitura && <Cartoes l={leitura} />}
    </div>
  )
}

function Cartoes({ l }: { l: Leitura }) {
  const v = l.validacao
  return (
    <div className="space-y-3" aria-label={l.titulo} role="group">
      {l.dimensoes && (
        <Caixa titulo={l.dimensoes.titulo} sub={l.dimensoes.sub}>
          <div className="mt-2 flex flex-wrap gap-2">
            {l.dimensoes.itens.map((d, i) => (
              <div key={i} className="min-w-[13rem] flex-1 rounded-md border p-2.5" style={borda}>
                <div className="text-xs font-bold" style={suave}>{d.rotulo}</div>
                <div className="text-base font-bold" style={{ color: COR[d.tom] }}>{d.nivel}</div>
                <p className="text-xs"><b>Fato:</b> {d.fato}</p>
                <p className="mt-1 text-xs" style={suave}><b>Interpretação:</b> {d.interpretacao}</p>
              </div>
            ))}
          </div>
        </Caixa>
      )}
      {l.conclusoes && (
        <Caixa titulo={l.conclusoes.titulo} sub={l.conclusoes.sub}>
          <div className="mt-2 overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr>{l.conclusoes.colunas.map((c) => (
                  <th key={c} className="border-b px-2 py-1.5 text-left text-xs" style={{ ...borda, ...suave }}>{c}</th>
                ))}</tr>
              </thead>
              <tbody>
                {l.conclusoes.linhas.length > 0
                  ? l.conclusoes.linhas.map((linha, i) => (
                    <tr key={i}>{linha.map((x, j) => (
                      <td key={j} className="border-b px-2 py-1.5 align-top" style={borda}>{x}</td>
                    ))}</tr>
                  ))
                  : (
                    <tr><td colSpan={l.conclusoes.colunas.length} className="px-2 py-1.5" style={suave}>
                      {l.conclusoes.vazio}
                    </td></tr>
                  )}
              </tbody>
            </table>
          </div>
        </Caixa>
      )}
      {l.leitura && (
        <Caixa titulo={l.leitura.titulo}>
          <p className="text-sm"><b>Tese:</b> {l.leitura.tese} · <b>Ação a considerar:</b> {l.leitura.acao}</p>
          <ListaFit titulo="Papel do ativo" itens={l.leitura.papeis} cor="var(--texto)" vazio={l.leitura.vazio} />
          {l.leitura.textos.map((t) => <Paragrafo key={t.titulo} {...t} />)}
          {l.leitura.listas.map((x) => (
            <ListaFit key={x.titulo} titulo={x.titulo} itens={x.itens} cor={COR[x.tom]} vazio={l.leitura!.vazio} />
          ))}
          {l.leitura.lacunas.length > 0 && (
            <ul className="mt-2 space-y-1 text-sm" aria-label="Lacunas de dado apontadas pela leitura"
                style={{ color: "var(--cor-alerta)" }}>
              {l.leitura.lacunas.map((x, i) => <li key={i}>⚠️ Portfolio Fit (leitura por LLM) — lacuna de dado: {x}</li>)}
            </ul>
          )}
        </Caixa>
      )}
      <Caixa titulo={v.titulo} cor={v.destaque ? COR[v.tom] : undefined}>
        <div className="font-bold" style={{ color: COR[v.tom] }}>{v.rotulo}</div>
        {v.divergencia && <Paragrafo {...v.divergencia} />}
        {v.numeros_sem_ancora && (
          <ListaFit titulo={v.numeros_sem_ancora.titulo} itens={v.numeros_sem_ancora.itens} cor={COR.ruim} vazio="" />
        )}
      </Caixa>
      <DetalhesTecnicos detalhes={l.detalhes} />
    </div>
  )
}
