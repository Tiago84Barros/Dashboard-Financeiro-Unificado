import { AcoesPortfolio } from "@/kit/AcoesPortfolio"
import { GloboEmpresas } from "@/kit/GloboEmpresas"
import { ProgressoPortfolio } from "@/kit/ProgressoPortfolio"
import { Avisos } from "@/kit/Avisos"
import { Carregando, FalhaAoCarregar } from "@/kit/CarregaDados"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { casasFixas, moeda, valido } from "@/lib/format"
import { useState, type ReactNode } from "react"
import { useDados } from "@/hooks/useDados"
import { HistoricoCarteiraPadrao } from "@/telas/configuracoes/HistoricoCarteiraPadrao"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import { NotaDivisao } from "@/telas/investimentos/NotaDivisao"
import { buscarAporteLiquidez, buscarCarteiraSpec, buscarSpecIntegrada } from "./api"
import { PainelIntegrada, ResultadoIntegrada, type PainelFii } from "./CarteiraIntegrada"
import { Entrada } from "./Entrada"
import { SalvarCarteiraFii } from "./SalvarCarteiraFii"
import type { Campo, MemoriaAporte, MemoriaCarteiraFii } from "./memoriaCarteira"
import { assinatura, comandoEstudo, comandoIntegrada, comandoLiquidez, mensagemDe, temVazio, type Comando } from "./montagemCarteira"
import type {
  AporteLiquidez, CarteiraSpec, CompraAporte, ControleCarteira, ExcluidoCarteira, FundoCarteira,
  FundoEstudo, MontagemEstudo, MontagemLiquidez, PuladoPorTeto,
} from "./tipos"

// Aba 💼 Carteira-modelo: seletor "Método de criação" e o modo "Diversificada por liquidez"
// (etapa 7c1) e o modo "Lista do estudo (10 fundos)", sem critério para ajustar; o modo "Seleção integrada" (7c2) mora em CarteiraIntegrada.tsx. Os critérios
// vão na URL de um GET, a API monta com a mesma regra do Streamlit e devolve tudo pronto,
// inclusive o id da carteira guardada para o 💾 Salvar carteira-modelo (SalvarCarteiraFii.tsx),
// o único POST desta aba além do histórico de versões.
// A montagem mora em `useMemoriaCarteiraFii` (memoriaCarteira.ts), chamado pela tela acima
// das abas: `Abas` desmonta a aba inativa, e a carteira montada tem de sobreviver à troca.


const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const botao = { background: "var(--cor-info)", color: "var(--cartao)" }

const CRITERIOS: { chave: string; rotulo: string; passo: number; ajuda?: string }[] = [
  { chave: "n_alvo", rotulo: "Quantidade-alvo de fundos", passo: 1,
    ajuda: "Pesos-alvo iguais: cada fundo recebe 1/N da carteira." },
  { chave: "liquidez_mi", rotulo: "Liquidez mínima (R$ milhões por dia)", passo: 0.1 },
  { chave: "historico", rotulo: "Histórico mínimo (meses)", passo: 1 },
]

const COR_STATUS: Record<string, string> = {
  completa: "var(--cor-positivo)", incompleta: "var(--cor-alerta)", inviavel: "var(--cor-negativo)",
}

/** Fração como "12%" (meio-par, como o `:.0f` do Streamlit); null vira "—". */
const pctInteiro = (v: number | null | undefined) => (valido(v) ? `${casasFixas(100 * v, 0)}%` : "—")
const pct1 = (v: number | null | undefined) => (valido(v) ? `${casasFixas(100 * v, 1)}%` : "N/D")

function PainelLiquidez({ spec, mem, opcoes }: PainelFii & { spec: CarteiraSpec }) {
  const { execucao } = mem
  const valores = mem.valores ?? spec.padrao
  const mudar = (chave: string, v: Campo) => mem.setValores((atual) => ({ ...(atual ?? spec.padrao), [chave]: v }))
  const incompletos = temVazio(valores)
  const alterados = execucao.tipo === "pronto" && execucao.enviados !== assinatura(valores)
  const [tetoMin, tetoMax] = spec.limites.teto

  return (
    <div className="space-y-4">
      {opcoes && (
        <div className="space-y-4">
          <div className="rounded-lg border p-4" style={{ ...caixa, borderLeft: "4px solid #00C896" }}>
            <h3 className="mb-2 font-semibold">{spec.metodo_nome}</h3>
            <TextoSimples texto={spec.texto_metodo} />
          </div>
          <div className="rounded-lg border p-3" style={{ ...caixa, color: "var(--cor-info)" }}>
            <TextoSimples texto={spec.o_que_nao_faz} />
          </div>

          <fieldset className="rounded-lg border p-4" style={caixa}>
            <legend className="px-1 text-sm">
              <strong>Critérios operacionais</strong> <span style={suave}>(decidem quem pode entrar, não o retorno)</span>
            </legend>
            <div className="grid gap-3 sm:grid-cols-3">
              {CRITERIOS.map((c) => {
                const [min, max] = spec.limites[c.chave]
                return <Entrada key={c.chave} rotulo={c.rotulo} valor={valores[c.chave]} min={min} max={max}
                                passo={c.passo} ajuda={c.ajuda} mudar={(v) => mudar(c.chave, v)} />
              })}
            </div>
            <p className="mt-4 text-sm"><strong>Tetos de concentração</strong> <span style={suave}>(% da carteira)</span></p>
            <div className="mt-2 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
              {spec.tetos.map((t) => (
                <Entrada key={t.campo} rotulo={t.rotulo} valor={valores[t.campo]} min={tetoMin} max={tetoMax}
                         passo={1} mudar={(v) => mudar(t.campo, v)} />
              ))}
            </div>
          </fieldset>
        </div>
      )}
      {incompletos && <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>Preencha todos os critérios para montar.</p>}
      {alterados && (
        <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>
          Os critérios mudaram desde a última montagem. A carteira abaixo ainda é a anterior; clique no botão para atualizá-la.
        </p>
      )}
    </div>
  )
}

function PainelEstudo({ spec, opcoes }: { spec: CarteiraSpec; opcoes: boolean }) {
  if (!opcoes) return null
  return (
    <div className="space-y-4">
      <div className="rounded-lg border p-4" style={{ ...caixa, borderLeft: "4px solid #00C896" }}>
        <h3 className="mb-2 font-semibold">{spec.estudo.metodo_nome}</h3>
        <p className="mb-2 text-sm font-medium">{spec.estudo.subtitulo}</p>
        <TextoSimples texto={spec.estudo.texto_metodo} />
      </div>
      <LimitesEstudo limites={spec.estudo.limites} />
    </div>
  )
}

const LimitesEstudo = ({ limites }: { limites: string[] }) => (
  <ul className="list-disc rounded-lg border p-3 pl-8 text-sm" style={{ ...caixa, color: "var(--cor-info)" }}>
    {limites.map((x) => <li key={x}>{x}</li>)}
  </ul>
)

const colunasCarteira: Coluna<FundoCarteira>[] = [
  { chave: "posicao", rotulo: "Posição na fila", valor: (l) => l.posicao, formatar: (v) => String(v) },
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "nome", rotulo: "Nome", valor: (l) => l.nome || "—" },
  { chave: "tipo", rotulo: "Tipo", valor: (l) => l.tipo || "sem dado" },
  { chave: "segmento", rotulo: "Segmento", valor: (l) => l.segmento || "sem dado" },
  { chave: "administrador", rotulo: "Administrador", valor: (l) => l.administrador || "sem dado" },
  { chave: "liquidez", rotulo: "Liquidez (R$ mi/dia)", valor: (l) => l.liquidez / 1e6,
    formatar: (v) => (typeof v === "number" ? casasFixas(v, 2) : "N/D") },
  { chave: "origem", rotulo: "Origem da liquidez", valor: (l) => l.origem_liquidez || "não informada" },
  { chave: "peso", rotulo: "Peso-alvo (%)", valor: (l) => l.peso, formatar: (v) => pct1(typeof v === "number" ? v : null) },
]

const colunasControles: Coluna<ControleCarteira>[] = [
  { chave: "controle", rotulo: "Controle", valor: (l) => l.rotulo },
  { chave: "teto", rotulo: "Teto", valor: (l) => pctInteiro(l.teto), alinhar: "dir" },
  { chave: "situacao", rotulo: "Situação", valor: (l) => l.situacao },
  { chave: "cobertura", rotulo: "Cobertura", valor: (l) => pctInteiro(l.cobertura), alinhar: "dir" },
  { chave: "cobertura_carteira", rotulo: "Cobertura na carteira", valor: (l) => pctInteiro(l.cobertura_carteira),
    alinhar: "dir" },
  { chave: "observacao", rotulo: "Observação", valor: (l) => l.motivo || "" },
]

const colunasPulados: Coluna<PuladoPorTeto>[] = [
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "motivo", rotulo: "Motivo", valor: (l) => l.motivo },
  { chave: "liquidez", rotulo: "Liquidez (R$ mi/dia)", valor: (l) => l.liquidez / 1e6,
    formatar: (v) => (typeof v === "number" ? casasFixas(v, 2) : "N/D") },
]

const colunasExcluidos: Coluna<ExcluidoCarteira>[] = [
  { chave: "ticker", rotulo: "Ticker", valor: (l) => l.ticker },
  { chave: "motivo", rotulo: "Motivo", valor: (l) => l.motivo },
]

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

/** O topo comum dos modos com lista-alvo: falha de leitura, avisos e o vazio. */
function Situacao({ m }: { m: MontagemLiquidez | MontagemEstudo }) {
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
function CartaoStatus({ t, rodape }: { t: NonNullable<MontagemEstudo["textos"]>; rodape?: string | null }) {
  return (
    <div className="rounded-lg border p-3 text-sm" data-testid="status-carteira"
         style={{ ...caixa, borderLeft: `4px solid ${COR_STATUS[t.status] ?? "var(--borda)"}` }}>
      <p><strong style={{ color: COR_STATUS[t.status] }}>{t.rotulo_status}</strong>
        {t.texto_status && <>{t.status === "completa" ? ": " : ". "}{t.texto_status}</>}</p>
      {t.lista_status.length > 0 && (
        <ul className="mt-2 list-disc pl-5">{t.lista_status.map((x, i) => <li key={i}>{x}</li>)}</ul>
      )}
      {rodape && <p className="mt-2">{rodape}</p>}
    </div>
  )
}

function ResultadoEstudo({ m, limites, mem, aoSalvar }: {
  m: MontagemEstudo; limites: string[]; mem: MemoriaAporte; aoSalvar: () => void
}) {
  const { resultado: r, textos: t } = m
  return (
    <div className="space-y-4">
      <Situacao m={m} />
      {r && t && (
        <>
          <h3 className="text-lg font-semibold">Resultado</h3>
          <div style={suave}><TextoSimples texto={t.cabecalho} /></div>
          <CartaoStatus t={t} />
          <LimitesEstudo limites={limites} />
          {m.gravacao && <SalvarCarteiraFii key={m.gravacao.execucao} g={m.gravacao} aoSalvar={aoSalvar} />}
          {r.carteira.length > 0 && (
            <>
              <Tabela rotulo="Lista do estudo" colunas={colunasEstudo} linhas={r.carteira} idLinha={(l) => l.ticker} />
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

function Resultado({ m, mem, aoSalvar }: { m: MontagemLiquidez; mem: MemoriaCarteiraFii; aoSalvar: () => void }) {
  const r = m.resultado
  const t = m.textos
  return (
    <div className="space-y-4">
      <Situacao m={m} />
      {r && t && (
        <>
          <h3 className="text-lg font-semibold">Resultado</h3>
          <div style={suave}><TextoSimples texto={t.cabecalho} /></div>
          {t.aviso_medida && <p className="text-sm" style={{ color: "var(--cor-alerta)" }}>⚠️ {t.aviso_medida}</p>}
          <CartaoStatus t={t} rodape={t.rodape_status} />
          <Avisos avisos={t.outros_avisos} />
          {m.gravacao && <SalvarCarteiraFii key={m.gravacao.execucao} g={m.gravacao} aoSalvar={aoSalvar} />}
          {r.carteira.length > 0 && (
            <>
              <Tabela rotulo="Carteira por liquidez" colunas={colunasCarteira} linhas={r.carteira}
                      idLinha={(l) => l.ticker} />
              {t.revisao && <div style={suave}><TextoSimples texto={t.revisao} /></div>}
              <p className="text-xs" style={suave}>{m.nota_salvar}</p>
            </>
          )}
          <h4 className="font-semibold">Controles de concentração</h4>
          <Tabela rotulo="Controles de concentração" colunas={colunasControles} linhas={r.controles}
                  idLinha={(l) => l.chave} />
          {t.sem_dados && <p className="text-xs" style={suave}>{t.sem_dados}</p>}
          {r.pulados_por_teto.length > 0 && (
            <details className="rounded-lg border p-3" style={caixa}>
              <summary className="cursor-pointer text-sm">Pulados por teto ({r.pulados_por_teto.length})</summary>
              <div className="mt-2">
                <Tabela rotulo="Pulados por teto" colunas={colunasPulados} linhas={r.pulados_por_teto}
                        idLinha={(l) => l.ticker} />
              </div>
            </details>
          )}
          {/* Os filtros do universo só aparecem quando ninguém passou: aí explicam o vazio. */}
          {r.carteira.length === 0 && r.excluidos.length > 0 && (
            <details className="rounded-lg border p-3" style={caixa}>
              <summary className="cursor-pointer text-sm">Fora dos critérios operacionais ({r.excluidos.length})</summary>
              <div className="mt-2">
                <Tabela rotulo="Fora dos critérios operacionais" colunas={colunasExcluidos} linhas={r.excluidos}
                        idLinha={(l) => l.ticker} />
              </div>
            </details>
          )}
          {Object.keys(r.pesos).length > 0 && <Aporte pesos={r.pesos} mem={mem} />}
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

/** Sugestão de aporte para a lista-alvo desta montagem: só compras, nada é vendido. */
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
 * Aba 💼 Carteira-modelo da Seleção de FIIs: o "Método de criação" do Streamlit, que abre no modo
 * padrão da API, os critérios do modo e a carteira montada.
 *
 * O título, os botões e o globo aparecem na hora: só os critérios esperam as duas respostas, que
 * são pedidas juntas. O globo é um só para os três modos; trocar de modo não o recarrega.
 */
export function AbaCarteiraFii({ mem }: { mem: MemoriaCarteiraFii }) {
  const { estado: base, recarregar: recarregarBase } = useDados(buscarCarteiraSpec, "carteira")
  const { estado: criterios, recarregar: recarregarCriterios } = useDados(buscarSpecIntegrada, "integrada")
  // Salvar troca a versão ativa: o histórico abaixo relê a lista.
  const [salvas, setSalvas] = useState(0)
  const aoSalvar = () => setSalvas((n) => n + 1)
  const [opcoes, setOpcoes] = useState(false)

  const spec = base.tipo === "ok" ? base.dados : null
  const modo = mem.modo ?? spec?.modo_padrao
  const liquidez = !!spec && modo === spec.metodo_nome
  const estudo = !!spec && modo === spec.estudo.metodo_nome
  const integrada = !!spec && !liquidez && !estudo
  const metodo = spec && (
    <>
      <fieldset className="flex flex-wrap gap-4 text-sm">
        <legend className="mb-1 font-semibold">Método de criação</legend>
        {spec.modos.map((m) => (
          <label key={m} className="flex items-center gap-2">
            <input type="radio" name="fii-carteira-modo" value={m} checked={modo === m}
                   onChange={() => mem.setModo(m)} />
            {m}
          </label>
        ))}
      </fieldset>
      {integrada && <p className="text-xs" style={suave}>{spec.nota_integrada}</p>}
    </>
  )
  // Os botões são sempre os mesmos, do carregamento ao resultado: recriá-los perderia o clique.
  let comando: Comando | null = null
  let falhou = false
  let painel: ReactNode
  if (base.tipo === "erro") {
    falhou = true
    painel = <FalhaAoCarregar mensagem={base.mensagem} recarregar={recarregarBase} />
  } else if (liquidez) {
    comando = comandoLiquidez(spec, mem)
    painel = <PainelLiquidez spec={spec} mem={mem} opcoes={opcoes} />
  } else if (estudo) {
    comando = comandoEstudo(mem)
    painel = <PainelEstudo spec={spec} opcoes={opcoes} />
  } else if (!spec || criterios.tipo === "carregando") {
    // O globo já está na tela: a espera fica só no texto.
    painel = <Carregando discreto />
  } else if (criterios.tipo === "erro") {
    // Mesmo sem os critérios integrados, o usuário pode escolher o método por liquidez.
    falhou = true
    painel = <FalhaAoCarregar mensagem={criterios.mensagem} recarregar={recarregarCriterios} />
  } else {
    comando = comandoIntegrada(criterios.dados, mem)
    painel = <PainelIntegrada spec={criterios.dados} mem={mem} opcoes={opcoes} />
  }

  // Antes de saber o modo, o globo fica parado: não há resultado para mostrar.
  const execucao = liquidez ? mem.execucao : estudo ? mem.estudo.execucao : integrada ? mem.execucaoIntegrada : { tipo: "ocioso" as const }
  let selecionadas
  if (liquidez && mem.execucao.tipo === "pronto") selecionadas = mem.execucao.m.resultado?.carteira
  if (estudo && mem.estudo.execucao.tipo === "pronto") selecionadas = mem.estudo.execucao.m.resultado?.carteira
  if (integrada && mem.execucaoIntegrada.tipo === "pronto") selecionadas = mem.execucaoIntegrada.m.selecao ?? undefined

  return (
    <div className="space-y-4">
      <h2 className="text-xl font-semibold">🚀 Criação de Portfólio</h2>
      <NotaDivisao mercado="fii" />
      <AcoesPortfolio gerar={() => comando?.gerar()} vazio={falhou} bloqueado={!comando || comando.bloqueado}
                      opcoes={opcoes} setOpcoes={setOpcoes} />
      {opcoes && metodo}
      {painel}
      <div>
        {execucao.tipo === "rodando" && <ProgressoPortfolio modo="fiis" chave={execucao.chave} nota="Montando a carteira…" />}
        <GloboEmpresas mercado="fiis" fase={execucao.tipo} selecionadas={selecionadas} />
        {execucao.tipo === "erro" && <p role="alert" style={{ color: "var(--cor-negativo)" }}>{execucao.mensagem}</p>}
        {liquidez && mem.execucao.tipo === "pronto" && <Resultado m={mem.execucao.m} mem={mem} aoSalvar={aoSalvar} />}
        {estudo && mem.estudo.execucao.tipo === "pronto" && (
          <ResultadoEstudo m={mem.estudo.execucao.m} limites={spec.estudo.limites} mem={mem.estudo} aoSalvar={aoSalvar} />
        )}
        {integrada && mem.execucaoIntegrada.tipo === "pronto" && (
          <ResultadoIntegrada m={mem.execucaoIntegrada.m} enviados={mem.execucaoIntegrada.enviados} aoSalvar={aoSalvar} />
        )}
      </div>
      {/* A Seleção integrada parte dos pesos da carteira ativa: restaurar outra versão muda a
          montagem para os mesmos critérios, e o chat dela recusaria a conversa antiga. */}
      {spec && opcoes && <HistoricoCarteiraPadrao key={salvas} classe="fii" aoRestaurar={() => {
        mem.novaRodadaIntegrada()
        mem.setExecucaoIntegrada({ tipo: "ocioso" })
      }} />}
    </div>
  )
}
