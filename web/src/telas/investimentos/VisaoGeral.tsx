import type { CalculosIA, PremissaIA, ResumoCarteiraIA, TextoTomIA, VisaoGeralIA } from "./tipos"
import { COR_TOM_IA } from "./coresIA"
import { Paineis, type PainelAtivo } from "./InteligenciaVisual"

// 📊 Visão geral da carteira (etapa 4g2). Só desenha o que a API manda
// (core.inteligencia_ativos_tela.visao_geral): nenhuma conta de peso, faixa ou alerta mora aqui.

const suave = { color: "var(--texto-suave)" } as const
const borda = { borderColor: "var(--borda)" } as const
const COR = COR_TOM_IA
const th = "px-2 py-1 text-left text-xs font-semibold"
const td = "px-2 py-1 tabular-nums"

function Cartao({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <div className="space-y-3 rounded-lg border p-3" style={{ ...borda, background: "var(--cartao)" }}>
      <h5 className="text-sm font-semibold">{titulo}</h5>
      {children}
    </div>
  )
}

function Vazio({ texto }: { texto: string | null }) {
  return texto ? <p className="text-sm italic" style={suave}>{texto}</p> : null
}

function Alertas({ alertas, vazio }: { alertas: TextoTomIA[]; vazio: string | null }) {
  return (
    <>
      {alertas.length > 0 && (
        <ul className="space-y-1">
          {alertas.map((a, i) => (
            <li key={i} className="border-l-4 pl-2 text-sm" style={{ borderColor: COR[a.tom] }}>{a.texto}</li>
          ))}
        </ul>
      )}
      <Vazio texto={vazio} />
    </>
  )
}

function Subtitulo({ children }: { children: React.ReactNode }) {
  return <h6 className="pt-1 text-xs font-semibold uppercase tracking-wide" style={suave}>{children}</h6>
}

/** Cada classe em um cartão: a distância do alvo em destaque, de onde saiu e aonde quer chegar embaixo. */
function Alocacao({ a }: { a: ResumoCarteiraIA["alocacao"] }) {
  return (
    <>
      <Subtitulo>Distância do alvo por classe</Subtitulo>
      {a.linhas.length > 0 && (
        <ul className="grid grid-cols-2 gap-2 lg:grid-cols-4" aria-label="Alocação vs alvo">
          {a.linhas.map((l) => (
            <li key={l.rotulo} className="rounded-md border p-2.5" style={{ ...borda, borderTop: `3px solid ${COR[l.tom]}` }}>
              <div className="text-xs" style={suave}>{l.rotulo}</div>
              <div className="text-base font-semibold tabular-nums" style={{ color: COR[l.tom] }}>{l.desvio}</div>
              <div className="text-xs tabular-nums" style={suave}>hoje {l.atual} · alvo {l.alvo}</div>
            </li>
          ))}
        </ul>
      )}
      {a.fora && <p className="text-xs" style={suave}>{a.fora}</p>}
      <Vazio texto={a.vazio} />
    </>
  )
}

function Resumo({ r }: { r: ResumoCarteiraIA }) {
  return (
    <Cartao titulo={r.titulo}>
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {r.kpis.map((k) => (
          <div key={k.rotulo} className="rounded-md border p-2.5" style={borda}>
            <div className="text-xs" style={suave}>{k.rotulo}</div>
            <div className="text-base font-semibold tabular-nums">{k.valor}</div>
            {k.detalhe && <div className="text-xs" style={suave}>{k.detalhe}</div>}
          </div>
        ))}
      </div>
      {r.comparacao.length > 0 && (
        <ul className="list-disc space-y-0.5 pl-5 text-sm">{r.comparacao.map((c, i) => <li key={i}>{c}</li>)}</ul>
      )}
      <Alocacao a={r.alocacao} />
      <Subtitulo>Alertas relevantes</Subtitulo>
      <Alertas alertas={r.alertas} vazio={r.alertas_vazio} />
    </Cartao>
  )
}

function Concentracoes({ r }: { r: ResumoCarteiraIA }) {
  return (
    <>
      {r.concentracoes.length > 0 && (
        <ul className="grid grid-cols-2 gap-2 lg:grid-cols-4">
          {r.concentracoes.map((c, i) => (
            <li key={i} className="rounded-md border p-2.5" style={borda}>
              <div className="text-xs" style={suave}>{c.dimensao}</div>
              <div className="text-base font-semibold tabular-nums">{c.peso}</div>
              <div className="text-xs"><b>{c.chave}</b> <span style={suave}>({c.base})</span></div>
            </li>
          ))}
        </ul>
      )}
      <Vazio texto={r.concentracoes_vazio} />
    </>
  )
}

function Eventos({ r }: { r: ResumoCarteiraIA }) {
  return (
    <>
      {r.eventos.length > 0 && (
        <ul className="space-y-0.5 text-sm">
          {r.eventos.map((e, i) => <li key={i}><span className="tabular-nums">{e.data}</span> · <b>{e.ticker}</b> · {e.rotulo}</li>)}
        </ul>
      )}
      <Vazio texto={r.eventos_vazio} />
    </>
  )
}

function Revisao({ r }: { r: ResumoCarteiraIA }) {
  return (
    <>
      {r.revisao.length > 0 && (
        <ul className="space-y-0.5 text-sm">
          {r.revisao.map((a, i) => (
            <li key={i}><b>{a.ticker}</b> · <span style={{ color: COR[a.tom] }}>{a.rotulo}</span>{a.motivo && <span style={suave}> — {a.motivo}</span>}</li>
          ))}
        </ul>
      )}
      <Vazio texto={r.revisao_vazio} />
    </>
  )
}

function Cenario({ c }: { c: ResumoCarteiraIA["cenario"] }) {
  return (
    <div className="space-y-1">
      <p className="text-sm" style={{ color: COR[c.tom] }}>{c.texto}</p>
      {c.revisao && <p role="note" className="text-sm" style={{ color: "var(--cor-alerta)" }}>⚠️ {c.revisao}</p>}
    </div>
  )
}

function Objetivo({ r }: { r: ResumoCarteiraIA }) {
  return (
    <dl className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-4">
      {([["Objetivo", r.objetivo], ["Estratégia", r.estrategia], ["Horizonte", r.horizonte], ["Perfil", r.perfil]] as const).map(([k, v]) => (
        <div key={k}><dt className="text-xs" style={suave}>{k}</dt><dd className="font-semibold">{v}</dd></div>
      ))}
    </dl>
  )
}

function Premissa({ p }: { p: PremissaIA }) {
  return (
    <Cartao titulo={p.titulo}>
      <dl className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
        {p.grade.map((g) => (
          <div key={g.rotulo}><dt className="text-xs" style={suave}>{g.rotulo}</dt><dd className="font-semibold">{g.valor}</dd></div>
        ))}
      </dl>
      <ul className="grid gap-1 text-sm sm:grid-cols-2">
        {p.classes.map((c) => (
          <li key={c.rotulo}>{c.rotulo}: <span className="tabular-nums">{c.atual}</span> <span className="text-xs" style={suave}>({c.alvo})</span></li>
        ))}
      </ul>
      {p.fora && <p className="text-xs" style={suave}>{p.fora}</p>}
    </Cartao>
  )
}

function Calculos({ c }: { c: CalculosIA }) {
  return (
    <Cartao titulo={c.titulo}>
      <Alertas alertas={c.alertas} vazio={c.alertas_vazio} />
      <div className="overflow-x-auto">
        <table className="text-sm">
          <caption className="sr-only">Alocação por classe</caption>
          <thead>
            <tr style={suave}>
              <th className={th}>Classe</th><th className={th}>Atual</th><th className={th}>Alvo</th><th className={th}>Faixa</th>
              <th className={th}>Diferença</th><th className={th}>Acima</th><th className={th}>Abaixo</th><th className={th}>Situação</th>
            </tr>
          </thead>
          <tbody>
            {c.alocacao.map((a) => (
              <tr key={a.rotulo} className="border-t" style={borda}>
                <td className="px-2 py-1">{a.rotulo}</td>
                <td className={td}>{a.atual}</td><td className={td}>{a.alvo}</td><td className={td}>{a.faixa}</td>
                <td className={td}>{a.diferenca}</td><td className={td}>{a.overweight}</td><td className={td}>{a.underweight}</td>
                <td className="px-2 py-1 font-semibold" style={{ color: COR[a.tom] }}>{a.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        {c.concentracao.map((k) => (
          <div key={k.rotulo} className="rounded-md border p-2.5" style={borda}>
            <div className="text-xs" style={suave}>{k.rotulo}</div>
            <div className="text-sm font-semibold tabular-nums">{k.valor}</div>
            <div className="text-xs" style={suave}>{k.detalhe}</div>
          </div>
        ))}
      </div>
    </Cartao>
  )
}

function Tabela({ linhas }: { linhas: VisaoGeralIA["tabela"] }) {
  return (
    <div className="overflow-x-auto">
      <table className="text-sm">
        <caption className="sr-only">Ativos da carteira</caption>
        <thead>
          <tr style={suave}>
            <th className={th}>Ativo</th><th className={th}>Papel principal</th><th className={th}>Peso</th>
            <th className={th}>Classe vs alvo</th><th className={th}>Ação a considerar</th>
          </tr>
        </thead>
        <tbody>
          {linhas.map((t) => (
            <tr key={t.ativo} className="border-t" style={borda}>
              <td className="px-2 py-1 font-semibold">{t.ativo}</td><td className="px-2 py-1">{t.papel}</td>
              <td className={td}>{t.peso}</td><td className={td}>{t.classe_vs_alvo}</td>
              <td className="px-2 py-1" style={{ color: COR[t.tom] }}>{t.acao}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const comConta = (nome: string, n: number) => (n > 0 ? `${nome} (${n})` : nome)

export function VisaoGeral({ v }: { v: VisaoGeralIA }) {
  const r = v.resumo
  const calculos = v.calculos
  const paineis: PainelAtivo[] = [
    { id: "revisao", rotulo: comConta("Ativos para revisar", r.revisao.length), conteudo: () => <Revisao r={r} /> },
    { id: "cenario", rotulo: "Cenário", alerta: Boolean(r.cenario.revisao), conteudo: () => <Cenario c={r.cenario} /> },
    { id: "concentracoes", rotulo: comConta("Concentrações", r.concentracoes.length), conteudo: () => <Concentracoes r={r} /> },
    { id: "eventos", rotulo: comConta("Próximos eventos", r.eventos.length), conteudo: () => <Eventos r={r} /> },
    ...(v.tabela.length > 0 ? [{ id: "ativos", rotulo: comConta("Todos os ativos", v.tabela.length), conteudo: () => <Tabela linhas={v.tabela} /> }] : []),
    { id: "premissa", rotulo: "Objetivo e premissa", conteudo: () => <div className="space-y-3"><Objetivo r={r} /><Premissa p={v.premissa} /></div> },
    ...(calculos ? [{ id: "calculos", rotulo: "Cálculos", conteudo: () => <Calculos c={calculos} /> }] : []),
  ]
  return (
    <details className="rounded-lg border" style={borda}>
      <summary className="cursor-pointer px-3 py-2 text-sm font-semibold">{v.titulo}</summary>
      <div className="space-y-3 px-3 pb-3">
        <Resumo r={r} />
        <Paineis itens={paineis} />
      </div>
    </details>
  )
}
