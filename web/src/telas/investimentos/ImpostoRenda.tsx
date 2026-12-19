import { Abas } from "@/kit/Abas"
import { Avisos } from "@/kit/Avisos"
import { CarregaDados } from "@/kit/CarregaDados"
import { useFiltroUrl } from "@/kit/Filtros"
import { KpiCard } from "@/kit/KpiCard"
import { Secao } from "@/kit/Secao"
import { Tabela } from "@/kit/Tabela"
import type { Valor } from "@/kit/Tabela"
import { TextoSimples } from "@/kit/TextoSimples"
import { moeda } from "@/lib/format"
import { buscarImpostoRenda } from "./api"
import { DetalhesTecnicos } from "@/kit/DetalhesTecnicos"
import type { ApuracaoIR, BlocoFichaIR, CardIR, DeclaracaoIR, ImpostoRendaPayload, TabelaValoresIR } from "./tipos"

const estiloCampo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const
const suave = { color: "var(--texto-suave)" } as const

/** Número já formatado pela API ("1.234,56", "-10,00"): só decide o alinhamento. */
const pareceNumero = (v: string) => /^-?[\d.]+,\d+$/.test(v)

function Info({ texto }: { texto: string }) {
  return (
    <p role="status" className="rounded-md border px-3 py-2 text-sm"
       style={{ borderColor: "var(--borda)", color: "var(--cor-info)" }}>ℹ️ {texto}</p>
  )
}

function SeletorAno({ p, gravar }: { p: ImpostoRendaPayload; gravar: (v: string) => void }) {
  if (p.anos.length === 0 || p.ano === null) return null
  return (
    <label className="flex max-w-xs flex-col gap-1 text-xs" style={suave}>
      Ano-calendário
      <select value={p.ano} onChange={(e) => gravar(e.target.value)} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}>
        {p.anos.map((a) => <option key={a.valor} value={a.valor}>{a.rotulo}</option>)}
      </select>
    </label>
  )
}

function Cards({ cards }: { cards: CardIR[] }) {
  if (cards.length === 0) return null
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map((c, i) => (
        // A explicação do card aparece ao passar o mouse (no Streamlit era o "?" do card).
        <div key={c.id} title={c.ajuda ?? undefined}>
          <KpiCard id={`ir-${c.id}`} titulo={c.titulo} valor={c.valor} detalhe={c.detalhe} tom={c.tom} atrasoMs={i * 40} quebraValor />
        </div>
      ))}
    </div>
  )
}

/** Ficha da declaração: os valores chegam formatados da API, então a tabela só os mostra (sem reordenar texto). */
function TabelaFicha({ colunas, linhas, larga, rotulo }: { colunas: string[]; linhas: Record<string, string>[]; larga: string | null; rotulo: string }) {
  return (
    <div className="overflow-x-auto">
      <table aria-label={rotulo} className="w-full text-sm">
        <thead>
          <tr>
            {colunas.map((c) => (
              <th key={c} scope="col" className="whitespace-nowrap px-2 py-1 text-left font-semibold"
                  style={c === larga ? { minWidth: "18rem" } : undefined}>{c}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {linhas.map((l, i) => (
            <tr key={i} className="border-t" style={{ borderColor: "var(--borda)" }}>
              {colunas.map((c) => {
                const v = l[c] ?? ""
                return <td key={c} className={`px-2 py-1 ${pareceNumero(v) ? "whitespace-nowrap text-right tabular-nums" : "text-left"}`}>{v}</td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Bloco({ b, rotulo }: { b: BlocoFichaIR; rotulo: string }) {
  if (b.tipo === "tabela") return <TabelaFicha colunas={b.colunas} linhas={b.linhas} larga={b.larga} rotulo={rotulo} />
  if (b.tipo === "legenda") return <div className="text-xs" style={suave}><TextoSimples texto={b.texto} /></div>
  if (b.tipo === "subtitulo") return <h4 className="pt-2 text-sm font-semibold">{b.texto}</h4>
  if (b.tipo === "lista") return <TextoSimples texto={b.itens.map((t) => `- ${t}`).join("\n")} />
  return <TextoSimples texto={b.texto} />
}

function Declaracao({ d }: { d: DeclaracaoIR }) {
  return (
    <Secao titulo={`📑 ${d.titulo}`} subtitulo={d.subtitulo}>
      {d.aviso_falha && <p role="alert" className="mb-3 text-sm" style={{ color: "var(--cor-alerta)" }}>⚠️ {d.aviso_falha}</p>}
      <Abas rotulo="Fichas da declaração" nome="ficha" abas={d.abas.map((a) => ({
        id: a.id,
        rotulo: a.rotulo,
        conteudo: (
          <div className="space-y-3">
            {a.blocos.map((b, i) => <Bloco key={i} b={b} rotulo={`${a.rotulo} — tabela ${i + 1}`} />)}
          </div>
        ),
      }))} />
      {d.rodape.length > 0 && (
        <div className="mt-3 space-y-1 text-xs" style={suave}>
          {/* Texto puro: o asterisco que abre a legenda é literal, não ênfase. */}
          {d.rodape.map((r) => <p key={r}>{r}</p>)}
        </div>
      )}
    </Secao>
  )
}

/** Número fora das colunas de R$ (ex.: "Meses incompletos") sai como contagem, sem casas decimais. */
const formatarContagem = (v: Valor) => (typeof v === "number" ? v.toLocaleString("pt-BR") : (v ?? "N/D"))

/** Tabela de valores crus: a API diz quais colunas são R$; a web só formata. */
function TabelaValores({ t, rotulo, chaveLinha }: { t: TabelaValoresIR; rotulo: string; chaveLinha: string }) {
  const moedas = new Set(t.colunas_moeda)
  return (
    <Tabela<Record<string, Valor>>
      rotulo={rotulo}
      linhas={t.linhas}
      idLinha={(l) => String(l[chaveLinha])}
      colunas={t.colunas.map((c) => ({
        chave: c,
        rotulo: c,
        valor: (l) => l[c] ?? null,
        formatar: moedas.has(c) ? (v: Valor) => (typeof v === "number" ? moeda(v) : "N/D") : formatarContagem,
      }))}
    />
  )
}

function Apuracao({ a }: { a: ApuracaoIR }) {
  return (
    <Secao titulo={`📅 ${a.titulo}`} subtitulo={a.subtitulo}>
      {a.linhas.length > 0
        ? <TabelaValores t={a} rotulo={a.titulo} chaveLinha="Mês" />
        : a.vazio && <p className="text-sm" style={suave}>{a.vazio}</p>}
      {a.resumo && (
        <div className="mt-4">
          <h4 className="mb-2 text-sm font-semibold">🗂️ {a.resumo.titulo}</h4>
          <TabelaValores t={a.resumo} rotulo={a.resumo.titulo} chaveLinha="Ano" />
        </div>
      )}
      <details className="mt-4 rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
        <summary className="cursor-pointer text-sm font-semibold">{a.regras_titulo}</summary>
        <div className="mt-2"><TextoSimples texto={a.regras} /></div>
      </details>
    </Secao>
  )
}

function Conteudo({ p, gravar }: { p: ImpostoRendaPayload; gravar: (v: string) => void }) {
  const t = p.tela
  const avisos: string[] = []
  const detalhes = [...p.detalhes]
  for (const aviso of p.avisos) {
    if (/^Venda de .+ sem custo de aquisição conhecido\.$/.test(aviso) ||
        aviso.startsWith("Evento da Movimentação não aplicado:")) {
      detalhes.push(aviso)
    } else {
      avisos.push(aviso)
    }
  }
  return (
    <div className="space-y-4">
      <header>
        <h3 className="text-lg font-semibold">🧾 {p.titulo}</h3>
        <p className="mt-1 text-sm" style={suave}>{p.subtitulo}</p>
      </header>
      {p.info && <Info texto={p.info} />}
      <SeletorAno p={p} gravar={gravar} />
      {t && (
        <>
          {t.info && <Info texto={t.info} />}
          {t.vazio && <Info texto={t.vazio} />}
          <Cards cards={t.cards} />
          {t.declaracao && <Declaracao d={t.declaracao} />}
          {t.apuracao && <Apuracao a={t.apuracao} />}
        </>
      )}
      <Avisos avisos={avisos} />
      <DetalhesTecnicos detalhes={detalhes} />
    </div>
  )
}

/** Aba 🧾 Imposto de Renda: o ano escolhido fica na URL (`irpf_ano`); vazio = o ano que a API sugere. */
export function ImpostoRenda() {
  const [ano, gravar] = useFiltroUrl("irpf_ano", "")
  return (
    <CarregaDados buscar={() => buscarImpostoRenda(ano || null)} chave={ano}>
      {(p) => <Conteudo p={p} gravar={gravar} />}
    </CarregaDados>
  )
}
