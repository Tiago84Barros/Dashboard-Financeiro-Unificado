import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { numeroDoCampo } from "@/telas/investimentos/editoresApi"
import { buscarOpcoesCestaIpca, criarCestaIpca } from "./api"
import type { OpcoesCestaIpca } from "./tipos"
import { useGravacaoLancamento } from "./useGravacaoLancamento"

/** Peso válido do campo (0 a 1); vazio, inválido ou fora da faixa não entra na cesta. */
function pesoDoCampo(texto: string): number | null {
  const n = numeroDoCampo(texto)
  return n === null || n <= 0 || n > 1 ? null : n
}

function Formulario({ o, aoGravar }: { o: OpcoesCestaIpca; aoGravar: () => void }) {
  const [campos, setCampos] = useState<Record<string, string>>({})
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(() => {
    setCampos({})
    aoGravar()
  })

  const pesos: Record<string, number> = {}
  for (const [codigo, texto] of Object.entries(campos)) {
    const n = pesoDoCampo(texto)
    if (n !== null) pesos[codigo] = n
  }
  const soma = Object.values(pesos).reduce((a, b) => a + b, 0)
  const foraDaFaixa = Object.values(campos).some((t) => t.trim() !== "" && pesoDoCampo(t) === null && numeroDoCampo(t) !== 0)

  function criar() {
    if (foraDaFaixa) return setRecado({ tom: "erro", texto: "Cada peso vai de 0 a 1." })
    if (Object.keys(pesos).length === 0) return setRecado({ tom: "erro", texto: "Selecione pelo menos um subitem com peso > 0." })
    void rodar(() => criarCestaIpca({ pesos }))
  }

  return (
    <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); criar() }}>
      <p className="text-xs" style={estiloSuave}>Selecione os subitens e informe a participação de cada um no seu orçamento mapeado.</p>
      {o.gravacao_desligada && <p role="status" className="text-sm" style={estiloSuave}>{o.gravacao_desligada}</p>}
      <fieldset disabled={ocupado} className="grid gap-2">
        {o.grupos.map((g) => (
          <details key={g.nome} open className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
            <summary className="cursor-pointer text-sm font-medium">{g.nome} ({g.subitens.length} subitens)</summary>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {g.subitens.map((s) => (
                <label key={s.codigo} className="flex items-center justify-between gap-3 text-sm">
                  <strong className="font-medium">{s.nome}</strong>
                  <input inputMode="decimal" aria-label={`Peso de ${s.nome}`}
                         className={`${classeCampo} w-28`} style={estiloCampo} placeholder="0.0000"
                         value={campos[s.codigo] ?? ""}
                         onChange={(e) => setCampos((c) => ({ ...c, [s.codigo]: e.target.value }))} />
                </label>
              ))}
            </div>
          </details>
        ))}
      </fieldset>
      {soma > 0 && (
        <p className="text-xs" style={estiloSuave}>Soma dos pesos informados: {soma.toFixed(4)}</p>
      )}
      {soma > 0 && Math.abs(soma - 1) > o.tolerancia_soma && (
        <p role="status" className="text-sm" style={{ color: "var(--cor-alerta)" }}>
          Os pesos devem somar 1.0 (atual: {soma.toFixed(4)}). Serão normalizados ao confirmar.
        </p>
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
          <CarregaDados chave="opcoes-cesta-ipca" buscar={buscarOpcoesCestaIpca}>
            {(o) => o.mensagem_vazia
              ? <p role="alert" className="text-sm" style={{ color: "var(--cor-negativo)" }}>{o.mensagem_vazia}</p>
              : <Formulario o={o} aoGravar={aoGravar} />}
          </CarregaDados>
        </div>
      )}
    </section>
  )
}
