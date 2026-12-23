import { useEffect, useId, useState } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { casasFixas, decimal, moeda } from "@/lib/format"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import {
  buscarEncaixe, calcularEncaixe,
  type CalculoEncaixe, type EncaixeInicial, type LinhaQueda, type ResultadoEncaixe, type ValorCampo,
} from "./estrategiaApi"

// "Quanto de bolsa combina com a queda que você aguenta?" A conta e os textos vêm da API; aqui só a pergunta em
// reais, o controle e a tabela. Nada muda a divisão salva, e o plano acima do limite só recebe aviso.

const ESPERA_MS = 300
const CHAVE_QUEDA = "max_drawdown_tolerance_pct"

const APARENCIA: Record<ResultadoEncaixe["situacao"], { rotulo: string; cor: string }> = {
  CABE: { rotulo: "✅ Dentro do limite", cor: "var(--cor-positivo)" },
  PASSA: { rotulo: "⚠️ Acima do limite", cor: "var(--cor-alerta)" },
  INDEFINIDO: { rotulo: "❔ Conta incompleta", cor: "var(--cor-info)" },
  FALTA_RESPOSTA: { rotulo: "❔ Falta uma resposta", cor: "var(--cor-info)" },
}

const pct = (v: number) => `${casasFixas(v, Number.isInteger(v) ? 0 : 1)}%`

/** Texto do campo opcional: vazio é "não sei" (null); fora de 0–100 não vai para a API. */
function lerRf(texto: string): { valor: number | null; invalido: boolean } {
  if (texto.trim() === "") return { valor: null, invalido: false }
  const v = Number(texto.replace(",", "."))
  return Number.isFinite(v) && v >= 0 && v <= 100 ? { valor: v, invalido: false } : { valor: null, invalido: true }
}

function Resultado({ titulo, r }: { titulo: string; r: ResultadoEncaixe }) {
  const { rotulo, cor } = APARENCIA[r.situacao]
  return (
    <section aria-label={titulo} className="rounded-md border border-l-4 px-3 py-2 text-sm"
             style={{ borderColor: "var(--borda)", borderLeftColor: cor }}>
      <h4 className="font-semibold">{titulo}</h4>
      <p className="font-medium" style={{ color: cor }}>{rotulo}</p>
      <p className="mt-1">{r.motivo}</p>
      {r.passado && <p className="mt-1">{r.passado}</p>}
      {r.avisos.length > 0 && (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-xs" style={estiloSuave}>
          {r.avisos.map((a) => <li key={a}>{a}</li>)}
        </ul>
      )}
    </section>
  )
}

function colunas(tabela: LinhaQueda[], conta: CalculoEncaixe | null): Coluna<LinhaQueda>[] {
  const teto = conta?.plano.teto_pct ?? null
  const plano = conta && conta.plano.oscila_pct === conta.plano.oscila_max_pct ? conta.plano.oscila_pct : null
  // A tabela anda de 5 em 5: o limite marca a linha de baixo e o plano, a de cima, para nunca suavizar.
  const linhaTeto = teto === null ? null : tabela.filter((l) => l.oscila_pct <= teto).at(-1)?.oscila_pct
  const linhaPlano = plano === null ? null : tabela.find((l) => l.oscila_pct >= plano)?.oscila_pct
  const marca = (v: number) => [
    v === linhaTeto && teto !== null ? `seu limite: ${pct(teto)}` : "",
    v === linhaPlano && plano !== null ? `seu plano: ${pct(plano)}` : "",
  ].filter(Boolean).join(" · ")
  return [
    { chave: "oscila", rotulo: "Parte que oscila", alinhar: "esq", valor: (l) => l.oscila_pct,
      formatar: (v) => [pct(Number(v)), marca(Number(v))].filter(Boolean).join(" ◀ ") },
    { chave: "brasil", rotulo: "Maior queda no Brasil", valor: (l) => l.brasil_pct, formatar: (v) => pct(Number(v)) },
    { chave: "outros", rotulo: "Maior queda no país do meio", valor: (l) => l.outros_paises_pct,
      formatar: (v) => pct(Number(v)),
      ajuda: "De 22 mercados, metade caiu mais do que isso e metade caiu menos." },
  ]
}

type Conta = { id: string; dados?: CalculoEncaixe; erro?: string }

function Painel({ d, revisao, ocupado, salvar }: {
  d: EncaixeInicial
  revisao: string
  ocupado: boolean
  salvar?: (revisao: string | null, valores: Record<string, ValorCampo>) => void
}) {
  const idRf = useId()
  // O que a pessoa mexeu vale até a resposta salva mudar; aí a salva manda.
  const [mexida, setMexida] = useState<{ base: number | null; valor: number } | null>(null)
  const [textoRf, setTextoRf] = useState("")
  const [conta, setConta] = useState<Conta | null>(null)

  const salva = d.queda_salva_pct
  const queda = mexida && mexida.base === salva ? mexida.valor : salva
  const { valor: rf, invalido } = lerRf(textoRf)
  const id = `${revisao}|${queda}|${rf}`
  const pedir = queda !== null && !invalido

  useEffect(() => {
    if (!pedir) return
    let ativo = true
    const relogio = setTimeout(() => {
      calcularEncaixe(queda, rf).then(
        (dados) => { if (ativo) setConta({ id, dados }) },
        (e: unknown) => { if (ativo) setConta({ id, erro: e instanceof Error ? e.message : String(e) }) },
      )
    }, ESPERA_MS)
    return () => { ativo = false; clearTimeout(relogio) }
  }, [id, pedir, queda, rf])

  // Conta de outra resposta não vale para esta.
  const atual = pedir && conta?.id === id ? conta : null
  const feita = atual?.dados ?? null

  return (
    <div className="space-y-3">
      <Avisos avisos={d.avisos} />
      <p className="text-sm" data-testid="pergunta-queda">
        {queda === null ? (
          <>Se sua carteira de {moeda(d.valor_carteira)} caísse e levasse um ano para voltar, até que valor você
            manteria o plano?</>
        ) : (
          <>Se sua carteira de {moeda(d.valor_carteira)} virasse{" "}
            <strong>{moeda(d.valor_carteira * (1 - queda / 100))}</strong> e levasse um ano para voltar, você manteria
            o plano?</>
        )}
      </p>
      {d.exemplo && <p className="text-xs" style={estiloSuave}>O valor de {moeda(d.valor_carteira)} é um exemplo.</p>}
      <label className="block text-sm">
        <span>Queda que você aguenta: <strong>{queda === null ? "sem resposta" : pct(queda)}</strong></span>
        <input type="range" className="mt-1 block w-full max-w-xl" min={0} max={100} step={1} value={queda ?? 0}
               aria-label="Queda que você aguenta" aria-valuetext={queda === null ? "sem resposta" : pct(queda)}
               onChange={(e) => setMexida({ base: salva, valor: Number(e.target.value) })} />
      </label>
      {queda === null && (
        <p role="status" className="text-sm">
          Você ainda não respondeu. Mova o controle até a maior queda que você aguentaria sem vender.
        </p>
      )}
      <div className="text-sm">
        <label htmlFor={idRf}>Quanto da sua renda fixa é IPCA+ ou prefixado? (opcional, em %)</label>
        <input id={idRf} inputMode="decimal" className={`${classeCampo} ml-2 w-20`} style={estiloCampo} value={textoRf}
               aria-invalid={invalido} onChange={(e) => setTextoRf(e.target.value)} />
        <p className="text-xs" style={invalido ? { color: "var(--cor-negativo)" } : estiloSuave}>
          {invalido ? "Digite um número de 0 a 100."
            : "Esses títulos também oscilam. A resposta entra só na conta do plano e não fica salva."}
        </p>
      </div>

      {pedir && !atual && <p role="status" className="text-sm" style={estiloSuave}>Calculando…</p>}
      {atual?.erro && <p role="alert" className="text-sm" style={{ color: "var(--cor-negativo)" }}>{atual.erro}</p>}
      {feita && (
        <>
          {feita.teto && <p className="text-sm font-medium">{feita.teto}</p>}
          <div className="grid gap-3 md:grid-cols-2">
            <Resultado titulo="Seu plano" r={feita.plano} />
            {feita.carteira && <Resultado titulo="Sua carteira de hoje" r={feita.carteira} />}
          </div>
          <Avisos avisos={feita.avisos.filter((a) => !d.avisos.includes(a))} />
        </>
      )}

      {queda !== null && queda !== salva && (d.rascunho && salvar ? (
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={ocupado}
                onClick={() => salvar(d.rascunho?.revisao ?? null, { [CHAVE_QUEDA]: queda })}>
          Salvar esta resposta na estratégia ({decimal(queda).replace(/,0+$/, "")}%)
        </button>
      ) : (
        <p className="text-xs" style={estiloSuave}>
          Esta resposta é só um teste. Para guardar, edite a estratégia e mude a queda máxima aceitável.
        </p>
      ))}

      <ul aria-label="Leia antes de usar" className="list-disc space-y-1 pl-5 text-sm">
        {d.avisos_fixos.map((a) => <li key={a}>{a}</li>)}
      </ul>
      <p className="text-xs" style={{ color: "var(--texto-suave)" }}>{d.legenda}</p>
      <Tabela rotulo="Parte que oscila e a maior queda do passado" colunas={colunas(d.tabela, feita)} linhas={d.tabela}
              idLinha={(l) => String(l.oscila_pct)} alturaMax={320} />
      <p className="text-xs" style={estiloSuave}>{d.origem}</p>
    </div>
  )
}

/** `revisao` muda quando a estratégia muda: a tela relê o que está salvo sem piscar. */
export function EncaixeQueda({ revisao, ocupado = false, salvar }: {
  revisao: string
  ocupado?: boolean
  salvar?: (revisao: string | null, valores: Record<string, ValorCampo>) => void
}) {
  const { estado, recarregar } = useDados(buscarEncaixe, revisao)
  const [ultimo, setUltimo] = useState<EncaixeInicial | null>(null)
  if (estado.tipo === "ok" && estado.dados !== ultimo) setUltimo(estado.dados)
  const dados = estado.tipo === "ok" ? estado.dados : ultimo

  return (
    <section aria-label="Quanto de bolsa combina com a queda que você aguenta" className="rounded-md border px-3 py-3"
             style={{ borderColor: "var(--borda)" }}>
      <h3 className="mb-2 text-base font-semibold">📉 Quanto de bolsa combina com a queda que você aguenta?</h3>
      {estado.tipo === "erro" ? (
        <div className="space-y-2 text-sm">
          <p>Não foi possível abrir esta conta: {estado.mensagem}</p>
          <button type="button" className={classeBotao} style={estiloCampo} onClick={recarregar}>Abrir de novo</button>
        </div>
      ) : dados ? (
        <Painel d={dados} revisao={revisao} ocupado={ocupado || estado.tipo === "carregando"} salvar={salvar} />
      ) : (
        <p className="text-sm" style={estiloSuave}>Carregando a conta…</p>
      )}
    </section>
  )
}
