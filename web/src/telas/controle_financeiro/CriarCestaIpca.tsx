import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { moeda } from "@/lib/format"
import { classeBotao, estiloBotao, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { buscarGruposCestaIpca, criarCestaGruposIpca } from "./api"
import type { GruposCestaIpca } from "./tipos"
import { useGravacaoLancamento } from "./useGravacaoLancamento"

const pct = (v: number) => `${(v * 100).toFixed(1).replace(".", ",")}%`

function Formulario({ g, aoGravar }: { g: GruposCestaIpca; aoGravar: () => void }) {
  const [marcados, setMarcados] = useState<Record<string, boolean>>({})
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(() => {
    setMarcados({})
    aoGravar()
  })
  const escolhidos = g.grupos.filter((x) => marcados[x.nome])
  const gastoEscolhido = escolhidos.reduce((a, x) => a + x.gasto, 0)

  function criar() {
    if (escolhidos.length === 0) return setRecado({ tom: "erro", texto: "Marque pelo menos um grupo." })
    if (gastoEscolhido <= 0) return setRecado({ tom: "erro", texto: "Os grupos marcados não têm gasto no período." })
    void rodar(() => criarCestaGruposIpca({ grupos: escolhidos.map((x) => x.nome) }))
  }

  return (
    <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); criar() }}>
      <p className="text-xs" style={estiloSuave}>
        Marque os grupos do IPCA que você consome. O peso de cada um vem do seu gasto real entre {g.janela.inicio} e {g.janela.fim} (exclusivo),
        não dos pesos do IBGE.
      </p>
      {g.gravacao_desligada && <p role="status" className="text-sm" style={estiloSuave}>{g.gravacao_desligada}</p>}
      <fieldset disabled={ocupado} className="grid gap-1">
        {g.grupos.map((x) => (
          <label key={x.nome} className="flex items-center justify-between gap-3 text-sm">
            <span className="flex items-center gap-2">
              <input type="checkbox" checked={!!marcados[x.nome]} aria-label={x.nome}
                     onChange={(e) => setMarcados((m) => ({ ...m, [x.nome]: e.target.checked }))} />
              <strong className="font-medium">{x.nome}</strong>
            </span>
            <span style={estiloSuave}>{moeda(x.gasto)} · {pct(x.peso)} do gasto mapeado</span>
          </label>
        ))}
      </fieldset>
      {g.fora.length > 0 && (
        <details className="text-xs" style={estiloSuave}>
          <summary className="cursor-pointer">Ficou fora da conta ({g.fora.length})</summary>
          <ul className="mt-1 grid gap-1">
            {g.fora.map((f) => <li key={`${f.categoria}-${f.motivo}`}>{f.categoria}: {moeda(f.total)} — {f.motivo}</li>)}
          </ul>
        </details>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>
          {ocupado ? "Criando…" : "Criar cesta e calcular"}
        </button>
        <RecadoDoEditor recado={recado} />
      </div>
    </form>
  )
}

/** "Criar nova cesta pessoal": cada cesta é nova e imutável (só acréscimo). Fechado até o usuário abrir. */
export function CriarCestaIpca({ aoGravar }: { aoGravar: () => void }) {
  const [aberto, setAberto] = useState(false)
  return (
    <section className="mt-6 rounded-lg border p-3" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <button type="button" className={classeBotao} style={estiloBotao} aria-expanded={aberto} onClick={() => setAberto((a) => !a)}>
        {aberto ? "Fechar nova cesta" : "🧺 Criar nova cesta pessoal"}
      </button>
      {aberto && (
        <div className="mt-3">
          <CarregaDados discreto chave="grupos-cesta-ipca" buscar={buscarGruposCestaIpca}>
            {(g) => <Formulario g={g} aoGravar={aoGravar} />}
          </CarregaDados>
        </div>
      )}
    </section>
  )
}
