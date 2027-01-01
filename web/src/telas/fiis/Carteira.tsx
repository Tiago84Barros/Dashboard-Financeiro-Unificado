import { AcoesPortfolio } from "@/kit/AcoesPortfolio"
import { GloboEmpresas } from "@/kit/GloboEmpresas"
import { ProgressoPortfolio } from "@/kit/ProgressoPortfolio"
import { Avisos } from "@/kit/Avisos"
import { FalhaAoCarregar } from "@/kit/CarregaDados"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { casasFixas, moeda, valido } from "@/lib/format"
import { useState } from "react"
import { useDados } from "@/hooks/useDados"
import { HistoricoCarteiraPadrao } from "@/telas/configuracoes/HistoricoCarteiraPadrao"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { NotaDivisao } from "@/telas/investimentos/NotaDivisao"
import { buscarAporteLiquidez, buscarCarteiraSpec } from "./api"
import { Entrada } from "./Entrada"
import { ExplicacaoCarteira } from "./ExplicacaoCarteira"
import { SalvarCarteiraFii } from "./SalvarCarteiraFii"
import type { MemoriaAporte, MemoriaCarteiraFii } from "./memoriaCarteira"
import { comandoEstudo, mensagemDe } from "./montagemCarteira"
import type { AporteLiquidez, CompraAporte, FundoEstudo, MontagemEstudo } from "./tipos"

// Aba 💼 Carteira-modelo: uma carteira só, a de até 10 fundos, sem critério para ajustar. A API
// monta com a mesma regra do Streamlit e devolve tudo pronto, inclusive o id da carteira guardada
// para o 💾 Salvar carteira-modelo (SalvarCarteiraFii.tsx), o único POST desta aba além do
// histórico de versões. O método e os limites ficam recolhidos em "Detalhe técnico".
// A montagem mora em `useMemoriaCarteiraFii` (memoriaCarteira.ts), chamado pela tela acima
// das abas: `Abas` desmonta a aba inativa, e a carteira montada tem de sobreviver à troca.


const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const botao = { background: "var(--cor-info)", color: "var(--cartao)" }

const COR_STATUS: Record<string, string> = {
  completa: "var(--cor-positivo)", incompleta: "var(--cor-alerta)", inviavel: "var(--cor-negativo)",
}

const pct1 = (v: number | null | undefined) => (valido(v) ? `${casasFixas(100 * v, 1)}%` : "N/D")

const colunasEstudo: Coluna<FundoEstudo>[] = [
  { chave: "posicao", rotulo: "Ordem", valor: (l) => l.posicao, formatar: (v) => String(v) },
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "nome", rotulo: "Nome", valor: (l) => l.nome || "—" },
  { chave: "tipo", rotulo: "Tipo", valor: (l) => l.tipo },
  { chave: "segmento", rotulo: "Segmento", valor: (l) => l.segmento || "sem dado" },
  { chave: "dy", rotulo: "Dividendo 12 meses", valor: (l) => l.dy_12m, formatar: (v) => pct1(typeof v === "number" ? v : null) },
  { chave: "pvp", rotulo: "P/VP", valor: (l) => l.pvp, formatar: (v) => (typeof v === "number" ? casasFixas(v, 2) : "N/D") },
  { chave: "meses", rotulo: "Meses com renda", valor: (l) => l.meses_com_renda, formatar: (v) => String(v) },
  { chave: "peso", rotulo: "Peso-alvo (%)", valor: (l) => l.peso, formatar: (v) => pct1(typeof v === "number" ? v : null) },
]

/** O topo do resultado: falha de leitura, avisos e o vazio. */
function Situacao({ m }: { m: MontagemEstudo }) {
  return (
    <>
      {m.falha && (
        <div role="alert" className="rounded-lg border p-3" style={{ ...caixa, color: "var(--cor-negativo)" }}>
          <p className="font-semibold">{m.falha.titulo}</p>
          <TextoSimples texto={m.falha.texto} />
        </div>
      )}
      <Avisos avisos={m.avisos} />
      {!m.resultado && !m.falha && m.avisos.length === 0 && (
        <p role="status" className="text-sm" style={suave}>Sem dados para mostrar agora.</p>
      )}
    </>
  )
}

/** O cartão com a borda da cor da situação: completa, incompleta ou inviável. */
function CartaoStatus({ t }: { t: NonNullable<MontagemEstudo["textos"]> }) {
  return (
    <div className="rounded-lg border p-3 text-sm" data-testid="status-carteira"
         style={{ ...caixa, borderLeft: `4px solid ${COR_STATUS[t.status] ?? "var(--borda)"}` }}>
      <p><strong style={{ color: COR_STATUS[t.status] }}>{t.rotulo_status}</strong>
        {t.texto_status && <>{t.status === "completa" ? ": " : ". "}{t.texto_status}</>}</p>
      {t.lista_status.length > 0 && (
        <ul className="mt-2 list-disc pl-5">{t.lista_status.map((x, i) => <li key={i}>{x}</li>)}</ul>
      )}
    </div>
  )
}

function Resultado({ m, mem, aoSalvar }: { m: MontagemEstudo; mem: MemoriaAporte; aoSalvar: () => void }) {
  const { resultado: r, textos: t } = m
  return (
    <div className="space-y-4">
      <Situacao m={m} />
      {r && t && (
        <>
          <h3 className="text-lg font-semibold">Resultado</h3>
          <div style={suave}><TextoSimples texto={t.cabecalho} /></div>
          <CartaoStatus t={t} />
          {m.gravacao && <SalvarCarteiraFii key={m.gravacao.execucao} g={m.gravacao} aoSalvar={aoSalvar} />}
          {r.explicacao && <ExplicacaoCarteira e={r.explicacao} />}
          {r.carteira.length > 0 && (
            <>
              <h4 className="font-semibold">A carteira em números</h4>
              <Tabela rotulo="Carteira de FIIs" colunas={colunasEstudo} linhas={r.carteira} idLinha={(l) => l.ticker} />
              {t.revisao && <div style={suave}><TextoSimples texto={t.revisao} /></div>}
              <p className="text-xs" style={suave}>{m.nota_salvar}</p>
              <Aporte pesos={r.pesos} mem={mem} />
            </>
          )}
        </>
      )}
      <DetalhesTecnicos detalhes={m.detalhes} />
    </div>
  )
}

const colunasAporte: Coluna<CompraAporte>[] = [
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "valor", rotulo: "Comprar (R$)", valor: (l) => l.valor, formatar: (v) => moeda(typeof v === "number" ? v : null) },
  { chave: "posicao_atual", rotulo: "Posição atual (R$)", valor: (l) => l.posicao_atual,
    formatar: (v) => moeda(typeof v === "number" ? v : null) },
  { chave: "preco", rotulo: "Preço da posição", valor: (l) => l.preco_da_posicao },
  { chave: "peso_atual", rotulo: "Peso atual (%)", valor: (l) => l.peso_atual, formatar: (v) => pct1(typeof v === "number" ? v : null) },
  { chave: "peso_depois", rotulo: "Peso depois (%)", valor: (l) => l.peso_depois, formatar: (v) => pct1(typeof v === "number" ? v : null) },
  { chave: "peso_alvo", rotulo: "Peso-alvo (%)", valor: (l) => l.peso_alvo, formatar: (v) => pct1(typeof v === "number" ? v : null) },
]

/** Sugestão de aporte para a carteira desta montagem: só compras, nada é vendido. */
function Aporte({ pesos, mem }: { pesos: Record<string, number>; mem: MemoriaAporte }) {
  const { valorAporte: valor, setValorAporte: setValor, aporte: estado, setAporte: setEstado } = mem
  const sugerir = () => {
    if (valor === "") return
    const vale = mem.novaRodadaAporte()
    const enviado = valor
    setEstado({ tipo: "rodando" })
    buscarAporteLiquidez(pesos, enviado).then(
      (a) => { if (vale()) setEstado({ tipo: "pronto", a, valor: enviado }) },
      (e: unknown) => { if (vale()) setEstado({ tipo: "erro", mensagem: mensagemDe(e) }) },
    )
  }
  return (
    <section className="space-y-3 border-t pt-4" style={borda}>
      <p className="text-sm"><strong>Sugestão de aporte</strong> <span style={suave}>(só compras; nada é vendido)</span></p>
      <div className="flex flex-wrap items-end gap-3">
        <Entrada rotulo="Valor do aporte (R$)" valor={valor} min={0} max={1e12} passo={100} mudar={setValor} />
        <button type="button" onClick={sugerir} disabled={valor === "" || estado.tipo === "rodando"}
                className="rounded-md px-4 py-2 text-sm font-semibold disabled:opacity-60" style={botao}>
          Sugerir aporte
        </button>
      </div>
      {estado.tipo === "pronto" && estado.valor !== valor && (
        <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>
          O valor mudou desde a última sugestão; clique no botão para atualizá-la.
        </p>
      )}
      {estado.tipo === "ocioso" && (
        <p className="text-xs" style={suave}>Informe um valor e clique em Sugerir aporte para ver como reparti-lo.</p>
      )}
      {estado.tipo === "rodando" && <p role="status" className="text-sm" style={suave}>Calculando o aporte…</p>}
      {estado.tipo === "erro" && <p role="alert" style={{ color: "var(--cor-negativo)" }}>{estado.mensagem}</p>}
      {estado.tipo === "pronto" && <ResultadoAporte a={estado.a} />}
    </section>
  )
}

function ResultadoAporte({ a }: { a: AporteLiquidez }) {
  return (
    <div className="space-y-2">
      {a.motivo && <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>{a.motivo}</p>}
      {a.avisos.map((x, i) => <p key={i} className="text-xs" style={suave}>{x}</p>)}
      {a.aviso_cotacao && <div style={{ color: "var(--cor-alerta)" }}><TextoSimples texto={a.aviso_cotacao} /></div>}
      {a.compras.length > 0 && (
        <Tabela rotulo="Sugestão de aporte" colunas={colunasAporte} linhas={a.compras} idLinha={(l) => l.ticker} />
      )}
      {a.mantidos_fora && <p className="text-xs" style={suave}>{a.mantidos_fora}</p>}
    </div>
  )
}

/**
 * Aba 💼 Carteira-modelo da Seleção de FIIs: a carteira de até 10 fundos.
 *
 * O título, os botões e o globo aparecem na hora: gerar não depende da especificação, que só traz
 * o nome da carteira, o "Detalhe técnico" e os limites dos campos.
 */
export function AbaCarteiraFii({ mem }: { mem: MemoriaCarteiraFii }) {
  const { estado: base, recarregar } = useDados(buscarCarteiraSpec, "carteira")
  // Salvar troca a versão ativa: o histórico abaixo relê a lista.
  const [salvas, setSalvas] = useState(0)
  const aoSalvar = () => setSalvas((n) => n + 1)
  const [opcoes, setOpcoes] = useState(false)

  const spec = base.tipo === "ok" ? base.dados : null
  const { execucao } = mem.estudo
  const comando = comandoEstudo(mem)
  const selecionadas = execucao.tipo === "pronto" ? execucao.m.resultado?.carteira : undefined

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">🚀 Criação de Portfólio</h2>
      <NotaDivisao mercado="fii" />
      {spec && <h3 className="font-semibold">{spec.estudo.subtitulo}</h3>}
      {base.tipo === "erro" && <FalhaAoCarregar mensagem={base.mensagem} recarregar={recarregar} />}
      <AcoesPortfolio gerar={comando.gerar} bloqueado={comando.bloqueado} opcoes={opcoes} setOpcoes={setOpcoes} />
      {spec && opcoes && <DetalhesTecnicos detalhes={spec.detalhes} />}
      <div>
        {execucao.tipo === "rodando" && <ProgressoPortfolio modo="fiis" chave={execucao.chave} nota="Montando a carteira…" />}
        <GloboEmpresas mercado="fiis" fase={execucao.tipo} selecionadas={selecionadas} />
        {execucao.tipo === "erro" && <p role="alert" style={{ color: "var(--cor-negativo)" }}>{execucao.mensagem}</p>}
        {execucao.tipo === "pronto" && <Resultado m={execucao.m} mem={mem.estudo} aoSalvar={aoSalvar} />}
      </div>
      {spec && opcoes && <HistoricoCarteiraPadrao key={salvas} classe="fii" aoRestaurar={() => {
        mem.estudo.novaRodada()
        mem.estudo.setExecucao({ tipo: "ocioso" })
      }} />}
    </div>
  )
}
