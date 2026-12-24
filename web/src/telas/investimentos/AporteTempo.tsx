import { useEffect, useId, useState } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { casasFixas, moedaInteira } from "@/lib/format"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import {
  buscarAporte, calcularAporte,
  type AlavancaAporte, type AporteInicial, type CalculoAporte, type CenarioAporte, type ValorCampo,
} from "./estrategiaApi"

// "Quanto o aporte e o tempo pesam?" A conta e os textos vêm da API; aqui só os três campos e as tabelas. O painel só
// informa: grava apenas o aporte e o prazo, e só no clique.

const ESPERA_MS = 300
const VALOR_MAX = 1e12
const ANOS_MAX = 80

type Salvar = (revisao: string | null, valores: Record<string, ValorCampo>) => void
type Nome = "inicial" | "aporte" | "anos"

const CAMPOS: { nome: Nome; rotulo: string; max: number; erro: string }[] = [
  { nome: "inicial", rotulo: "Já investido (R$)", max: VALOR_MAX, erro: "Digite um valor em reais, como 1.500,50." },
  { nome: "aporte", rotulo: "Aporte por mês (R$)", max: VALOR_MAX, erro: "Digite um valor em reais, como 1.500,50." },
  { nome: "anos", rotulo: "Por quantos anos?", max: ANOS_MAX, erro: `Digite um número de 0 a ${ANOS_MAX}.` },
]

const NUMERO = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 })
const escrito = (v: number | null) => (v === null ? "" : NUMERO.format(v))

/** "1.500,50" e "1500,5" são o mesmo número; vazio é "sem resposta" (null). */
function ler(texto: string, max: number): { valor: number | null; invalido: boolean } {
  const t = texto.trim()
  if (t === "") return { valor: null, invalido: false }
  const milhar = /^\d{1,3}(\.\d{3})+(,\d*)?$/.test(t)
  const limpo = (milhar ? t.replace(/\./g, "") : t).replace(",", ".")
  const v = /^\d+\.?\d*$/.test(limpo) ? Number(limpo) : NaN
  return Number.isFinite(v) && v <= max ? { valor: v, invalido: false } : { valor: null, invalido: true }
}

const comSinal = (v: number, texto: string) => (v > 0 ? `+${texto}` : texto)

const COLUNAS_CENARIO: Coluna<CenarioAporte>[] = [
  { chave: "taxa", rotulo: "Acima da inflação", alinhar: "esq", valor: (l) => l.taxa_pct,
    formatar: (v) => `${casasFixas(Number(v), 0)}% ao ano` },
  { chave: "final", rotulo: "Valor no fim", valor: (l) => l.final, formatar: (v) => moedaInteira(Number(v)) },
  { chave: "colocado", rotulo: "Saiu do seu bolso", valor: (l) => l.colocado, formatar: (v) => moedaInteira(Number(v)) },
  { chave: "rendimento", rotulo: "Veio do rendimento", valor: (l) => l.rendimento,
    formatar: (v) => moedaInteira(Number(v)) },
  { chave: "virada", rotulo: "Rendimento passa o que você pôs", alinhar: "dir", valor: (l) => l.virada,
    formatar: (_v, l) => l?.virada_texto ?? "" },
]

const colunasAlavanca = (primeira: string): Coluna<AlavancaAporte>[] => [
  { chave: "texto", rotulo: primeira, alinhar: "esq", valor: (l) => l.texto },
  { chave: "diferenca", rotulo: "Muda no fim", alinhar: "dir", valor: (l) => l.diferenca,
    formatar: (v) => comSinal(Number(v), moedaInteira(Number(v))) },
  { chave: "pct", rotulo: "Em %", alinhar: "dir", valor: (l) => l.diferenca_pct,
    formatar: (v) => (v === null ? "—" : comSinal(Number(v), `${casasFixas(Number(v), 0)}%`)) },
]
const COLUNAS_DEPENDE = colunasAlavanca("Se você mudar")
const COLUNAS_NAO_DEPENDE = colunasAlavanca("Se acontecer")

function Alavancas({ titulo, colunas, linhas }: {
  titulo: string; colunas: Coluna<AlavancaAporte>[]; linhas: AlavancaAporte[]
}) {
  return (
    <div>
      <h4 className="mb-1 text-sm font-semibold">{titulo}</h4>
      <Tabela rotulo={titulo} colunas={colunas} linhas={linhas} idLinha={(l) => l.chave} />
    </div>
  )
}

function Resultado({ c }: { c: CalculoAporte }) {
  if (c.pergunta) return <p role="status" className="text-sm">{c.pergunta}</p>
  return (
    <>
      <p className="text-sm font-medium">{c.resumo}</p>
      <Tabela rotulo="Valor no fim em cada cenário" colunas={COLUNAS_CENARIO} linhas={c.cenarios}
              idLinha={(l) => String(l.taxa_pct)} />
      <Alavancas titulo="O que depende de você" colunas={COLUNAS_DEPENDE}
                 linhas={c.alavancas.filter((a) => a.controla)} />
      <Alavancas titulo="O que não depende de você" colunas={COLUNAS_NAO_DEPENDE}
                 linhas={c.alavancas.filter((a) => !a.controla)} />
      <p className="text-xs" style={estiloSuave}>Cada linha muda uma coisa só, no cenário de 4% ao ano.</p>
      <p className="text-sm">{c.queda}</p>
    </>
  )
}

function Sobra({ sobra }: { sobra: NonNullable<CalculoAporte["sobra"]> }) {
  if (!sobra.alerta) return <p className="text-xs" style={estiloSuave}>{sobra.texto}</p>
  return (
    <p role="note" className="rounded-md border border-l-4 px-3 py-2 text-sm"
       style={{ borderColor: "var(--borda)", borderLeftColor: "var(--cor-alerta)" }}>⚠️ {sobra.texto}</p>
  )
}

type Conta = { id: string; dados?: CalculoAporte; erro?: string }

function Painel({ d, revisao, ocupado, salvar }: {
  d: AporteInicial; revisao: string; ocupado: boolean; salvar?: Salvar
}) {
  const idBase = useId()
  // O que a pessoa escreveu vale até o valor salvo mudar; aí o salvo manda.
  const [escritos, setEscritos] = useState<Partial<Record<Nome, { base: number | null; texto: string }>>>({})
  const [conta, setConta] = useState<Conta | null>(null)

  const campos = CAMPOS.map((c) => {
    const salvo = d[c.nome]
    const novo = escritos[c.nome]
    return novo && novo.base === salvo
      ? { ...c, salvo, texto: novo.texto, ...ler(novo.texto, c.max) }
      : { ...c, salvo, texto: escrito(salvo), valor: salvo, invalido: false }
  })
  const [inicial, aporte, anos] = campos.map((c) => c.valor)
  const id = `${revisao}|${inicial}|${aporte}|${anos}`
  const pedir = !campos.some((c) => c.invalido)

  useEffect(() => {
    if (!pedir) return
    let ativo = true
    const relogio = setTimeout(() => {
      calcularAporte(inicial, aporte, anos).then(
        (dados) => { if (ativo) setConta({ id, dados }) },
        (e: unknown) => { if (ativo) setConta({ id, erro: e instanceof Error ? e.message : String(e) }) },
      )
    }, ESPERA_MS)
    return () => { ativo = false; clearTimeout(relogio) }
  }, [id, pedir, inicial, aporte, anos])

  // Conta de outros valores não vale para estes.
  const atual = pedir && conta?.id === id ? conta : null
  const feita = atual?.dados ?? null
  const mudou = feita?.mudou ?? {}
  const revisaoAberta = d.rascunho?.revisao ?? null

  return (
    <div className="space-y-3">
      <Avisos avisos={d.avisos} />
      <div className="grid gap-3 sm:grid-cols-3">
        {campos.map((c) => {
          const ajuda = c.nome === "inicial" ? "Vem da sua carteira. Mude à vontade: não fica salvo."
            : c.nome === "anos" && d.prazo ? `Na estratégia, você escolheu: ${d.prazo}.` : ""
          const nota = c.invalido ? c.erro : ajuda
          return (
            <div key={c.nome} className="text-sm">
              <label htmlFor={`${idBase}-${c.nome}`} className="block">{c.rotulo}</label>
              <input id={`${idBase}-${c.nome}`} inputMode="decimal" className={`${classeCampo} mt-1 w-full`}
                     style={estiloCampo} value={c.texto} placeholder="sem resposta" aria-invalid={c.invalido}
                     aria-describedby={nota ? `${idBase}-${c.nome}-nota` : undefined}
                     onChange={(e) => setEscritos((x) => ({ ...x, [c.nome]: { base: c.salvo, texto: e.target.value } }))} />
              {nota && (
                <p id={`${idBase}-${c.nome}-nota`} className="mt-1 text-xs"
                   style={c.invalido ? { color: "var(--cor-negativo)" } : estiloSuave}>{nota}</p>
              )}
            </div>
          )
        })}
      </div>

      {pedir && !atual && <p role="status" className="text-sm" style={estiloSuave}>Calculando…</p>}
      {atual?.erro && <p role="alert" className="text-sm" style={{ color: "var(--cor-negativo)" }}>{atual.erro}</p>}
      {feita && <Resultado c={feita} />}
      {feita?.sobra && <Sobra sobra={feita.sobra} />}

      {Object.keys(mudou).length > 0 && (d.rascunho && salvar ? (
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={ocupado}
                onClick={() => salvar(revisaoAberta, mudou)}>
          Salvar aporte e prazo na estratégia
        </button>
      ) : (
        <p className="text-xs" style={estiloSuave}>
          Isto é só um teste. Para guardar o aporte e o prazo, edite a estratégia.
        </p>
      ))}

      <ul aria-label="Leia antes de usar" className="list-disc space-y-1 pl-5 text-sm">
        {d.avisos_fixos.map((a) => <li key={a}>{a}</li>)}
      </ul>
      <p className="text-xs" style={estiloSuave}>{d.origem}</p>
    </div>
  )
}

/** `revisao` muda quando a estratégia muda: a tela relê o que está salvo sem piscar. */
export function AporteTempo({ revisao, ocupado = false, salvar }: {
  revisao: string; ocupado?: boolean; salvar?: Salvar
}) {
  const { estado, recarregar } = useDados(buscarAporte, revisao)
  const [ultimo, setUltimo] = useState<AporteInicial | null>(null)
  if (estado.tipo === "ok" && estado.dados !== ultimo) setUltimo(estado.dados)
  const dados = estado.tipo === "ok" ? estado.dados : ultimo

  return (
    <section aria-label="Quanto o aporte e o tempo pesam" className="rounded-md border px-3 py-3"
             style={{ borderColor: "var(--borda)" }}>
      <h3 className="text-base font-semibold">🌱 Quanto o aporte e o tempo pesam?</h3>
      <p className="mb-2 text-sm" style={estiloSuave}>
        Você não controla o rendimento. Controla quanto aporta, por quanto tempo e quanto paga de custo.
      </p>
      {estado.tipo === "erro" ? (
        <div className="space-y-2 text-sm">
          <p>Não foi possível abrir a conta do aporte: {estado.mensagem}</p>
          <button type="button" className={classeBotao} style={estiloCampo} onClick={recarregar}>
            Abrir a conta do aporte de novo
          </button>
        </div>
      ) : dados ? (
        <Painel d={dados} revisao={revisao} ocupado={ocupado || estado.tipo === "carregando"} salvar={salvar} />
      ) : (
        <p className="text-sm" style={estiloSuave}>Carregando a conta do aporte…</p>
      )}
    </section>
  )
}
