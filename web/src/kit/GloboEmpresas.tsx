import { useEffect, useMemo, useState } from "react"
import type { ComponentType } from "react"
import { useMenosMovimento } from "@/hooks/useMenosMovimento"
import { buscarJson } from "@/lib/api"
import {
  empresasEscolhidas, ligacoesDaCarteira, ligacoesPorSetor, lugaresMaiores, todasAsEmpresas,
} from "./globo/geometria"
import type { DadoGlobo, Selecionada } from "./globo/geometria"

type Mercado = "eua" | "b3" | "fiis"
type Fase = "ocioso" | "rodando" | "pronto" | "erro"
type Cena = ComponentType<import("react").ComponentProps<typeof import("./globo/GloboCena").default>>

const TEXTOS: Record<Mercado, { quem: string; onde: string; falta: string; lugar: string }> = {
  eua: { quem: "empresas", onde: "no estado ou país da sede", falta: "sem sede conhecida", lugar: "estado" },
  b3: { quem: "empresas", onde: "na cidade da sede", falta: "sem sede conhecida", lugar: "cidade" },
  fiis: { quem: "fundos", onde: "no estado onde têm mais imóveis", falta: "sem local dos imóveis informado", lugar: "estado" },
}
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

/** Globo das telas de criação de portfólio. Sem 3D ou sem dado, não ocupa a tela. */
export function GloboEmpresas({ mercado, fase, selecionadas = NENHUMA }: {
  mercado: Mercado
  fase: Fase
  selecionadas?: Selecionada[]
}) {
  const [pronto, setPronto] = useState<{ Cena: Cena; dado: DadoGlobo } | null>(null)
  const [falhou, setFalhou] = useState(false)
  const parado = useMenosMovimento()

  useEffect(() => {
    if (!temWebGL()) return
    let ativo = true
    Promise.all([
      import("./globo/GloboCena"),
      buscarJson<DadoGlobo | { disponivel: false }>(`/api/globo/${mercado}`),
    ]).then(([modulo, dado]) => {
      if (ativo && dado.disponivel) setPronto({ Cena: modulo.default, dado })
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
      const { pontos, semLugar } = empresasEscolhidas(dado, escolhidas)
      return { pontos, semLugar, ligacoes: ligacoesDaCarteira(pontos), daCarteira: true }
    }
    const pontos = todasAsEmpresas(dado)
    return { pontos, semLugar: dado.sem_lugar, ligacoes: ligacoesPorSetor(pontos), daCarteira: false }
  }, [dado, chave])

  if (!pronto || !vista || falhou) return null
  const t = TEXTOS[mercado]
  const { Cena } = pronto
  const temPeso = selecionadas.some((s) => s.peso != null)
  const total = vista.pontos.length
  const maiores = lugaresMaiores(vista.pontos).map(([nome, n]) => `${nome} ${numero(n)}`).join(" · ")
  const resumo = vista.daCarteira
    ? `${numero(total)} ${t.quem} do portfólio, ${t.onde}`
    : `${numero(total)} ${t.quem}, ${t.onde}`
  const fora = vista.semLugar.length === 0 ? null
    : vista.daCarteira ? `Fora do globo, ${t.falta}: ${vista.semLugar.join(", ")}.`
    : `${numero(vista.semLugar.length)} ${t.falta} ficaram fora do globo.`

  return (
    <figure className="my-4">
      <div className="w-full transition-[height] duration-700 motion-reduce:transition-none"
           style={{ height: vista.daCarteira ? "clamp(280px, min(42vh, 92vw), 400px)" : "clamp(300px, min(64vh, 92vw), 640px)" }}>
        <Cena pais={mercado === "eua" ? "eua" : "brasil"} parado={parado}
              ritmo={fase === "rodando" ? "rodando" : vista.daCarteira ? "pronto" : "ocioso"}
              pontos={vista.pontos} ligacoes={vista.ligacoes} daCarteira={vista.daCarteira}
              descricao={`Globo com ${resumo}. ${maiores}`} aoFalhar={() => setFalhou(true)} />
      </div>
      <figcaption className="mx-auto mt-2 max-w-3xl text-center text-xs" style={{ color: "var(--texto-suave)" }}>
        <p><strong style={{ color: "var(--texto)" }}>{resumo}</strong>{maiores && ` · ${maiores}`}</p>
        <p>
          {vista.daCarteira ? `${temPeso ? "O tamanho do ponto segue o peso; as" : "As"} linhas unem o portfólio. `
            : "As linhas unem lugares com empresas do mesmo setor. ".replace("empresas", t.quem)}
          {`Quem divide ${t.lugar === "cidade" ? "a mesma cidade" : "o mesmo estado"} aparece lado a lado, só para caber. `}
          {fora}
        </p>
        <p>Fonte: {dado?.fonte}</p>
      </figcaption>
    </figure>
  )
}
