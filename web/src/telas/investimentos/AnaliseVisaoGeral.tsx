import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { GraficoBarrasFaixa } from "@/kit/GraficoBarrasFaixa"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { TextoSimples } from "@/kit/TextoSimples"
import { moedaCompacta } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { buscarAnaliseVisaoGeral } from "./api"
import { AnaliseDesempenho } from "./AnaliseDesempenho"
import { ChatCarteiraGeral } from "./ChatCarteira"
import { EditorPrecoMedio } from "./EditorPrecoMedio"
import { AnalisePosicoes } from "./AnalisePosicoes"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { ValuationPortfolio } from "./ValuationPortfolio"
import type { BarraClasse, ChaveDestaque, LinhaDestaque, VisaoGeralInvest } from "./tipos"

const suave = { color: "var(--texto-suave)" }
const ORDEM_DESTAQUES: ChaveDestaque[] = ["valorizacao", "queda", "peso"]

function Destaque({ titulo, linhas }: { titulo: string; linhas: LinhaDestaque[] }) {
  return (
    <div className="rounded-md border p-3" style={{ background: "var(--cartao)", borderColor: "var(--borda)" }}>
      <h4 className="mb-2 text-sm font-semibold">{titulo}</h4>
      <ul aria-label={titulo} className="space-y-1 text-sm">
        {linhas.map((l, i) => (
          <li key={`${l.nome}-${i}`} className="flex items-baseline justify-between gap-2">
            <span className="truncate font-medium">{l.nome}</span>
            <span className="flex shrink-0 items-baseline gap-2">
              <span className="font-semibold" style={{ color: corDoTom(l.tom) }}>{l.selo}</span>
              <span className="text-xs" style={suave}>{l.valor}</span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

/** Lista de Concentração: ponto da classe (só na de classe), %, barra fina e rodapé. Sem `vazio`, lista vazia não diz nada (como no Streamlit). */
function ListaConcentracao({ titulo, linhas, vazio }: { titulo: string; linhas: BarraClasse[]; vazio?: string }) {
  return (
    <div>
      <h4 className="mb-2 text-sm font-semibold">{titulo}</h4>
      {linhas.length === 0 ? (vazio ? <p className="text-sm" style={suave}>{vazio}</p> : null) : (
        <ul aria-label={titulo} className="space-y-3 text-sm">
          {linhas.map((l) => (
            <li key={l.nome}>
              <div className="flex items-baseline justify-between gap-2">
                <span className="flex min-w-0 items-center gap-2">
                  {l.cor && <span aria-hidden className="inline-block h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: l.cor }} />}
                  <span className="truncate">{l.nome}</span>
                </span>
                <span className="font-semibold" style={{ color: corDoTom(l.tom) }}>{l.pct_texto}</span>
              </div>
              <div className="mt-1 h-1.5 rounded-full" style={{ background: "var(--borda)" }}>
                <div className="h-1.5 rounded-full" style={{ width: `${l.largura}%`, background: l.cor ?? corDoTom(l.tom) }} />
              </div>
              <div className="mt-0.5 text-right text-xs" style={suave}>{l.rodape}</div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Conteudo({ v }: { v: VisaoGeralInvest }) {
  return (
    <>
      <Avisos avisos={v.avisos} />
      {v.info_cotacoes && <div className="mt-3"><TextoSimples texto={v.info_cotacoes} /></div>}

      <Secao titulo="📋 Resumo do Portfólio">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {v.kpis.map((k, i) => (
            <KpiCard key={k.id} id={`analise-${k.id}`} titulo={k.titulo} valor={k.valor} detalhe={k.detalhe} tom={k.tom} atrasoMs={i * 40} />
          ))}
        </div>
        {v.classes.length > 0 && (
          <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {v.classes.map((c, i) => (
              <KpiCard key={c.id} id={`analise-${c.id}`} titulo={c.titulo} valor={c.valor} detalhe={c.detalhe} tom={c.tom}
                       cor={c.cor} atrasoMs={i * 40} />
            ))}
          </div>
        )}
      </Secao>
      {v.tem_posicoes && <><AnaliseDesempenho /><AnalisePosicoes /><ValuationPortfolio /><EditorPrecoMedio /></>}

      {v.info_sem_posicoes && <p className="mt-4 text-sm" style={{ color: "var(--cor-info)" }}>{v.info_sem_posicoes}</p>}

      {/* Como no Streamlit: o título sempre; o conteúdo só com posições. */}
      <Secao titulo="🏆 Destaques da Carteira">
        {v.destaques && (
          <div className="grid gap-4 md:grid-cols-3">
            {ORDEM_DESTAQUES.map((ch) => <Destaque key={ch} titulo={v.titulos_destaques[ch]} linhas={v.destaques![ch]} />)}
          </div>
        )}
      </Secao>

      {v.alertas_concentracao.length > 0 && (
        <Secao titulo="⚠️ Alertas de Concentração">
          <div className="space-y-2">
            {v.alertas_concentracao.map((a, i) => (
              <div key={i} role="note" aria-label={a.rotulo} className="rounded-r-md border-l-4 px-3 py-2 text-sm"
                   style={{ borderColor: corDoTom("alerta"), background: "var(--cartao)" }}>
                <div className="text-xs font-semibold uppercase tracking-wide" style={{ color: corDoTom("alerta") }}>{a.rotulo}</div>
                <div className="mt-0.5">{a.texto}</div>
              </div>
            ))}
          </div>
        </Secao>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <Secao titulo="🥧 Distribuição por Classe de Ativo">
          {v.distribuicao.length === 0
            ? <p className="text-sm" style={suave}>{v.vazios.alocacao}</p>
            : <GraficoPizza rotulo="Distribuição por classe de ativo" dados={v.distribuicao} />}
        </Secao>
        <Secao titulo="🏆 Top 15 Posições por Custo">
          {v.top15.length === 0
            ? <p className="text-sm" style={suave}>{v.vazios.posicoes}</p>
            : <GraficoBarrasFaixa rotulo="Top 15 posições por custo" dados={v.top15} formatarEixo={moedaCompacta} />}
        </Secao>
      </div>

      <Secao titulo="📊 Concentração">
        <div className="grid gap-6 md:grid-cols-2">
          <ListaConcentracao titulo="Por Classe de Ativo" linhas={v.concentracao_classe} />
          <ListaConcentracao titulo="Por Setor" linhas={v.concentracao_setor} vazio={v.vazios.setor} />
        </div>
      </Secao>

      {v.tem_posicoes && <ChatCarteiraGeral />}
      <DetalhesTecnicos detalhes={v.detalhes} />
    </>
  )
}

/** Análise › Visão Geral: resumo, destaques, alertas, distribuição e concentração (`views/investimentos.py`). */
export function AnaliseVisaoGeral() {
  return <CarregaDados buscar={buscarAnaliseVisaoGeral}>{(v) => <Conteudo v={v} />}</CarregaDados>
}
