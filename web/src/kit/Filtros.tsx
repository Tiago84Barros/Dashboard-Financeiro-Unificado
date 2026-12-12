import { useCallback, useEffect, useRef, useState } from "react"
import { numeroNaFaixa } from "@/lib/faixa"
import { useRota } from "@/lib/rota"

/**
 * Filtro guardado na URL. `validos`, quando dado, lista os valores aceitos: um
 * valor da URL fora dela (link velho, digitado à mão) cai no `padrao`, para a
 * tela e o campo nunca divergirem.
 */
export function useFiltroUrl(nome: string, padrao: string, validos?: readonly string[]): [string, (valor: string) => void] {
  const { params, mudarParams } = useRota()
  const daUrl = params.get(nome)
  const valor = daUrl !== null && (!validos || validos.includes(daUrl)) ? daUrl : padrao
  const gravar = useCallback(
    (novo: string) => mudarParams({ [nome]: novo === padrao ? null : novo }),
    [mudarParams, nome, padrao],
  )
  return [valor, gravar]
}

const estiloCampo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" } as const

export function FiltroSelecao({ nome, rotulo, opcoes, padrao }: {
  nome: string; rotulo: string; opcoes: { valor: string; rotulo: string }[]; padrao: string
}) {
  const valores = opcoes.map((o) => o.valor)
  // Padrão fora das opções (erro de quem chama): cai na primeira, para o campo nunca ficar sem seleção.
  const padraoValido = valores.includes(padrao) ? padrao : (valores[0] ?? padrao)
  const [valor, gravar] = useFiltroUrl(nome, padraoValido, valores)
  return (
    <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--texto-suave)" }}>
      {rotulo}
      <select value={valor} onChange={(e) => gravar(e.target.value)} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}>
        {opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
      </select>
    </label>
  )
}

/** Caixa de seleção guardada na URL: marcada grava `1`; desmarcada limpa a chave. */
export function FiltroMarca({ nome, rotulo }: { nome: string; rotulo: string }) {
  const [valor, gravar] = useFiltroUrl(nome, "", ["", "1"])
  return (
    <label className="flex items-center gap-2 text-sm" style={{ color: "var(--texto-suave)" }}>
      <input type="checkbox" checked={valor === "1"} onChange={(e) => gravar(e.target.checked ? "1" : "")} />
      {rotulo}
    </label>
  )
}

export function FiltroBusca({ nome, rotulo, atrasoMs = 250 }: { nome: string; rotulo: string; atrasoMs?: number }) {
  const [daUrl, gravar] = useFiltroUrl(nome, "")
  const [texto, setTexto] = useState(daUrl)
  const relogio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const pendente = useRef(false)
  useEffect(() => () => clearTimeout(relogio.current), [])
  // Voltar/avançar muda a URL com o campo montado: o campo acompanha, a não ser que haja digitação ainda não gravada.
  useEffect(() => {
    if (!pendente.current) setTexto(daUrl)
  }, [daUrl])
  return (
    <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--texto-suave)" }}>
      {rotulo}
      <input type="search" value={texto} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}
             onChange={(e) => {
               const novo = e.target.value
               setTexto(novo)
               pendente.current = true
               clearTimeout(relogio.current)
               relogio.current = setTimeout(() => {
                 pendente.current = false
                 gravar(novo)
               }, atrasoMs)
             }} />
    </label>
  )
}

/** Número positivo da URL ("120.5"); vazio, zero, negativo ou texto não valem. */
function numeroPositivo(bruto: string): number | null {
  const n = bruto.trim() === "" ? NaN : Number(bruto)
  return Number.isFinite(n) && n > 0 ? n : null
}

/**
 * Campo numérico (≥ 0) guardado na URL depois de uma pausa na digitação. O padrão é "sem valor":
 * vazio, zero, negativo ou texto limpam a chave.
 */
export function FiltroNumero({ nome, rotulo, passo = 1, atrasoMs = 400 }: { nome: string; rotulo: string; passo?: number; atrasoMs?: number }) {
  const [daUrl, gravar] = useFiltroUrl(nome, "")
  const valorUrl = numeroPositivo(daUrl) === null ? "" : daUrl
  const [texto, setTexto] = useState(valorUrl)
  const relogio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const pendente = useRef(false)
  useEffect(() => () => clearTimeout(relogio.current), [])
  useEffect(() => {
    if (!pendente.current) setTexto(valorUrl)
  }, [valorUrl])
  return (
    <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--texto-suave)" }}>
      {rotulo}
      <input type="number" min={0} step={passo} value={texto} className="rounded-md border px-2 py-1.5 text-sm" style={estiloCampo}
             onChange={(e) => {
               const novo = e.target.value
               setTexto(novo)
               pendente.current = true
               clearTimeout(relogio.current)
               relogio.current = setTimeout(() => {
                 pendente.current = false
                 const n = numeroPositivo(novo)
                 gravar(n === null ? "" : String(n))
               }, atrasoMs)
             }} />
    </label>
  )
}

/**
 * Controle deslizante guardado na URL depois de uma pausa, como o `st.slider` do Streamlit. O padrão limpa a
 * chave; valor da URL fora da faixa cai no padrão, para a tela e o controle nunca divergirem.
 */
export function FiltroFaixa({ nome, rotulo, min, max, passo, padrao, casas = 2, sufixo = "", atrasoMs = 300 }: {
  nome: string; rotulo: string; min: number; max: number; passo: number; padrao: number
  casas?: number; sufixo?: string; atrasoMs?: number
}) {
  const [daUrl, gravar] = useFiltroUrl(nome, "")
  const valorUrl = numeroNaFaixa(daUrl, min, max) ?? padrao
  const [valor, setValor] = useState(valorUrl)
  const relogio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const pendente = useRef(false)
  useEffect(() => () => clearTimeout(relogio.current), [])
  useEffect(() => {
    if (!pendente.current) setValor(valorUrl)
  }, [valorUrl])
  return (
    <label className="flex flex-col gap-1 text-xs" style={{ color: "var(--texto-suave)" }}>
      <span>{rotulo}: <strong style={{ color: "var(--texto)" }}>{valor.toFixed(casas)}{sufixo}</strong></span>
      <input type="range" min={min} max={max} step={passo} value={valor} aria-label={rotulo}
             onChange={(e) => {
               const novo = Number(e.target.value)
               setValor(novo)
               pendente.current = true
               clearTimeout(relogio.current)
               relogio.current = setTimeout(() => {
                 pendente.current = false
                 gravar(novo === padrao ? "" : String(novo))
               }, atrasoMs)
             }} />
    </label>
  )
}
