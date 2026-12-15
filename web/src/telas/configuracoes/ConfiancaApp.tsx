import { type ReactNode, useState } from "react"
import { type Acao, useAcao } from "./acoes"
import { buscarConfianca, medirConfianca } from "./api"
import { Releitura } from "./Releitura"
import type { CelulaRigor, Confianca, Faixa, MedicaoConfianca, SecaoConfianca } from "./tipos"
import { ComConfirmacao, MostraSaida } from "./ui"

/**
 * 🎯 Grau de Confiança: desenha a ÚLTIMA medição gravada, a mesma que
 * `views/confianca.py` lê. Abrir a aba não mede; "Medir agora" / "Recalcular"
 * pede confirmação e chama o POST da API (atrás do token), que mede tudo e grava
 * um snapshot novo. Toda conta (geral, faixa, idade, vencida, corte do detalhe)
 * vem pronta da API; aqui só se desenha.
 */

const ORDEM: Faixa[] = ["Alta", "Media", "Baixa", "Nao medido"]
const ROTULO: Record<Faixa, string> = { Alta: "Alta", Media: "Média", Baixa: "Baixa", "Nao medido": "Não medido" }
const COR: Record<Faixa, string> = {
  Alta: "var(--cor-positivo)", Media: "var(--cor-alerta)", Baixa: "var(--cor-negativo)", "Nao medido": "var(--texto-suave)",
}
const estiloSuave = { color: "var(--texto-suave)" }
const pct = (v: number | null) => (v === null ? "—" : `${v.toFixed(0)}%`)
const secoes = (n: number) => (n === 1 ? "1 seção" : `${n} seções`)

function SeloFaixa({ faixa, n }: { faixa: Faixa; n?: number }) {
  return (
    <span className="rounded-full border px-2 py-0.5 text-xs font-medium"
          style={{ borderColor: COR[faixa], color: COR[faixa] }}>
      {faixa === "Nao medido" ? "Não medido" : `Confiança ${ROTULO[faixa]}`}
      {n !== undefined && ` · ${secoes(n)}`}
    </span>
  )
}

function Banda({ titulo, texto, selo, children }: { titulo: string; texto: string; selo: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h3 className="text-lg font-semibold">{titulo}</h3>
          <p className="text-sm" style={estiloSuave}>{texto}</p>
        </div>
        <span className="rounded-full border px-2 py-0.5 text-xs" style={{ borderColor: "var(--borda)", ...estiloSuave }}>{selo}</span>
      </header>
      {children}
    </section>
  )
}

function Carimbo({ m, validade }: { m: MedicaoConfianca; validade: number }) {
  const chips: [string, string][] = [
    ["medido em", m.medido_em_texto],
    ["idade", m.idade],
    ["validade", `${validade} dias`],
    ["seções medidas", `${m.secoes_medidas} de ${m.secoes_total}`],
  ]
  return (
    <div className="space-y-2">
      <dl className="flex flex-wrap gap-2" data-testid="confianca-carimbo">
        {chips.map(([rotulo, valor]) => (
          <div key={rotulo} className="rounded-md border px-3 py-1.5 text-sm"
               style={{ borderColor: m.vencida ? "var(--cor-alerta)" : "var(--borda)", background: "var(--cartao)" }}>
            <dt className="text-[11px] uppercase tracking-wide" style={estiloSuave}>{rotulo}</dt>
            <dd className="font-medium">{valor}</dd>
          </div>
        ))}
      </dl>
      {m.vencida && (
        <p role="note" className="text-sm" style={{ color: "var(--cor-alerta)" }}>
          Medição de mais de {validade} dias. Vitrines, safras e ingestões mudaram desde então; recalcule antes de usar
          estes números para decidir.
        </p>
      )}
    </div>
  )
}

function Geral({ m }: { m: MedicaoConfianca }) {
  const { pct: v, faixa } = m.geral
  const largura = Math.max(0, Math.min(100, v ?? 0))
  return (
    <div className="rounded-lg border p-4" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <p className="text-xs uppercase tracking-wide" style={estiloSuave}>Confiança geral do aplicativo</p>
      <p className="text-4xl font-semibold" data-testid="confianca-geral" style={{ color: COR[faixa] }}>{pct(v)}</p>
      <p className="text-sm font-medium" style={{ color: COR[faixa] }}>Confiança {ROTULO[faixa]}</p>
      <div className="my-3 h-2 w-full rounded-full" style={{ background: "var(--borda)" }}>
        <div className="h-2 rounded-full" style={{ width: `${largura}%`, background: COR[faixa] }} />
      </div>
      <p className="text-sm" style={estiloSuave}>
        Média das seções, ponderada pelo quanto de cada uma foi efetivamente medido. O que não pôde ser medido não entra
        como zero — sai da média e continua nomeado no card da seção.
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        {ORDEM.filter((f) => (m.contagem_faixas[f] ?? 0) > 0).map((f) => (
          <SeloFaixa key={f} faixa={f} n={m.contagem_faixas[f]} />
        ))}
      </div>
    </div>
  )
}

function CardSecao({ s }: { s: SecaoConfianca }) {
  return (
    <article className="rounded-lg border p-4" aria-label={s.secao}
             style={{ borderColor: "var(--borda)", borderLeft: `4px solid ${COR[s.faixa]}`, background: "var(--cartao)" }}>
      <header className="flex items-baseline justify-between gap-2">
        <h4 className="font-semibold">{s.secao}</h4>
        <span className="text-2xl font-semibold" style={{ color: COR[s.faixa] }}>{pct(s.pct)}</span>
      </header>
      <SeloFaixa faixa={s.faixa} />
      <ul className="mt-3 space-y-2">
        {s.componentes.map((c) => (
          <li key={c.nome} className="flex items-start justify-between gap-3 text-sm">
            <div>
              <p className="font-medium">{c.nome}</p>
              <p className="text-xs" style={estiloSuave}>{c.evidencia}</p>
            </div>
            <span className="shrink-0 font-medium" style={c.pct === null ? estiloSuave : undefined}>
              {c.pct === null ? "não medido" : pct(c.pct)}
            </span>
          </li>
        ))}
      </ul>
      <footer className="mt-3 space-y-1 text-xs" style={estiloSuave}>
        {s.cobertura <= 0 && <p>Nenhum componente desta seção pôde ser medido.</p>}
        {s.cobertura > 0 && s.cobertura < 1 && (
          <p>Percentual apoiado em {(s.cobertura * 100).toFixed(0)}% do peso avaliado — o restante não pôde ser medido.</p>
        )}
        {s.notas.map((n) => <p key={n} style={{ color: "var(--cor-alerta)" }}>⚠ {n}</p>)}
        {s.fora_da_nota.length > 0 && <p>Fora desta nota: {s.fora_da_nota.join(", ")}.</p>}
      </footer>
    </article>
  )
}

const SIMBOLO = (ok: boolean | null) => (ok === true ? "✓" : ok === false ? "✗" : "—")
const COR_CELULA = (ok: boolean | null) =>
  ok === true ? "var(--cor-positivo)" : ok === false ? "var(--cor-negativo)" : "var(--texto-suave)"

function TabelaRigor({ rigor }: { rigor: NonNullable<MedicaoConfianca["rigor"]> }) {
  const classes = Object.keys(rigor.motores)
  return (
    <Banda titulo="Rigor dos três motores"
           texto={"As notas de FII, Empresas B3 e Empresas Americanas saem de motores independentes e não são comparáveis " +
                  "entre si: 80 num não é o 80 do outro. Abaixo, as mesmas perguntas feitas aos três."}
           selo="✓ vencida · ✗ reprovada · — não apurada">
      <div className="overflow-x-auto">
        <table className="w-full text-sm" data-testid="confianca-rigor">
          <thead>
            <tr>
              <th className="p-2 text-left" />
              {classes.map((c) => <th key={c} scope="col" className="p-2 text-left">{c}</th>)}
            </tr>
          </thead>
          <tbody>
            {rigor.dimensoes.map((d) => (
              <tr key={d} className="border-t" style={{ borderColor: "var(--borda)" }}>
                <th scope="row" className="p-2 text-left align-top font-medium">{d}</th>
                {classes.map((c) => {
                  const cel: CelulaRigor = rigor.motores[c][d] ?? { ok: null, detalhe: "não declarada" }
                  return (
                    <td key={c} className="p-2 align-top">
                      <span className="mr-1 font-semibold" style={{ color: COR_CELULA(cel.ok) }}>{SIMBOLO(cel.ok)}</span>
                      <span className="text-xs" style={estiloSuave}>{cel.detalhe}</span>
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs" style={estiloSuave}>
        Uma pergunta <b>não apurada</b> não conta como vencida nem como reprovada — ela sai da média e continua escrita.
        Foi o contrário disso que inflou a nota do motor de FIIs: enquanto ele declarava uma pergunta e os outros dois
        declaravam duas, medir menos rendia nota maior.
      </p>
    </Banda>
  )
}

function Legenda({ faixas }: { faixas: Confianca["faixas"] }) {
  const itens: [Faixa, string, string][] = [
    ["Alta", `≥ ${faixas.alta.toFixed(0)}%`, "A seção sustenta decisão nos limites que ela própria declara."],
    ["Media", `${faixas.media.toFixed(0)}–${faixas.alta.toFixed(0)}%`,
     "Serve para estudar; confira a evidência do componente mais baixo antes de agir."],
    ["Baixa", `< ${faixas.media.toFixed(0)}%`, "Trate como exploratório."],
  ]
  return (
    <Banda titulo="Como ler" texto="A régua das três faixas e o que cada uma autoriza a fazer com o número." selo="Apoio analítico">
      <ul className="grid gap-2 sm:grid-cols-3">
        {itens.map(([f, regua, texto]) => (
          <li key={f} className="rounded-md border p-3 text-sm"
              style={{ borderColor: "var(--borda)", borderLeft: `4px solid ${COR[f]}`, background: "var(--cartao)" }}>
            <p className="font-semibold" style={{ color: COR[f] }}>{ROTULO[f]} <span className="font-normal">{regua}</span></p>
            <p style={estiloSuave}>{texto}</p>
          </li>
        ))}
      </ul>
      <p className="text-xs" style={estiloSuave}>
        <b>Abrangência</b> pesa pouco de propósito: uma seção pode ser muito confiável sobre uma fatia menor do mercado, e
        punir isso empurraria o app a inflar o universo com ativo ruim — o contrário do que se quer. Ativos sem dado
        suficiente são descartados do universo de decisão, não corrigidos no escuro.
      </p>
    </Banda>
  )
}

function Medir({ acao, primeira }: { acao: Acao; primeira: boolean }) {
  const rotulo = primeira ? "🔄 Medir agora" : "🔄 Recalcular"
  return (
    <div className="space-y-2" data-testid="confianca-medir">
      <ComConfirmacao rotulo={rotulo} sim="Sim, medir"
                      pergunta="Medir de novo todas as seções? Isto consulta o banco e leva alguns minutos."
                      desabilitado={acao.rodando !== null}
                      aoConfirmar={() => acao.rodar("medir", async () => {
                        const r = await medirConfianca()
                        return { tom: r.ok ? "positivo" : "negativo", mensagem: r.mensagem }
                      })} />
      {acao.rodando === "medir" && (
        <p role="status" className="text-sm" style={estiloSuave}>Medindo cada seção — isto consulta o banco e demora.</p>
      )}
      <MostraSaida saida={acao.saida} />
    </div>
  )
}

function Corpo({ dados, acao }: { dados: Confianca; acao: Acao }) {
  const m = dados.medicao
  if (!m) {
    return (
      <div className="space-y-3">
        <p role="status" className="rounded-md border p-3 text-sm" style={{ borderColor: "var(--cor-info)", color: "var(--texto)" }}>
          Nenhuma medição gravada ainda. Medir consulta o banco em todas as seções e leva alguns minutos; por isso ela
          não acontece ao abrir esta aba. Para ter o número, use <b>Medir agora</b>.
        </p>
        <Medir acao={acao} primeira />
      </div>
    )
  }
  return (
    <div className="space-y-6">
      <Carimbo m={m} validade={dados.validade_dias} />
      <Medir acao={acao} primeira={false} />
      <Geral m={m} />
      <Banda titulo="Confiança por seção"
             texto={"Cada card abre os componentes que formam a nota e a evidência de cada um. O que não pôde ser medido " +
                    "aparece nomeado, nunca como zero."}
             selo={secoes(m.secoes.length)}>
        <div className="grid gap-3 md:grid-cols-2">
          {m.secoes.map((s) => <CardSecao key={s.secao} s={s} />)}
        </div>
        {dados.sem_afirmacao.length > 0 && (
          <p className="text-xs" style={estiloSuave}>
            <b>{dados.sem_afirmacao.join(", ")}</b>: não se aplica. A tela ajusta, explica e mapeia o app; não afirma
            número sobre dado, e por isso não tem nota — o que é diferente de nota zero.
          </p>
        )}
      </Banda>
      {m.rigor && <TabelaRigor rigor={m.rigor} />}
      <Legenda faixas={dados.faixas} />
    </div>
  )
}

export function ConfiancaApp() {
  const [versao, setVersao] = useState(0)
  const acao = useAcao(() => setVersao((v) => v + 1))
  return (
    <>
      <p className="mb-1 text-sm" style={estiloSuave}>
        Quanto o app confia em cada seção, e a evidência por trás de cada nota.
      </p>
      <p className="mb-3 text-xs" style={estiloSuave}>
        Qualidade do dado que sustenta cada seção. Apoio analítico — não é previsão, recomendação nem substituto de
        decisão humana. Aqui aparece a última medição gravada; medir de novo pede confirmação e leva alguns minutos.
      </p>
      <Releitura buscar={buscarConfianca} versao={versao}>{(dados) => <Corpo dados={dados} acao={acao} />}</Releitura>
    </>
  )
}
