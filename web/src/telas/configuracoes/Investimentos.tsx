/**
 * 🔁 Atualização de dados → 📈 Investimentos.
 *
 * O mesmo fluxo do Streamlit (`views/configuracoes.py`, aba de investimentos):
 * um lote de extratos da B3 (com XP e Rico), um do Tesouro Direto e as notas
 * em PDF da Nomad. O tipo de cada arquivo sai do conteúdo, no servidor, pelas
 * mesmas funções de `core/importacao_investimentos.py`; a tela só escolhe os
 * arquivos, confere os limites de tamanho e mostra o resumo que a API devolve.
 */
import { useState } from "react"
import { KpiCard } from "@/kit/KpiCard"
import { TextoSimples } from "@/kit/TextoSimples"
import type { Tom } from "@/types"
import {
  type ArquivoLido, buscarInvestimentos, importarLoteInvestimentos, importarNomad, recalcularCarteira,
} from "./api"
import { emMb, lerArquivo } from "./arquivo"
import { classeBotao, estiloPrimario, estiloSuave } from "./estilos"
import { Releitura } from "./Releitura"
import type { InvestimentosTela, ResumoInvestimento, RespostaLote, RespostaRecalculo } from "./tipos"
import { Bloco, ComConfirmacao, MostraRecado, type Recado } from "./ui"

const mensagem = (e: unknown) => (e instanceof Error ? e.message : String(e))

/** Status do importador → recado do `_render_import_result` do Streamlit. */
function recadoDoStatus(r: ResumoInvestimento): { tom: Tom; texto: string } {
  if (r.status === "success") return { tom: "positivo", texto: `✅ Importação concluída — ${r.records_imported} registros novos.` }
  if (r.status === "partial_success") return { tom: "alerta", texto: "🟡 Importação parcial — alguns registros falharam." }
  if (r.status === "skipped") return { tom: "info", texto: "⚪ Importação não executada nesta rodada." }
  return { tom: "negativo", texto: "❌ Falha na importação." }
}

const iconeDoArquivo = (status: string) => (status === "success" ? "✅" : status === "partial_success" ? "🟡" : "❌")

function ResultadoImportacao({ id, r }: { id: string; r: ResumoInvestimento }) {
  // XP traz posições (fotos); B3, Tesouro e Nomad trazem operações.
  const primeiro: [string, number] = r.positions_imported > 0
    ? ["Posições", r.positions_imported] : ["Operações", r.transactions_imported]
  const cards: [string, string, number, Tom][] = [
    ["principal", primeiro[0], primeiro[1], "positivo"],
    ["proventos", "Proventos", r.incomes_imported, "info"],
    ["duplicados", "Duplicados", r.duplicates_skipped, "alerta"],
    ["ignorados", "Ignorados", r.rows_skipped, "neutro"],
  ]
  const extras = [
    r.data_snapshot ? `Data do snapshot: ${r.data_snapshot}` : null,
    r.instituicao ? `Instituição: ${r.instituicao}` : null,
    `Executado em ${r.executado_em ?? "—"}`,
  ].filter((t): t is string => t !== null)
  return (
    <div className="space-y-2">
      <MostraRecado recado={recadoDoStatus(r)} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {cards.map(([chave, titulo, valor, tom]) => (
          <KpiCard key={chave} id={`${id}-${chave}`} titulo={titulo} valor={String(valor)} detalhe="" tom={tom} />
        ))}
      </div>
      <p className="text-xs" style={estiloSuave}>{extras.join(" · ")}</p>
      {r.arquivos_ignorados > 0 && (
        <>
          <MostraRecado recado={{ tom: "info", texto: `ℹ️ ${r.arquivos_ignorados} arquivo(s) ignorado(s) intencionalmente — extratos mensais consolidam o que as notas individuais já trazem.` }} />
          {r.notas_ignorados.length > 0 && (
            <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
              <summary className="cursor-pointer text-sm font-medium">Arquivos ignorados ({r.arquivos_ignorados})</summary>
              <ul className="mt-2 space-y-1 text-xs" style={estiloSuave}>
                {r.notas_ignorados.map((n, i) => <li key={i}>{n}</li>)}
                {r.notas_total > r.notas_ignorados.length && (
                  <li>… e mais {r.notas_total - r.notas_ignorados.length} arquivos.</li>
                )}
              </ul>
            </details>
          )}
        </>
      )}
      {r.recalculo && (r.recalculo.ok ? (
        <p className="text-xs" style={estiloSuave}>
          📊 Carteira atualizada: {r.recalculo.posicoes} posições recalculadas a partir de {r.recalculo.operacoes} operações.
        </p>
      ) : (
        <MostraRecado recado={{ tom: "alerta", texto: "📊 Não foi possível recalcular a carteira." }} />
      ))}
      {r.avisos.length > 0 && (
        <div className="rounded-md border px-3 py-2" style={{ borderColor: "var(--cor-alerta)" }}>
          <p className="text-sm font-semibold">⚠️ {r.avisos_total} aviso(s) para você</p>
          <ul className="mt-1 space-y-1 text-xs">
            {r.avisos.map((a, i) => <li key={i}>• {a}</li>)}
          </ul>
        </div>
      )}
    </div>
  )
}

/** O `_render_resultado_lote` do Streamlit: recusados, resumo e detalhe por arquivo. */
function ResultadoLote({ id, r }: { id: string; r: RespostaLote }) {
  return (
    <div className="space-y-2" data-testid={`resultado-${id}`}>
      {r.recusados.length > 0 && (
        <div className="space-y-1">
          <MostraRecado recado={{ tom: "alerta", texto: `⚠️ ${r.recusados.length} arquivo(s) não reconhecido(s) — nenhum dado deles foi gravado.` }} />
          <ul className="space-y-1 text-xs" style={estiloSuave}>
            {r.recusados.map((x, i) => (
              <li key={`${x.arquivo}|${i}`}>
                • <strong>{x.arquivo}</strong> — abas encontradas: {x.abas.length ? x.abas.join(", ") : "não foi possível abrir"}
              </li>
            ))}
          </ul>
        </div>
      )}
      {r.por_arquivo.length === 0 || !r.resumo ? (
        r.recusados.length === 0 && <MostraRecado recado={{ tom: "info", texto: "⚪ Nenhum arquivo foi importado." }} />
      ) : (
        <>
          <ResultadoImportacao id={id} r={r.resumo} />
          <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
            <summary className="cursor-pointer text-sm font-medium">Detalhe por arquivo ({r.por_arquivo.length})</summary>
            <ul className="mt-2 space-y-1 text-xs">
              {r.por_arquivo.map((a, i) => (
                <li key={`${a.arquivo}|${i}`}>
                  {iconeDoArquivo(a.status)} <strong>{a.arquivo}</strong> → {a.tipo} · {a.novos} novos · {a.duplicados} duplicados · {a.ignorados} ignorados
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </div>
  )
}

/** Resposta de um bloco: o lote (B3, Tesouro) traz o detalhe por arquivo; a Nomad, só o resumo. */
type Resultado = { lote: RespostaLote } | { resumo: ResumoInvestimento }
type Enviar = (arquivos: ArquivoLido[]) => Promise<Resultado>

/** Ocupação compartilhada: uma gravação por vez em toda a aba, como o rerun do Streamlit. */
interface Ocupacao { ocupado: string | null; ocupar: (id: string | null) => void }

function BlocoArquivos({ id, titulo, explicacao, extensoes, maxArquivos, tela, assunto, enviar, oc }: {
  id: string; titulo: string; explicacao: string; extensoes: string[]; maxArquivos: number
  tela: InvestimentosTela; assunto: (n: number) => string; enviar: Enviar; oc: Ocupacao
}) {
  const [arquivos, setArquivos] = useState<File[]>([])
  const [campo, setCampo] = useState(0)
  const [erro, setErro] = useState<string | null>(null)
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const n = arquivos.length

  const escolher = (lista: FileList | null) => {
    const escolhidos = lista ? Array.from(lista) : []
    setResultado(null)
    setErro(null)
    if (escolhidos.length > maxArquivos) {
      setErro(`Escolha no máximo ${maxArquivos} arquivos por vez.`)
    } else if (escolhidos.some((f) => f.size > tela.tamanho_maximo)) {
      setErro(`Um dos arquivos passa de ${emMb(tela.tamanho_maximo)}; envie esse arquivo separado do lote.`)
    } else if (escolhidos.reduce((s, f) => s + f.size, 0) > tela.total_maximo) {
      setErro(`Os arquivos somam mais de ${emMb(tela.total_maximo)}; envie em duas vezes.`)
    } else {
      setArquivos(escolhidos)
      return
    }
    setArquivos([])
    setCampo((c) => c + 1)
  }

  const importar = async () => {
    if (oc.ocupado || n === 0) return
    oc.ocupar(id)
    setErro(null)
    setResultado(null)
    try {
      const lidos = await Promise.all(arquivos.map(lerArquivo))
      setResultado(await enviar(lidos))
      // Sem reenvio por engano: o campo volta vazio depois de gravar.
      setArquivos([])
      setCampo((c) => c + 1)
    } catch (e) {
      setErro(mensagem(e))
    } finally {
      oc.ocupar(null)
    }
  }

  const rotulo = `Arquivos — ${titulo}`
  return (
    <section className="space-y-2 rounded-lg border p-3" style={{ borderColor: "var(--borda)" }}>
      <p className="text-sm font-semibold">{titulo}</p>
      <div style={estiloSuave}><TextoSimples texto={explicacao} /></div>
      <div className="flex flex-wrap items-end gap-3">
        <label className="block text-sm">
          <span className="sr-only">{rotulo}</span>
          <input key={campo} type="file" multiple aria-label={rotulo}
                 accept={extensoes.map((e) => `.${e}`).join(",")} className="block text-sm"
                 disabled={oc.ocupado !== null} onChange={(e) => escolher(e.target.files)} />
        </label>
        <button type="button" className={classeBotao} style={estiloPrimario}
                disabled={n === 0 || oc.ocupado !== null || !tela.tem_dono} onClick={() => void importar()}>
          {n <= 1 ? "Importar" : `Importar ${n} arquivos`}
        </button>
      </div>
      {oc.ocupado === id && <p role="status" className="text-sm" style={estiloSuave}>{assunto(n)}</p>}
      {erro && <MostraRecado recado={{ tom: "negativo", texto: erro }} />}
      {resultado && ("lote" in resultado
        ? <ResultadoLote id={id} r={resultado.lote} />
        : <div data-testid={`resultado-${id}`}><ResultadoImportacao id={id} r={resultado.resumo} /></div>)}
    </section>
  )
}

function Recalcular({ tela, oc }: { tela: InvestimentosTela; oc: Ocupacao }) {
  const [recado, setRecado] = useState<Recado>(null)
  const rodar = async () => {
    if (oc.ocupado) return
    oc.ocupar("recalcular")
    setRecado(null)
    try {
      const r: RespostaRecalculo = await recalcularCarteira()
      setRecado({ tom: r.ok ? "positivo" : "negativo", texto: r.mensagem })
    } catch (e) {
      setRecado({ tom: "negativo", texto: mensagem(e) })
    } finally {
      oc.ocupar(null)
    }
  }
  return (
    <section className="space-y-2 rounded-lg border p-3" style={{ borderColor: "var(--borda)" }}>
      <p className="text-sm font-semibold">📊 Recalcular carteira agora</p>
      <p className="text-xs" style={estiloSuave}>
        Refaz as posições da carteira a partir de todas as suas operações (custo médio ponderado). Acontece
        automaticamente após cada importação, mas você pode forçar manualmente.
      </p>
      <ComConfirmacao rotulo="Recalcular" sim="Sim, recalcular"
                      pergunta="Refazer agora as posições da carteira a partir de todas as operações gravadas?"
                      desabilitado={!tela.tem_dono || oc.ocupado !== null} aoConfirmar={() => void rodar()} />
      {oc.ocupado === "recalcular" && <p role="status" className="text-sm" style={estiloSuave}>Recalculando carteira…</p>}
      <MostraRecado recado={recado} />
    </section>
  )
}

const plural = (n: number, um: string, varios: string) => (n > 1 ? varios : um)

function Fluxo({ tela }: { tela: InvestimentosTela }) {
  const [ocupado, ocupar] = useState<string | null>(null)
  const oc: Ocupacao = { ocupado, ocupar }
  const { b3, tesouro } = tela.lotes
  const lote = (qual: "b3" | "tesouro"): Enviar => async (a) => ({ lote: await importarLoteInvestimentos(qual, a) })
  // A Nomad grava tudo num lote só; o resumo dela é o único bloco do resultado.
  const nomad: Enviar = async (a) => ({ resumo: (await importarNomad(a)).resumo })
  return (
    <div className="space-y-3">
      <MostraRecado recado={{ tom: "info", texto: "🔒 A importação usa apenas arquivos exportados. O app não solicita senha da B3, XP, Nomad ou banco." }} />
      {!tela.tem_dono && (
        <MostraRecado recado={{ tom: "alerta", texto: "O servidor não tem dono configurado; a importação e o recálculo ficam desligados." }} />
      )}
      <BlocoArquivos id="b3" titulo={b3.titulo} explicacao={b3.explicacao} extensoes={b3.extensoes}
                     maxArquivos={tela.max_arquivos_lote} tela={tela} oc={oc}
                     assunto={(n) => plural(n, "Importando arquivo da B3…", `Importando ${n} arquivos da B3…`)}
                     enviar={lote("b3")} />
      <BlocoArquivos id="tesouro" titulo={tesouro.titulo} explicacao={tesouro.explicacao} extensoes={tesouro.extensoes}
                     maxArquivos={tela.max_arquivos_lote} tela={tela} oc={oc}
                     assunto={(n) => plural(n, "Importando arquivo do Tesouro Direto…", `Importando ${n} arquivos do Tesouro Direto…`)}
                     enviar={lote("tesouro")} />
      <BlocoArquivos id="nomad" titulo={tela.nomad.titulo} explicacao={tela.nomad.explicacao} extensoes={tela.nomad.extensoes}
                     maxArquivos={tela.max_arquivos_nomad} tela={tela} oc={oc}
                     assunto={(n) => plural(n, `Importando ${tela.nomad.titulo}…`, `Importando ${n} arquivos — ${tela.nomad.titulo}…`)}
                     enviar={nomad} />
      <Recalcular tela={tela} oc={oc} />
    </div>
  )
}

export function Investimentos() {
  return (
    <Bloco indice="01 · CSV · XLSX · PDF" titulo="Arquivos da carteira"
           descricao="Selecione a instituição e valide a prévia antes de atualizar a carteira consolidada.">
      <Releitura buscar={buscarInvestimentos} versao={0}>{(tela) => <Fluxo tela={tela} />}</Releitura>
    </Bloco>
  )
}
