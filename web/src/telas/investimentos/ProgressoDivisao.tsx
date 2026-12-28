import { useId, useState } from "react"
import { useDados } from "@/hooks/useDados"
import { Avisos } from "@/kit/Avisos"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { casasFixas, moedaInteira } from "@/lib/format"
import { classeBotao, estiloBotao, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { buscarDivisao, type LinhaDivisao, type PainelDivisao, type ValorCampo } from "./estrategiaApi"

// "Sua carteira e a divisão alvo". A conta e os textos vêm da API. O painel só informa: a divisão dos estudos só entra
// na estratégia no clique da pessoa, e só na tela que tem um rascunho aberto.

type Salvar = (revisao: string | null, valores: Record<string, ValorCampo>) => void

const TITULO = "🎯 Sua carteira e a divisão alvo"
const pct = (v: number) => `${casasFixas(v, 1)}%`

const colunas = (aporte: number | null): Coluna<LinhaDivisao>[] => [
  { chave: "rotulo", rotulo: "Classe", alinhar: "esq", valor: (l) => l.rotulo },
  { chave: "atual", rotulo: "Hoje", alinhar: "dir", valor: (l) => l.atual_pct, formatar: (v) => pct(Number(v)) },
  { chave: "alvo", rotulo: "Alvo", alinhar: "dir", valor: (l) => l.alvo_pct, formatar: (v) => pct(Number(v)) },
  { chave: "diferenca", rotulo: "Diferença", alinhar: "dir", valor: (l) => l.diferenca_pp,
    formatar: (v) => `${Number(v) > 0.05 ? "+" : ""}${casasFixas(Number(v), 1)}` , ajuda: "Hoje menos o alvo, em pontos." },
  { chave: "falta", rotulo: "Falta aportar", alinhar: "dir", valor: (l) => l.falta,
    formatar: (v) => moedaInteira(v as number | null), ajuda: "Para chegar no alvo sem vender nada." },
  ...(aporte ? [{ chave: "aportar", rotulo: "Do próximo aporte", alinhar: "dir" as const,
                  valor: (l: LinhaDivisao) => l.aportar, formatar: (v: unknown) => moedaInteira(Number(v)),
                  ajuda: "Quanto do aporte do mês cobre o que está mais longe do alvo." }] : []),
]

function Barra({ l }: { l: LinhaDivisao }) {
  return (
    <li className="text-xs">
      <div className="flex justify-between gap-2">
        <span>{l.rotulo}</span>
        <span style={estiloSuave}>{pct(l.atual_pct)} de {pct(l.alvo_pct)}</span>
      </div>
      <div className="relative mt-1 h-2 rounded-full" style={{ background: "var(--borda)" }} aria-hidden="true">
        <div className="h-2 rounded-full" style={{ width: `${Math.min(100, l.atual_pct)}%`, background: "var(--cor-info)" }} />
        <div className="absolute -top-0.5 h-3 w-0.5"
             style={{ left: `${Math.min(99.5, l.alvo_pct)}%`, background: "var(--texto)" }} />
      </div>
    </li>
  )
}

function Painel({ d, ocupado, edicao, salvar }: {
  d: PainelDivisao; ocupado: boolean; edicao: boolean; salvar?: Salvar
}) {
  const nome = useId()
  const [escolhida, setEscolhida] = useState<string | null>(null)
  const r = d.referencias.find((x) => x.chave === (escolhida ?? d.padrao)) ?? d.referencias[0]
  const adotar = d.adotar
  return (
    <div className="space-y-3">
      <Avisos avisos={d.avisos} />
      {d.sem_divisao && <p role="note" className="text-sm">{d.sem_divisao}</p>}
      {d.vazio && <p className="text-sm" style={estiloSuave}>{d.vazio}</p>}
      {d.referencias.length > 1 && (
        <fieldset className="flex flex-wrap gap-4 text-sm">
          <legend className="mb-1 text-xs" style={estiloSuave}>Comparar com</legend>
          {d.referencias.map((x) => (
            <label key={x.chave} className="flex cursor-pointer items-center gap-2">
              <input type="radio" name={nome} checked={x === r} onChange={() => setEscolhida(x.chave)} /> {x.rotulo}
            </label>
          ))}
        </fieldset>
      )}
      {r && (
        <>
          <p className="text-xs" style={estiloSuave}>{r.rotulo}: {r.divisao}.</p>
          <ul className="space-y-1 text-sm">{r.resumo.map((t) => <li key={t}>{t}</li>)}</ul>
          <ul className="space-y-2" aria-label="Hoje e alvo de cada classe">
            {r.linhas.map((l) => <Barra key={l.classe} l={l} />)}
          </ul>
          <Tabela rotulo={`Carteira e ${r.rotulo}`} colunas={colunas(d.aporte)} linhas={r.linhas}
                  idLinha={(l) => l.classe} />
        </>
      )}
      {d.por_dentro.length > 0 && (
        <ul className="list-disc space-y-1 pl-5 text-sm" aria-label="Dentro de cada classe">
          {d.por_dentro.map((t) => <li key={t}>{t}</li>)}
        </ul>
      )}
      {adotar && salvar && d.rascunho && (
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={ocupado}
                onClick={() => salvar(d.rascunho?.revisao ?? null, adotar)}>
          Usar a divisão dos estudos na minha estratégia
        </button>
      )}
      {adotar && edicao && !(salvar && d.rascunho) && (
        <p className="text-xs" style={estiloSuave}>
          Para usar a divisão dos estudos como sua, comece ou edite a estratégia.
        </p>
      )}
      <details className="text-sm">
        <summary className="cursor-pointer">De onde vem a divisão dos estudos e os limites dela</summary>
        <p className="mt-2">{d.estudo}. {d.origem}</p>
        <ul className="mt-1 list-disc space-y-1 pl-5">{d.limites.map((t) => <li key={t}>{t}</li>)}</ul>
      </details>
    </div>
  )
}

/** `revisao` muda quando a estratégia muda e faz o painel reler. `edicao`: compara com o rascunho aberto. */
export function ProgressoDivisao({ revisao = "", edicao = false, ocupado = false, salvar }: {
  revisao?: string; edicao?: boolean; ocupado?: boolean; salvar?: Salvar
}) {
  const { estado, recarregar } = useDados(() => buscarDivisao(edicao), `${edicao}:${revisao}`)
  return (
    <section aria-label={TITULO} className="rounded-md border px-3 py-3" style={{ borderColor: "var(--borda)" }}>
      <h3 className="mb-2 text-base font-semibold">{TITULO}</h3>
      {estado.tipo === "carregando" && <p className="text-sm" style={estiloSuave}>Comparando sua carteira…</p>}
      {estado.tipo === "erro" && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span>Não foi possível abrir esta comparação: {estado.mensagem}</span>
          <button type="button" className={classeBotao} style={estiloBotao} onClick={recarregar}>Comparar de novo</button>
        </div>
      )}
      {estado.tipo === "ok" && <Painel d={estado.dados} ocupado={ocupado} edicao={edicao} salvar={salvar} />}
    </section>
  )
}
