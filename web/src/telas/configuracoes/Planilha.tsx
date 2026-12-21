/**
 * 🔁 Atualização de dados → 📄 Planilha: a importação genérica de CSV/Excel.
 *
 * O mesmo fluxo do Streamlit (Configurações → Banco, "Rotas de importação"),
 * pela mesma função (`core/importacao_csv.py`): o usuário escolhe o que o
 * arquivo traz, baixa o modelo se quiser, simula (lê e valida sem gravar) e
 * só então importa. Grava nas tabelas que as telas leem: receitas e despesas
 * em `transactions`, operações em `investment_transactions` e proventos em
 * `dividends`.
 */
import { useState } from "react"
import { KpiCard } from "@/kit/KpiCard"
import type { Tom } from "@/types"
import { type ArquivoLido, buscarPlanilha, importarPlanilha, simularPlanilha } from "./api"
import { emMb, lerArquivo } from "./arquivo"
import { classeArquivo, classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "./estilos"
import { Releitura } from "./Releitura"
import type { PlanilhaTela, PreviaPlanilha, RespostaPlanilha, ResumoPlanilha, TipoPlanilha } from "./tipos"
import { Bloco, ComConfirmacao, MostraRecado } from "./ui"

const mensagem = (e: unknown) => (e instanceof Error ? e.message : String(e))

function recadoDoStatus(r: ResumoPlanilha): { tom: Tom; texto: string } {
  if (r.simulado) {
    if (r.linhas_validas === 0) return { tom: "negativo", texto: "❌ Nenhuma linha válida — nada seria gravado." }
    return {
      tom: r.erros_total > 0 ? "alerta" : "positivo",
      texto: `🔎 Simulação: ${r.linhas_validas} linha(s) válida(s) seriam importadas. Nada foi gravado.`,
    }
  }
  if (r.status === "success") return { tom: "positivo", texto: `✅ Importação concluída — ${r.gravadas} registros novos.` }
  if (r.status === "partial_success") return { tom: "alerta", texto: `🟡 Importação parcial — ${r.gravadas} registros novos; algumas linhas falharam.` }
  return { tom: "negativo", texto: "❌ Falha na importação — nada foi gravado." }
}

function Previa({ previa }: { previa: PreviaPlanilha }) {
  if (previa.linhas.length === 0) return null
  return (
    <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
      <summary className="cursor-pointer text-sm font-medium">
        Primeiras linhas do arquivo ({previa.linhas.length} de {previa.total})
      </summary>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr>{previa.colunas.map((c) => <th key={c} className="px-2 py-1 text-left font-semibold">{c}</th>)}</tr>
          </thead>
          <tbody>
            {previa.linhas.map((linha, i) => (
              <tr key={i} className="border-t" style={{ borderColor: "var(--borda)" }}>
                {linha.map((v, j) => <td key={j} className="px-2 py-1">{v}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function Lista({ titulo, itens, total, cor }: { titulo: string; itens: string[]; total: number; cor: string }) {
  if (itens.length === 0) return null
  return (
    <div className="rounded-md border px-3 py-2" style={{ borderColor: cor }}>
      <p className="text-sm font-semibold">{titulo} ({total})</p>
      <ul className="mt-1 space-y-1 text-xs">
        {itens.map((a, i) => <li key={i}>• {a}</li>)}
        {total > itens.length && <li style={estiloSuave}>… e mais {total - itens.length}.</li>}
      </ul>
    </div>
  )
}

function Resultado({ r }: { r: RespostaPlanilha }) {
  const { resumo } = r
  const cards: [string, string, number, Tom][] = [
    ["validas", "Linhas válidas", resumo.linhas_validas, "info"],
    ["novos", resumo.simulado ? "Seriam gravadas" : "Gravadas", resumo.simulado ? resumo.linhas_validas : resumo.gravadas, "positivo"],
    ["duplicados", "Duplicadas", resumo.duplicates_skipped, "alerta"],
    ["ignorados", "Com problema", resumo.rows_skipped, "neutro"],
  ]
  return (
    <div className="space-y-2" data-testid="resultado-planilha">
      <MostraRecado recado={recadoDoStatus(resumo)} />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {cards.map(([chave, titulo, valor, tom]) => (
          <KpiCard key={chave} id={`planilha-${chave}`} titulo={titulo} valor={String(valor)} detalhe="" tom={tom} />
        ))}
      </div>
      {r.previa && <Previa previa={r.previa} />}
      <Lista titulo="❌ Linhas com problema" itens={resumo.erros} total={resumo.erros_total} cor="var(--cor-negativo)" />
      <Lista titulo="⚠️ Avisos" itens={resumo.avisos} total={resumo.avisos_total} cor="var(--cor-alerta)" />
    </div>
  )
}

function baixarModelo(tipo: TipoPlanilha, csv: string) {
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }))
  const a = document.createElement("a")
  a.href = url
  a.download = `modelo_${tipo}.csv`
  a.click()
  URL.revokeObjectURL(url)
}

function Fluxo({ tela }: { tela: PlanilhaTela }) {
  const [tipo, setTipo] = useState<TipoPlanilha>(tela.tipos[0]?.chave ?? "transacoes")
  const [arquivo, setArquivo] = useState<File | null>(null)
  const [campo, setCampo] = useState(0)
  const [ocupado, setOcupado] = useState<"simular" | "importar" | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [resultado, setResultado] = useState<RespostaPlanilha | null>(null)
  const atual = tela.tipos.find((t) => t.chave === tipo) ?? tela.tipos[0]
  const extensoes = tela.extensoes.map((e) => `.${e}`).join(",")

  const limpar = () => { setResultado(null); setErro(null) }

  const escolherTipo = (novo: TipoPlanilha) => {
    setTipo(novo)
    limpar()
  }

  const escolher = (lista: FileList | null) => {
    const f = lista?.[0] ?? null
    limpar()
    if (f && f.size > tela.tamanho_maximo) {
      setErro(`O arquivo passa de ${emMb(tela.tamanho_maximo)}.`)
      setArquivo(null)
      setCampo((c) => c + 1)
      return
    }
    setArquivo(f)
  }

  const enviar = async (qual: "simular" | "importar") => {
    if (ocupado || !arquivo) return
    setOcupado(qual)
    limpar()
    try {
      const lido: ArquivoLido = await lerArquivo(arquivo)
      const r = qual === "simular" ? await simularPlanilha(tipo, lido) : await importarPlanilha(tipo, lido)
      setResultado(r)
      if (qual === "importar") {
        // Sem reenvio por engano: o campo volta vazio depois de gravar.
        setArquivo(null)
        setCampo((c) => c + 1)
      }
    } catch (e) {
      setErro(mensagem(e))
    } finally {
      setOcupado(null)
    }
  }

  if (!atual) return <MostraRecado recado={{ tom: "alerta", texto: "Nenhum tipo de arquivo disponível." }} />
  return (
    <div className="space-y-3">
      {!tela.tem_dono && (
        <MostraRecado recado={{ tom: "alerta", texto: "O servidor não tem dono configurado; a importação fica desligada. A simulação funciona." }} />
      )}
      <label className="block text-sm">
        <span className="mb-1 block font-medium">O que o arquivo traz</span>
        <select className={classeCampo} style={estiloCampo} value={tipo} disabled={ocupado !== null}
                onChange={(e) => escolherTipo(e.target.value as TipoPlanilha)}>
          {tela.tipos.map((t) => <option key={t.chave} value={t.chave}>{t.rotulo}</option>)}
        </select>
      </label>
      <div className="space-y-1 text-xs" style={estiloSuave}>
        <p><strong>Colunas obrigatórias:</strong> {atual.obrigatorias.join(", ")}</p>
        {atual.opcionais.length > 0 && <p><strong>Opcionais:</strong> {atual.opcionais.join(", ")}</p>}
        <p><strong>Valores aceitos em “tipo”:</strong> {atual.valores_tipo.join(", ")}</p>
        <p>Até {tela.linhas_maximas.toLocaleString("pt-BR")} linhas e {emMb(tela.tamanho_maximo)} por arquivo.</p>
      </div>
      <button type="button" className={classeBotao} style={estiloBotao}
              onClick={() => baixarModelo(atual.chave, atual.modelo_csv)}>
        ⬇️ Baixar modelo (.csv)
      </button>
      <div className="flex flex-wrap items-end gap-3">
        <label className="block text-sm">
          <span className="sr-only">Arquivo da planilha</span>
          <input key={campo} type="file" aria-label="Arquivo da planilha" accept={extensoes} className={classeArquivo}
                 disabled={ocupado !== null} onChange={(e) => escolher(e.target.files)} />
        </label>
        <button type="button" className={classeBotao} style={estiloPrimario}
                disabled={!arquivo || ocupado !== null} onClick={() => void enviar("simular")}>
          Simular
        </button>
        <ComConfirmacao rotulo="Importar" sim="Sim, importar"
                        pergunta={`Gravar as linhas válidas deste arquivo como ${atual.rotulo.toLowerCase()}?`}
                        desabilitado={!arquivo || ocupado !== null || !tela.tem_dono}
                        aoConfirmar={() => void enviar("importar")} />
      </div>
      {ocupado && (
        <p role="status" className="text-sm" style={estiloSuave}>
          {ocupado === "simular" ? "Lendo e conferindo o arquivo…" : "Importando…"}
        </p>
      )}
      {erro && <MostraRecado recado={{ tom: "negativo", texto: erro }} />}
      {resultado && <Resultado r={resultado} />}
    </div>
  )
}

export function Planilha() {
  return (
    <Bloco indice="01 · CSV · XLSX" titulo="Planilha (CSV ou Excel)"
           descricao="Receitas e despesas, operações de investimento ou proventos em planilha própria. Simule antes de importar.">
      <Releitura buscar={buscarPlanilha} versao={0}>{(tela) => <Fluxo tela={tela} />}</Releitura>
    </Bloco>
  )
}
