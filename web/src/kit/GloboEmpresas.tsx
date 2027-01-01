import { useEffect, useMemo, useState } from "react"
import type { ComponentType } from "react"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { buscarJson } from "@/lib/api"
import {
  contarEmpresas, empresasEscolhidas, juntarDados, ligacoesDaCarteira, ligacoesPorSetor, lugaresMaiores, porcento,
  todasAsEmpresas,
} from "./globo/geometria"
import type { DadoGlobo, Selecionada } from "./globo/geometria"

type Fonte = "eua" | "b3" | "fiis"
type Mercado = Fonte | "global"
type Fase = "ocioso" | "rodando" | "pronto" | "erro"
type Cena = ComponentType<import("react").ComponentProps<typeof import("./globo/GloboCena").default>>

const TEXTOS: Record<Mercado, { quem: string; onde: string; falta: string }> = {
  eua: { quem: "empresas", onde: "no estado ou país da sede", falta: "sem sede conhecida" },
  b3: { quem: "empresas", onde: "na cidade da sede", falta: "sem sede conhecida" },
  fiis: { quem: "fundos", onde: "nos estados", falta: "sem lugar informado" },
  global: { quem: "empresas e fundos", onde: "na sede ou nos estados onde investem", falta: "sem lugar conhecido" },
}
const FONTES: Record<Mercado, Fonte[]> = { eua: ["eua"], b3: ["b3"], fiis: ["fiis"], global: ["eua", "b3", "fiis"] }
const NOMES: Record<Fonte, string> = { eua: "Empresas Americanas", b3: "Empresas B3", fiis: "FIIs" }
const PAIS = { eua: "eua", b3: "brasil", fiis: "brasil", global: "americas" } as const
const numero = (n: number) => n.toLocaleString("pt-BR")
const NENHUMA: Selecionada[] = []

function temWebGL(): boolean {
  if (typeof WebGL2RenderingContext === "undefined") return false
  try {
    const contexto = document.createElement("canvas").getContext("webgl2")
    contexto?.getExtension("WEBGL_lose_context")?.loseContext()
    return contexto !== null
  } catch {
    return false
  }
}

/** Cada mercado vem da sua rota. O que faltar é devolvido pelo nome, para a legenda dizer. */
async function buscarDado(mercado: Mercado): Promise<{ dado: DadoGlobo | null; faltou: string[] }> {
  const fontes = FONTES[mercado]
  const respostas = await Promise.allSettled(
    fontes.map((f) => buscarJson<DadoGlobo | { disponivel: false }>(`/api/globo/${f}`)))
  const dados: DadoGlobo[] = []
  const faltou: string[] = []
  respostas.forEach((r, i) => {
    if (r.status === "fulfilled" && r.value.disponivel) dados.push(r.value)
    else faltou.push(NOMES[fontes[i]])
  })
  return { dado: dados.length === 0 ? null : dados.length === 1 ? dados[0] : juntarDados(dados), faltou }
}

/** Globo das telas de criação de portfólio. Sem 3D ou sem dado, não ocupa a tela. */
export function GloboEmpresas({ mercado, fase, selecionadas = NENHUMA }: {
  mercado: Mercado
  fase: Fase
  selecionadas?: Selecionada[]
}) {
  const [pronto, setPronto] = useState<{ Cena: Cena; dado: DadoGlobo; faltou: string[] } | null>(null)
  const [falhou, setFalhou] = useState(false)
  const parado = useMenosMovimento()

  useEffect(() => {
    if (!temWebGL()) return
    let ativo = true
    Promise.all([import("./globo/GloboCena"), buscarDado(mercado)]).then(([modulo, { dado, faltou }]) => {
      if (ativo && dado) setPronto({ Cena: modulo.default, dado, faltou })
    }).catch(() => { /* O globo é um extra: sem ele a tela segue como era. */ })
    return () => { ativo = false }
  }, [mercado])

  const dado = pronto?.dado
  // O texto como chave: a tela monta a lista de novo a cada desenho.
  const chave = fase === "pronto" ? JSON.stringify(selecionadas.map(({ ticker, peso }) => ({ ticker, peso }))) : "[]"
  const vista = useMemo(() => {
    if (!dado) return null
    const escolhidas = JSON.parse(chave) as Selecionada[]
    if (escolhidas.length) {
      const { pontos, semLugar, distribuicao } = empresasEscolhidas(dado, escolhidas)
      return { pontos, semLugar, distribuicao, ligacoes: ligacoesDaCarteira(pontos), daCarteira: true }
    }
    const pontos = todasAsEmpresas(dado)
    return { pontos, semLugar: dado.sem_lugar, distribuicao: [], ligacoes: ligacoesPorSetor(pontos), daCarteira: false }
  }, [dado, chave])

  if (!pronto || !vista || falhou) return null
  const t = TEXTOS[mercado]
  const { Cena } = pronto
  const total = contarEmpresas(vista.pontos)
  const estados = new Set(vista.pontos.map((p) => p.lugar)).size
  const onde = mercado === "fiis" ? `em ${numero(estados)} ${estados === 1 ? "estado" : "estados"}` : t.onde
  const maiores = lugaresMaiores(vista.pontos).map(([nome, n]) => `${nome} ${numero(n)}`).join(" · ")
  const resumo = vista.daCarteira
    ? `${numero(total)} ${t.quem} do portfólio, ${onde}`
    : `${numero(total)} ${t.quem}, ${onde}`
  const fora = vista.semLugar.length === 0 ? null
    : vista.daCarteira && mercado === "fiis"
      ? `Sem lugar informado: ${vista.semLugar.join(", ")}. Em geral, investem em dívida ou em cotas de outros fundos.`
    : vista.daCarteira ? `Fora do globo, ${t.falta}: ${vista.semLugar.join(", ")}.`
    : `${numero(vista.semLugar.length)} ${t.falta} ficaram fora do globo.`
  const observacoes = [
    !vista.daCarteira && `As linhas unem lugares com ${t.quem} do mesmo setor.`,
    vista.distribuicao.some((d) => d.tipo)
      && "Nem todo ponto é imóvel do fundo: a lista diz quando é de quem tomou empréstimo, de garantia ou de usina.",
    fora,
    pronto.faltou.length > 0 && `Não carregaram os lugares de ${pronto.faltou.join(" e ")}.`,
  ].filter(Boolean).join(" ")

  return (
    <figure className="my-4">
      <div className="w-full transition-[height] duration-700 motion-reduce:transition-none"
           style={{ height: vista.daCarteira ? "clamp(280px, min(42vh, 92vw), 400px)" : "clamp(300px, min(64vh, 92vw), 640px)" }}>
        <Cena pais={PAIS[mercado]} parado={parado}
              ritmo={fase === "rodando" ? "rodando" : vista.daCarteira ? "pronto" : "ocioso"}
              pontos={vista.pontos} ligacoes={vista.ligacoes} daCarteira={vista.daCarteira}
              descricao={`Globo com ${resumo}. ${maiores}`} aoFalhar={() => setFalhou(true)} />
      </div>
      <figcaption className="mx-auto mt-2 max-w-3xl text-center text-xs" style={{ color: "var(--texto-suave)" }}>
        <p><strong style={{ color: "var(--texto)" }}>{resumo}</strong>{maiores && ` · ${maiores}`}</p>
        {observacoes && <p>{observacoes}</p>}
      </figcaption>
      {vista.distribuicao.length > 0 && (
        <ul aria-label="Estados de cada fundo" className="mx-auto mt-3 grid max-w-3xl gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
          {vista.distribuicao.map(({ tickers, lugares, semEstado, tipo }) => (
            <li key={tickers} aria-label={tickers}>
              <strong>{tickers}</strong>{" "}
              <span style={{ color: "var(--texto-suave)" }}>
                {tipo ?? "imóveis do fundo"}: {lugares.map(([nome, parte]) => (parte === null ? nome : `${nome} ${porcento(parte)}`)).join(" · ")}
                {semEstado > 0 && ` · sem estado informado ${porcento(semEstado)}`}
              </span>
            </li>
          ))}
        </ul>
      )}
    </figure>
  )
}
