import type { ReactNode } from "react"
import { useDados } from "@/hooks/useDados"
import { AcoesPortfolio } from "@/kit/AcoesPortfolio"
import { GloboEmpresas } from "@/kit/GloboEmpresas"
import { ProgressoPortfolio } from "@/kit/ProgressoPortfolio"
import { Avisos } from "@/kit/Avisos"
import { BaixarJson } from "@/kit/BaixarJson"
import { CarregaDados } from "@/kit/CarregaDados"
import { Chat } from "@/kit/Chat"
import { GraficoLinha } from "@/kit/GraficoLinha"
import { GraficoPizza } from "@/kit/GraficoPizza"
import { KpiCard } from "@/kit/KpiCard"
import { MapaCalor } from "@/kit/MapaCalor"
import { Secao } from "@/kit/Secao"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { casasFixas, valido } from "@/lib/format"
import { corDoTom } from "@/lib/tons"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import {
  buscarChatCarteiraFii, buscarSpecIntegrada, enviarChatCarteiraFii, limparChatCarteiraFii,
  montarCarteiraIntegrada,
} from "./api"
import { CardsFii as Cards } from "./CardsFii"
import { Entrada } from "./Entrada"
import { SalvarCarteiraFii } from "./SalvarCarteiraFii"
import { formatarCelula, impactoCenario } from "./formatoIntegrada"
import type { Campo, MemoriaCarteiraFii, ValoresIntegrada } from "./memoriaCarteira"
import type {
  ColunaIntegrada, CorrelacaoIntegrada, DiagnosticosIntegrada, ExplicacaoIntegrada, MontagemIntegrada, RegistroIntegrada,
  RevisaoIntegrada, SpecIntegrada,
} from "./tipos"

// Aba 💼 Carteira-modelo, modo "Seleção integrada" (etapa 7c2). Só leitura: os critérios vão
// na URL de um GET, a API monta com a mesma orquestração do Streamlit (`core.fii_carteira_integrada`)
// e devolve cards, tabela, cenários e explicações prontos. A carteira não é salva; o chat
// "Tire dúvidas sobre os FIIs e a seleção" conversa sobre a seleção montada com os mesmos
// critérios e grava só a conversa. O mapa "Correlação entre os FIIs selecionados" vem pronto
// da API (mesma conta da tela). O "Baixar composição para revisão" baixa o JSON que a API
// monta com a regra do Streamlit (`core.revisao_carteira.exportacao`). Os diagnósticos da
// retrospectiva ("vs. mercado" e "Risco × número de fundos") também vêm prontos da API.
// A montagem mora em `useMemoriaCarteiraFii`, para sobreviver à troca de aba.

const suave = { color: "var(--texto-suave)" }
const borda = { borderColor: "var(--borda)" }
const caixa = { ...borda, background: "var(--cartao)" }
const alerta = { color: "var(--cor-alerta)" }

const mensagemDe = (e: unknown) => (e instanceof Error ? e.message : String(e))
const assinatura = (v: ValoresIntegrada) =>
  JSON.stringify(Object.entries(v).sort(([a], [b]) => a.localeCompare(b)))

/** Valores iniciais do formulário: os padrões da spec, caixas desmarcadas, modo macro recomendado. */
function padroes(spec: SpecIntegrada): ValoresIntegrada {
  const v: ValoresIntegrada = {}
  for (const c of [...spec.carteira, spec.incerteza, ...spec.macro]) v[c.chave] = c.padrao
  for (const o of [spec.pvp, ...spec.patrimoniais]) v[o.chave] = false
  v.macro_mode = spec.macro_modo_padrao
  return v
}

function Caixa({ titulo, texto, cor }: { titulo: string; texto: string; cor: string }) {
  return (
    <div className="rounded-lg border p-3" style={{ ...caixa, borderLeft: `4px solid ${cor}` }}>
      <p className="mb-1 font-semibold">{titulo}</p>
      <TextoSimples texto={texto} />
    </div>
  )
}

function Marcar({ rotulo, marcado, mudar }: { rotulo: string; marcado: boolean; mudar: (v: boolean) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      <input type="checkbox" checked={marcado} onChange={(e) => mudar(e.target.checked)} />
      {rotulo}
    </label>
  )
}

function Formulario({ spec, mem, aoSalvar, opcoes, setOpcoes, metodo }: PainelFii & { spec: SpecIntegrada }) {
  const { execucaoIntegrada: execucao, setExecucaoIntegrada: setExecucao } = mem
  const valores = mem.valoresIntegrada ?? padroes(spec)
  const mudar = (chave: string, v: Campo | boolean | string) =>
    mem.setValoresIntegrada((atual) => ({ ...(atual ?? padroes(spec)), [chave]: v }))
  const numero = (chave: string) => valores[chave] as Campo
  const incompletos = Object.values(valores).some((v) => v === "")

  const montar = () => {
    if (incompletos) return
    const vale = mem.novaRodadaIntegrada()
    const enviados = assinatura(valores)
    const chave = crypto.randomUUID()
    setExecucao({ tipo: "rodando", chave })
    montarCarteiraIntegrada(valores, chave).then(
      (m) => { if (vale()) setExecucao({ tipo: "pronto", m, enviados }) },
      (e: unknown) => { if (vale()) setExecucao({ tipo: "erro", mensagem: mensagemDe(e) }) },
    )
  }
  const alterados = execucao.tipo === "pronto" && execucao.enviados !== assinatura(valores)
  const modoAtual = String(valores.macro_mode ?? spec.macro_modo_padrao)

  return (
    <div className="space-y-4">
      <AcoesPortfolio gerar={montar} bloqueado={incompletos || execucao.tipo === "rodando"}
                      opcoes={opcoes} setOpcoes={setOpcoes} />
      {opcoes && (
        <div className="space-y-4">
          {metodo}
          <fieldset className="rounded-lg border p-4" style={caixa}>
            <legend className="px-1 text-sm font-semibold">{spec.titulo_carteira}</legend>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {spec.carteira.map((c) => (
                <Entrada key={c.chave} rotulo={c.rotulo} valor={numero(c.chave)} min={c.min} max={c.max}
                         passo={c.passo} ajuda={c.ajuda} mudar={(v) => mudar(c.chave, v)} />
              ))}
            </div>
            <div className="mt-3">
              <Marcar rotulo={spec.pvp.rotulo} marcado={valores[spec.pvp.chave] === true}
                      mudar={(v) => mudar(spec.pvp.chave, v)} />
            </div>
            <p className="mt-4 text-sm font-semibold">{spec.patrimoniais_titulo}</p>
            <div className="mt-2 flex flex-wrap gap-4">
              {spec.patrimoniais.map((o) => (
                <Marcar key={o.chave} rotulo={o.rotulo} marcado={valores[o.chave] === true}
                        mudar={(v) => mudar(o.chave, v)} />
              ))}
            </div>
            <p className="mt-2 text-xs" style={suave}>{spec.patrimoniais_legenda}</p>
            <div className="mt-3 max-w-xs">
              <Entrada rotulo={spec.incerteza.rotulo} valor={numero(spec.incerteza.chave)} min={spec.incerteza.min}
                       max={spec.incerteza.max} passo={spec.incerteza.passo} ajuda={spec.incerteza.ajuda}
                       mudar={(v) => mudar(spec.incerteza.chave, v)} />
            </div>
          </fieldset>

          <fieldset className="rounded-lg border p-4" style={caixa}>
            <legend className="px-1 text-sm font-semibold">{spec.titulo_macro}</legend>
            {spec.macro_texto.aviso && <p className="mb-2 text-sm" style={alerta}>{spec.macro_texto.aviso}</p>}
            <p className="text-xs" style={suave}>{spec.macro_texto.legenda}</p>
            <p className="mb-3 text-xs" style={suave}>{spec.macro_texto.detalhe}</p>
            <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
              {spec.macro.map((c) => (
                <Entrada key={c.chave} rotulo={c.rotulo} valor={numero(c.chave)} min={c.min} max={c.max}
                         passo={c.passo} ajuda={c.ajuda} mudar={(v) => mudar(c.chave, v)} />
              ))}
            </div>
            <label className="mt-3 flex max-w-md flex-col gap-1 text-sm" title={spec.macro_modo_ajuda}>
              <span style={suave}>{spec.macro_modo_rotulo}</span>
              <select value={modoAtual} onChange={(e) => mudar("macro_mode", e.target.value)}
                      className="rounded-md border px-2 py-1.5 text-sm"
                      style={{ ...caixa, color: "var(--texto)" }}>
                {spec.macro_modos.map((m) => <option key={m.valor} value={m.valor}>{m.rotulo}</option>)}
              </select>
            </label>
          </fieldset>
        </div>
      )}
      {incompletos && <p className="text-sm" style={alerta}>Preencha todos os critérios para montar.</p>}
      {alterados && (
        <p className="text-sm" style={alerta}>
          Os critérios mudaram desde a última montagem. A carteira abaixo ainda é a anterior; clique no botão para atualizá-la.
        </p>
      )}
      <div>
        {execucao.tipo === "rodando" && <ProgressoPortfolio modo="fiis" chave={execucao.chave} nota="Montando a carteira…" />}
        <GloboEmpresas mercado="fiis" fase={execucao.tipo}
                       selecionadas={execucao.tipo === "pronto" ? execucao.m.selecao ?? undefined : undefined} />
        {execucao.tipo === "erro" && <p role="alert" style={{ color: "var(--cor-negativo)" }}>{execucao.mensagem}</p>}
        {execucao.tipo === "pronto" && execucao.m.gravacao && (
          <div className="mt-6">
            <SalvarCarteiraFii key={execucao.m.gravacao.execucao} g={execucao.m.gravacao} aoSalvar={aoSalvar} />
          </div>
        )}
        {execucao.tipo === "pronto" && <Resultado m={execucao.m} />}
        {execucao.tipo === "pronto" && execucao.m.selecao?.length && execucao.m.conversa
          ? <ChatCarteiraFii enviados={execucao.enviados} conversa={execucao.m.conversa} /> : null}
      </div>
    </div>
  )
}

/** Chat da seleção montada: os critérios são os da última montagem, não os do formulário
 *  (que podem ter mudado depois), e a `conversa` é a que a montagem devolveu. O servidor
 *  confere que a seleção ainda é a mostrada; limpar usa só a conversa. */
function ChatCarteiraFii({ enviados, conversa }: { enviados: string; conversa: string }) {
  if (!enviados) return null
  const criterios = Object.fromEntries(JSON.parse(enviados) as [string, Campo | boolean | string][])
  return (
    <div className="mt-6">
      <CarregaDados buscar={() => buscarChatCarteiraFii(criterios, conversa)}
                    chave={`chat-carteira-fii-${conversa}-${enviados}`}>
        {(info) => (
          <Chat
            info={info}
            enviar={(pergunta) => enviarChatCarteiraFii(pergunta, criterios, conversa)}
            limpar={() => limparChatCarteiraFii(conversa)}
          />
        )}
      </CarregaDados>
    </div>
  )
}

/** Tabela de registros prontos da API: uma coluna por chave do primeiro registro. */
function TabelaRegistros({ rotulo, linhas }: { rotulo: string; linhas: RegistroIntegrada[] }) {
  if (!linhas.length) return null
  const colunas: Coluna<RegistroIntegrada>[] = Object.keys(linhas[0]).map((chave) => ({
    chave, rotulo: chave, valor: (l) => l[chave],
    formatar: (v) => (v === null || v === undefined ? "—" : typeof v === "number" ? casasFixas(v, 2) : String(v)),
  }))
  return <Tabela rotulo={rotulo} colunas={colunas} linhas={linhas} idLinha={(l) => JSON.stringify(l)} />
}

function Revisao({ r }: { r: RevisaoIntegrada }) {
  return (
    <Secao titulo={r.titulo} subtitulo={r.legenda}>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {r.kpis.map((k) => (
          <KpiCard key={k.id} id={`revisao-${k.id}`} titulo={k.rotulo} valor={k.valor} quebraValor
                   detalhe={k.detalhe ?? ""} tom={k.tom} />
        ))}
      </div>
      {r.sem_ativo && <p className="mt-3 text-sm" style={suave}>{r.sem_ativo}</p>}
      <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {r.cards.map((c) => (
          <div key={c.ticker} data-testid={`revisao-${c.ticker}`} className="rounded-lg border p-3" style={caixa}>
            <div className="flex items-baseline justify-between gap-2">
              <strong>{c.ticker}</strong><span className="text-lg font-semibold">{c.peso}</span>
            </div>
            <p className="text-xs" style={suave}>{c.categoria}{c.grupo ? ` · ${c.grupo}` : ""}</p>
            <p className="mt-1 text-sm" style={{ color: corDoTom(c.tom) }}>{c.score}</p>
            {c.situacao && <p className="mt-1 text-xs" style={suave}>{c.situacao}</p>}
          </div>
        ))}
      </div>
      {r.tabela.length > 0 && (
        <details className="mt-4">
          <summary className="cursor-pointer text-sm">Ver composição em tabela</summary>
          <div className="mt-2"><TabelaRegistros rotulo="Composição em tabela" linhas={r.tabela} /></div>
        </details>
      )}
      {r.metas.length > 0 && (
        <details className="mt-2">
          <summary className="cursor-pointer text-sm">{r.metas_titulo}</summary>
          <div className="mt-2"><TabelaRegistros rotulo={r.metas_titulo} linhas={r.metas} /></div>
        </details>
      )}
      {r.motivos.length > 0 && (
        <ul className="mt-3 list-disc pl-5 text-sm">
          {r.motivos.map((m, i) => <li key={i}><TextoSimples texto={m} /></li>)}
        </ul>
      )}
      <div className="mt-4"><BaixarJson dados={r.exportacao} /></div>
    </Secao>
  )
}

function colunasDaTabela(colunas: ColunaIntegrada[]): Coluna<RegistroIntegrada>[] {
  return colunas.map((c) => ({
    chave: c.chave, rotulo: c.chave, valor: (l) => l[c.chave],
    formatar: (v) => formatarCelula(c.formato, v),
    alinhar: c.formato ? "dir" : undefined,
    ajuda: c.ajuda ?? undefined,
  }))
}

function Lista({ titulo, itens }: { titulo: string; itens: string[] }) {
  return (
    <div className="mt-3">
      <p className="text-xs font-semibold uppercase" style={suave}>{titulo}</p>
      {itens.map((t, i) => <TextoSimples key={i} texto={t} />)}
    </div>
  )
}

function Explicacao({ e }: { e: ExplicacaoIntegrada }) {
  return (
    <details open={e.aberto} data-testid={`explicacao-${e.ticker}`} className="rounded-lg border p-3"
             style={{ ...caixa, borderTop: `4px solid ${e.cor}` }}>
      <summary className="cursor-pointer">
        <strong>{e.ticker}</strong> <span className="text-sm" style={suave}>{e.posicao}</span>
      </summary>
      <p className="mt-1 text-xs" style={suave}>{e.meta}</p>
      <div className="mt-3">
        <p className="text-xs font-semibold uppercase" style={suave}>Leitura objetiva</p>
        <div className="mt-1 flex flex-wrap gap-2">
          {e.fatos.map((f, i) => (
            <span key={i} className="rounded-md border px-2 py-1 text-xs" style={borda}>{f}</span>
          ))}
        </div>
      </div>
      <Lista titulo="Por que entrou · comparação com pares"
             itens={e.fortes.length ? e.fortes : ["Sem destaque quantitativo adicional."]} />
      {e.operacao.length > 0 && <Lista titulo="Qualidade e renda" itens={e.operacao} />}
      {e.estrutura.length > 0 && <Lista titulo="Estrutura específica do fundo" itens={e.estrutura} />}
      {e.mercado.length > 0 && <Lista titulo="Relação com o mercado brasileiro" itens={e.mercado} />}
      <Lista titulo="Papel na seleção" itens={[e.papel || "—"]} />
      {e.ressalvas.length > 0 && (
        <Lista titulo="Pontos que exigem diligência" itens={e.ressalvas.map((r) => `• ${r}`)} />
      )}
      <p className="mt-3 text-xs" style={suave}>{e.evidencia}</p>
    </details>
  )
}

function Resultado({ m }: { m: MontagemIntegrada }) {
  const composicao = (m.composicao?.linhas ?? []).filter((l) => valido(l.valor))
  return (
    <div className="space-y-4">
      {m.falha && (
        <div role="alert" className="rounded-lg border p-3" style={{ ...caixa, color: "var(--cor-negativo)" }}>
          <p className="font-semibold">{m.falha.titulo}</p>
          <TextoSimples texto={m.falha.texto} />
        </div>
      )}
      {m.erro && <p role="alert" style={{ color: "var(--cor-negativo)" }}>{m.erro}</p>}
      <Avisos avisos={m.avisos} />
      {m.cedida && <Caixa titulo={m.cedida.titulo} texto={m.cedida.texto} cor="#F6C90E" />}
      {m.exclusao && (
        <details open={m.exclusao.aberto} className="rounded-lg border p-3" style={caixa}>
          <summary className="cursor-pointer font-semibold">{m.exclusao.titulo}</summary>
          {m.exclusao.so_ausencia && <p className="mt-2 text-sm" style={alerta}>{m.exclusao.so_ausencia}</p>}
          <div className="mt-2"><TabelaRegistros rotulo={m.exclusao.titulo} linhas={m.exclusao.linhas} /></div>
        </details>
      )}
      {m.aviso_estritos && <p className="text-sm" style={alerta}>{m.aviso_estritos}</p>}
      {m.portao && (
        <details open={m.portao.aberto} className="rounded-lg border p-3" style={caixa}>
          <summary className="cursor-pointer font-semibold">{m.portao.titulo}</summary>
          <p className="mt-2 text-xs" style={suave}>{m.portao.legenda}</p>
          <ul className="mt-2 space-y-1 text-sm">
            {m.portao.linhas.map((l, i) => (
              <li key={i}>
                <TextoSimples texto={l.texto} />
                {l.detalhe && <p className="text-xs" style={suave}>{l.detalhe}</p>}
              </li>
            ))}
          </ul>
        </details>
      )}
      {m.factibilidade && (
        <Secao titulo={m.factibilidade.titulo} subtitulo={m.factibilidade.subtitulo}>
          <p className="text-sm" style={{ color: "var(--cor-info)" }}>{m.factibilidade.info}</p>
          <p className="mt-3 text-sm font-semibold">{m.factibilidade.legenda_categorias}</p>
          <TabelaRegistros rotulo={m.factibilidade.legenda_categorias} linhas={m.factibilidade.categorias} />
          <p className="mt-3 text-sm font-semibold">{m.factibilidade.legenda_controles}</p>
          <TabelaRegistros rotulo={m.factibilidade.legenda_controles} linhas={m.factibilidade.controles} />
          {m.factibilidade.notas.map((n, i) => <p key={i} className="mt-2 text-sm" style={suave}>{n}</p>)}
        </Secao>
      )}
      {m.revisao && <Revisao r={m.revisao} />}
      {m.concentracao && <Caixa titulo={m.concentracao.titulo} texto={m.concentracao.texto} cor="#F6C90E" />}
      {m.alocacao && <Cards id="alocacao" cards={m.alocacao} />}
      {m.gate && <Cards id="gate" cards={m.gate} />}
      {m.publicavel && (
        <p className="text-sm font-semibold"
           style={{ color: m.publicavel.ok ? "var(--cor-positivo)" : "var(--cor-alerta)" }}>
          {m.publicavel.texto}
        </p>
      )}
      {m.macro?.legenda && <p className="text-xs" style={suave}>{m.macro.legenda}</p>}
      {m.macro?.info && <p className="text-sm" style={{ color: "var(--cor-info)" }}>{m.macro.info}</p>}
      {m.tabela && (
        <Tabela rotulo="Carteira integrada" colunas={colunasDaTabela(m.tabela.colunas)} linhas={m.tabela.linhas}
                idLinha={(l) => String(l.Ticker ?? JSON.stringify(l))} />
      )}
      {m.kpis && <Cards id="kpis" cards={m.kpis} />}
      {m.nota_parcial && <p className="text-xs" style={suave}>{m.nota_parcial}</p>}
      {m.correlacao && <Correlacao c={m.correlacao} />}
      {m.diagnosticos && <Diagnosticos d={m.diagnosticos} />}

      {(m.cenarios || m.composicao) && (
        <div className="grid gap-4 lg:grid-cols-3">
          {m.cenarios && (
            <div className="space-y-3 lg:col-span-2">
              <Caixa titulo={m.cenarios.titulo} texto={m.cenarios.texto} cor="#4A9EFF" />
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {m.cenarios.itens.map((c) => (
                  <div key={c.nome} data-testid={`cenario-${c.nome}`} className="rounded-lg border p-3" style={caixa}>
                    <p className="text-xs" style={suave}>{c.nome}</p>
                    <p className="text-lg font-semibold"
                       style={{ color: c.impacto >= 0 ? "var(--cor-positivo)" : "var(--cor-negativo)" }}>
                      {impactoCenario(c.impacto)}
                    </p>
                  </div>
                ))}
              </div>
            </div>
          )}
          {m.composicao && composicao.length > 0 && (
            <div>
              <p className="text-sm font-semibold">{m.composicao.titulo}</p>
              <GraficoPizza rotulo={m.composicao.titulo} altura={260}
                            dados={composicao.map((l) => ({ nome: l.tipo, valor: l.valor }))}
                            formatar={(v) => (valido(v) ? `${casasFixas(v, 0)}%` : "—")} />
            </div>
          )}
        </div>
      )}

      {m.criterio && (
        <section className="space-y-3">
          <h3 className="text-lg font-semibold">{m.criterio.titulo_secao}</h3>
          <Caixa titulo={m.criterio.titulo} texto={m.criterio.texto} cor="#00C896" />
        </section>
      )}
      {m.explicacoes && m.explicacoes.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          {m.explicacoes.map((e) => <Explicacao key={e.ticker} e={e} />)}
        </div>
      )}
      <DetalhesTecnicos detalhes={m.detalhes} />
    </div>
  )
}

// "Correlação entre os FIIs selecionados": a matriz, a média entre os pares e o detalhe
// técnico chegam prontos; sem dois fundos com 12 meses em comum, só a lacuna.
function Correlacao({ c }: { c: CorrelacaoIntegrada }) {
  return (
    <div className="space-y-2" data-testid="fii-correlacao">
      <h4 className="text-base font-semibold">{c.titulo}</h4>
      {c.vazio ? <Avisos avisos={[c.vazio]} /> : (
        <>
          {c.detalhe && <DetalhesTecnicos detalhes={[c.detalhe]} />}
          {c.legenda && <div className="text-xs" style={suave}><TextoSimples texto={c.legenda} /></div>}
          <MapaCalor rotulo={c.titulo} ativos={c.ativos} valores={c.valores}
                     escalas={c.escala} formatar={(v) => casasFixas(v, 2)} />
        </>
      )}
    </div>
  )
}

// "Retrospectiva da seleção vs. mercado" (quatro cartões prontos) e "Risco × número de
// fundos" (a volatilidade anual em % da carteira parcial, com a do IFIX tracejada).
function Diagnosticos({ d }: { d: DiagnosticosIntegrada }) {
  const { retrospectiva: r, curva: c } = d
  const pct = (v: number | null) => (valido(v) ? `${casasFixas(v, 1)}%` : "—")
  return (
    <div className="space-y-4" data-testid="fii-diagnosticos">
      {r && (
        <div className="space-y-2">
          <h4 className="text-base font-semibold">{r.titulo}</h4>
          <Cards id="retrospectiva-mercado" cards={r.cards} colunas="sm:grid-cols-2 lg:grid-cols-4" />
          <DetalhesTecnicos detalhes={[r.detalhe]} />
        </div>
      )}
      <div className="space-y-2" data-testid="fii-curva-risco">
        <h4 className="text-base font-semibold">{c.titulo}</h4>
        {c.vazio ? <Avisos avisos={[c.vazio]} /> : (
          <>
            {c.legenda && <p className="text-xs" style={suave}>{c.legenda}</p>}
            <GraficoLinha rotulo={c.titulo} dados={c.pontos.map((p) => ({ [c.eixo_x]: p.n, [c.eixo_y]: p.vol }))}
                          categoria={c.eixo_x} series={[{ chave: c.eixo_y, nome: c.eixo_y, cor: "#00C896", pontos: true }]}
                          formatar={pct} formatarEixo={(v) => casasFixas(v, 1)}
                          referencia={c.referencia ? { ...c.referencia, cor: "#FC5C7D" } : undefined} />
          </>
        )}
      </div>
    </div>
  )
}

export interface PainelFii {
  mem: MemoriaCarteiraFii
  aoSalvar: () => void
  opcoes: boolean
  setOpcoes: (aberto: boolean) => void
  metodo: ReactNode
}

export function CarteiraIntegrada(props: PainelFii) {
  const { estado, recarregar } = useDados(buscarSpecIntegrada)
  if (estado.tipo === "ok") return <Formulario spec={estado.dados} {...props} />
  if (estado.tipo === "carregando") return <p role="status" style={suave}>Carregando…</p>
  // Mesmo sem os critérios integrados, o usuário pode escolher o método por liquidez.
  return (
    <>
      <AcoesPortfolio gerar={recarregar} vazio bloqueado opcoes={props.opcoes} setOpcoes={props.setOpcoes} />
      {props.opcoes && props.metodo}
      <p role="alert">Não foi possível carregar: {estado.mensagem}</p>
      <button type="button" onClick={recarregar}>Tentar de novo</button>
    </>
  )
}
