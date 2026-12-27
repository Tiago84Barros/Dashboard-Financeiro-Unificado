import { Fragment } from "react"

type Bloco = { tipo: "p"; texto: string } | { tipo: "ol" | "ul"; itens: string[] }

/** Quebra o texto do servidor em parágrafos e listas ("1. " e "- "). Linhas em branco separam. */
function blocosDoTexto(texto: string): Bloco[] {
  const blocos: Bloco[] = []
  for (const bruta of texto.split("\n")) {
    const linha = bruta.trim()
    if (!linha) continue
    const ol = /^\d+\.\s+(.*)$/.exec(linha)
    const ul = /^-\s+(.*)$/.exec(linha)
    const ultimo = blocos[blocos.length - 1]
    if (ol || ul) {
      const tipo = ol ? "ol" : "ul"
      const item = (ol ?? ul)![1]
      if (ultimo && ultimo.tipo === tipo) ultimo.itens.push(item)
      else blocos.push({ tipo, itens: [item] })
    } else {
      blocos.push({ tipo: "p", texto: linha })
    }
  }
  return blocos
}

export function Inline({ texto }: { texto: string }) {
  return (
    <>
      {texto.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g).map((p, i) => {
        if (p.length > 4 && p.startsWith("**") && p.endsWith("**")) return <strong key={i}>{p.slice(2, -2)}</strong>
        if (p.length > 2 && p.startsWith("*") && p.endsWith("*")) return <em key={i}>{p.slice(1, -1)}</em>
        if (p.length > 2 && p.startsWith("`") && p.endsWith("`")) {
          return (
            <code key={i} className="rounded px-1 text-[0.85em]" style={{ background: "var(--borda)" }}>
              {p.slice(1, -1)}
            </code>
          )
        }
        return <Fragment key={i}>{p}</Fragment>
      })}
    </>
  )
}

/** Texto simples (negrito, itálico, código, listas) como elementos React. Nunca injeta HTML. */
export function TextoSimples({ texto }: { texto: string }) {
  return (
    <div className="space-y-2 text-sm">
      {blocosDoTexto(texto).map((b, i) => {
        if (b.tipo === "p") return <p key={i}><Inline texto={b.texto} /></p>
        const Lista = b.tipo === "ol" ? "ol" : "ul"
        return (
          <Lista key={i} className={b.tipo === "ol" ? "list-decimal pl-5" : "list-disc pl-5"}>
            {b.itens.map((t, j) => <li key={j}><Inline texto={t} /></li>)}
          </Lista>
        )
      })}
    </div>
  )
}
