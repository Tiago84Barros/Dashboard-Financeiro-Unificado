import { useState } from "react"
import { KpiCard } from "@/kit/KpiCard"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { type Acao, deCriacao, deExecucao, useAcao } from "./acoes"
import { buscarDadosMercado, executarPipeline, inicializarPipeline } from "./api"
import { classeBotao, estiloBotao, estiloPrimario, estiloSuave } from "./estilos"
import { Releitura } from "./Releitura"
import { Aviso, Secao } from "./SecaoDiag"
import type { DadosMercado, LinhaFonte, LinhaLog } from "./tipos"
import { tomDoDiag } from "./tomDiag"
import { ComConfirmacao, MostraSaida } from "./ui"

const texto = (chave: keyof LinhaFonte & string, rotulo: string): Coluna<LinhaFonte> =>
  ({ chave, rotulo, valor: (l) => l[chave] })

const COLUNAS_FONTES: Coluna<LinhaFonte>[] = [
  texto("O que atualiza", "O que atualiza"),
  texto("Frequência", "Frequência"),
  texto("Status", "Status"),
  texto("Última OK", "Última OK"),
  { chave: "Registros", rotulo: "Registros", valor: (l) => l.Registros, alinhar: "dir" },
  texto("Erro", "Erro"),
]

const COLUNAS_LOG: Coluna<LinhaLog>[] = [
  { chave: "Início", rotulo: "Início", valor: (l) => l["Início"] },
  { chave: "Job", rotulo: "Job", valor: (l) => l.Job },
  { chave: "Status", rotulo: "Status", valor: (l) => l.Status },
  { chave: "Inserts", rotulo: "Inserts", valor: (l) => l.Inserts, alinhar: "dir" },
  { chave: "Falhas", rotulo: "Falhas", valor: (l) => l.Falhas, alinhar: "dir" },
  { chave: "Tempo", rotulo: "Tempo", valor: (l) => l.Tempo, alinhar: "dir" },
  { chave: "Erro", rotulo: "Erro", valor: (l) => l.Erro },
]

function Explicacao({ dados }: { dados: DadosMercado }) {
  return (
    <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
      <summary className="cursor-pointer text-sm font-medium">ℹ️ O que é atualizado ao clicar em 'Atualizar tudo'?</summary>
      <table className="mt-2 w-full text-sm">
        <thead>
          <tr style={estiloSuave}><th className="py-1 text-left font-normal">O que é atualizado</th><th className="py-1 text-left font-normal">Frequência</th></tr>
        </thead>
        <tbody>
          {dados.explicacao.linhas.map((l) => (
            <tr key={l.nome} className="border-t" style={{ borderColor: "var(--borda)" }}>
              <td className="py-1 pr-3"><strong>{l.nome}</strong> — {l.detalhe}</td>
              <td className="py-1 whitespace-nowrap">{l.frequencia}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-xs" style={estiloSuave}>{dados.explicacao.nota}</p>
    </details>
  )
}

/** "🔄 Atualizar tudo" e "⚡ Forçar atualização", como no Streamlit. */
function BotoesAtualizar({ acao }: { acao: Acao }) {
  const ocupado = acao.rodando !== null
  return (
    <div className="grid gap-2 sm:grid-cols-2">
      <button type="button" className={classeBotao} style={estiloPrimario} disabled={ocupado}
              onClick={() => acao.rodar("tudo", async () => deExecucao(await executarPipeline()))}>
        {acao.rodando === "tudo" ? "Executando pipeline…" : "🔄 Atualizar tudo"}
      </button>
      <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado}
              title="Ignora o controle de frequência e executa todos os jobs agora"
              onClick={() => acao.rodar("forcar", async () => deExecucao(await executarPipeline(undefined, true)))}>
        {acao.rodando === "forcar" ? "Executando pipeline…" : "⚡ Forçar atualização"}
      </button>
    </div>
  )
}

/** "▶ Executar fonte individualmente": só as fontes não manuais; roda sempre forçada. */
function PorFonte({ dados, acao }: { dados: DadosMercado; acao: Acao }) {
  const executaveis = dados.executaveis ?? []
  if (!executaveis.length) return null
  return (
    <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
      <summary className="cursor-pointer text-sm font-medium">▶ Executar fonte individualmente</summary>
      <div className="mt-2 grid gap-2 sm:grid-cols-3">
        {executaveis.map((f) => (
          <button key={f.job} type="button" className={classeBotao} style={estiloBotao} disabled={acao.rodando !== null}
                  onClick={() => acao.rodar(`fonte:${f.job}`, async () => deExecucao(await executarPipeline(f.job)))}>
            {acao.rodando === `fonte:${f.job}` ? `Executando ${f.nome}…` : f.nome}
          </button>
        ))}
      </div>
    </details>
  )
}

function Corpo({ dados, acao }: { dados: DadosMercado; acao: Acao }) {
  if (!dados.disponivel) {
    return (
      <div className="space-y-4">
        <Aviso tom="info">
          Configure <code>SUPABASE_UNIFICADO_URL</code> em <strong>.env</strong> ou em <strong>Streamlit Secrets</strong> para
          habilitar o pipeline de dados.
        </Aviso>
        <Explicacao dados={dados} />
      </div>
    )
  }
  if (dados.conferido === false) {
    return (
      <div className="space-y-4">
        <Aviso tom="alerta">Não foi possível consultar o banco agora. Tente de novo em instantes.</Aviso>
        <Explicacao dados={dados} />
      </div>
    )
  }
  if (!dados.pipeline_pronto) {
    return (
      <div className="space-y-4">
        <Aviso tom="alerta">As tabelas do pipeline ainda não foram criadas. Isso acontece uma única vez.</Aviso>
        <ComConfirmacao rotulo="Inicializar pipeline" sim="Sim, criar as tabelas"
                        pergunta="Criar agora as tabelas do pipeline no banco?" desabilitado={acao.rodando !== null}
                        aoConfirmar={() => acao.rodar("inicializar", async () => deCriacao(await inicializarPipeline()))} />
        {acao.rodando === "inicializar" && <p role="status" className="text-sm" style={estiloSuave}>Criando tabelas…</p>}
        <MostraSaida saida={acao.saida} />
        <Explicacao dados={dados} />
      </div>
    )
  }
  const r = dados.resumo
  const fontes = dados.fontes ?? []
  const log = dados.log ?? []
  return (
    <div className="space-y-4">
      <BotoesAtualizar acao={acao} />
      <MostraSaida saida={acao.saida} />
      {r && (
        <div className="grid gap-3 sm:grid-cols-3">
          <KpiCard id="fontes-ok" titulo="Fontes OK" valor={String(r.ok)} detalhe={r.detalhe_ok} tom="positivo" />
          <KpiCard id="fontes-precisam" titulo="Precisam atualizar" valor={String(r.precisam)} detalhe={r.detalhe_precisam}
                   tom={tomDoDiag(r.tom_precisam)} atrasoMs={60} />
          <KpiCard id="fontes-ultima" titulo="Última atualização (BRT)" valor={r.ultima} detalhe="Horário de Brasília"
                   tom="info" atrasoMs={120} />
        </div>
      )}
      <Explicacao dados={dados} />
      <PorFonte dados={dados} acao={acao} />
      <Secao titulo="Fontes monitoradas" texto="Uma linha por fonte ativa do registro do pipeline." selo={`${fontes.length} fontes`}>
        {fontes.length ? (
          <Tabela rotulo="Fontes monitoradas" colunas={COLUNAS_FONTES} linhas={fontes}
                  idLinha={(l) => `${l["O que atualiza"]}|${l["Frequência"]}|${fontes.indexOf(l)}`} alturaMax={480} />
        ) : (
          <p className="text-sm" style={estiloSuave}>Nenhuma fonte registrada ainda. Clique em <strong>Atualizar tudo</strong> para inicializar.</p>
        )}
      </Secao>
      <Secao titulo="Execuções recentes" texto="As últimas execuções do pipeline, da mais nova para a mais antiga." selo={`${log.length} execuções`}>
        {log.length ? (
          <Tabela rotulo="Execuções recentes" colunas={COLUNAS_LOG} linhas={log}
                  idLinha={(l) => `${l["Início"]}|${l.Job}|${log.indexOf(l)}`} alturaMax={480} />
        ) : (
          <p className="text-sm" style={estiloSuave}>Nenhum log registrado.</p>
        )}
      </Secao>
    </div>
  )
}

export function DadosMercadoApp() {
  const [versao, setVersao] = useState(0)
  const acao = useAcao(() => setVersao((v) => v + 1))
  return (
    <>
      <p className="mb-1 text-sm" style={estiloSuave}>
        Acompanhe a atualização de cotações, fundamentos e indicadores macroeconômicos.
      </p>
      <p className="mb-3 text-xs" style={estiloSuave}>
        Os botões rodam o pipeline nesta máquina e gravam no banco; uma execução por vez.
      </p>
      <Releitura buscar={buscarDadosMercado} versao={versao}>{(dados) => <Corpo dados={dados} acao={acao} />}</Releitura>
    </>
  )
}
