import { useId, useState } from "react"
import { formatarCelula } from "./formatoIntegrada"
import type { ColunaIntegrada, RegistroIntegrada } from "./tipos"

// A composição da Seleção integrada em cards, no lugar da tabela larga. Fechado, o card
// mostra só o essencial; os demais campos que a API mandou aparecem ao pedir "Ver detalhes".
// Campo sem valor continua "—": o card não esconde a ausência nem a troca por zero.

const NO_RESUMO = ["Score", "DY recorrente", "P/VP"]
const NO_CABECALHO = ["Ticker", "Tipo", "Segmento", "Peso"]

const suave = { color: "var(--texto-suave)" }

function Campo({ coluna, linha }: { coluna: ColunaIntegrada; linha: RegistroIntegrada }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs" style={suave} title={coluna.ajuda ?? undefined}>{coluna.chave}</dt>
      <dd className="break-words text-sm font-semibold tabular-nums">{formatarCelula(coluna.formato, linha[coluna.chave])}</dd>
    </div>
  )
}

function CardFundo({ linha, colunas }: { linha: RegistroIntegrada; colunas: ColunaIntegrada[] }) {
  const [aberto, setAberto] = useState(false)
  const idDetalhes = useId()
  const ticker = String(linha.Ticker ?? "—")
  const peso = colunas.find((c) => c.chave === "Peso")
  const resumo = NO_RESUMO.flatMap((chave) => colunas.find((c) => c.chave === chave) ?? [])
  const detalhes = colunas.filter((c) => !NO_RESUMO.includes(c.chave) && !NO_CABECALHO.includes(c.chave))
  const grupo = [linha.Tipo, linha.Segmento].filter(Boolean).join(" · ")
  return (
    <li data-testid={`fundo-${ticker}`} className="flex flex-col rounded-lg border p-4"
        style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <div className="flex items-baseline justify-between gap-2">
        <strong className="text-base">{ticker}</strong>
        {peso && (
          <span className="text-lg font-semibold tabular-nums">
            <span className="sr-only">Peso </span>{formatarCelula(peso.formato, linha.Peso)}
          </span>
        )}
      </div>
      <p className="text-xs" style={suave}>{grupo || "—"}</p>
      <dl className="mt-3 grid grid-cols-3 gap-2">
        {resumo.map((c) => <Campo key={c.chave} coluna={c} linha={linha} />)}
      </dl>
      {detalhes.length > 0 && (
        <>
          <div id={idDetalhes} hidden={!aberto}>
            {aberto && (
              <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 border-t pt-3" style={{ borderColor: "var(--borda)" }}>
                {detalhes.map((c) => <Campo key={c.chave} coluna={c} linha={linha} />)}
              </dl>
            )}
          </div>
          <button type="button" aria-expanded={aberto} aria-controls={idDetalhes} onClick={() => setAberto((a) => !a)}
                  className="mt-3 self-start text-sm font-semibold" style={{ color: "var(--cor-info)" }}>
            {aberto ? "Ocultar detalhes" : "Ver detalhes"}{" "}<span className="sr-only">de {ticker}</span>
          </button>
        </>
      )}
    </li>
  )
}

export function CardsFundos({ colunas, linhas }: { colunas: ColunaIntegrada[]; linhas: RegistroIntegrada[] }) {
  if (!linhas.length) return null
  return (
    <ul aria-label="Carteira integrada" className="grid items-start gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {linhas.map((l, i) => <CardFundo key={String(l.Ticker ?? i)} linha={l} colunas={colunas} />)}
    </ul>
  )
}
