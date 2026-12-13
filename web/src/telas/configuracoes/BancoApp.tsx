import { useState } from "react"
import { KpiCard } from "@/kit/KpiCard"
import { Tabela, type Coluna } from "@/kit/Tabela"
import type { Tom } from "@/types"
import { type Acao, deCriacao, useAcao } from "./acoes"
import { buscarBanco, criarTabelas } from "./api"
import { estiloSuave } from "./estilos"
import { Releitura } from "./Releitura"
import { Aviso, Secao } from "./SecaoDiag"
import type { Banco, CapacidadeBanco } from "./tipos"
import { tomDoDiag } from "./tomDiag"
import { ComConfirmacao, MostraSaida } from "./ui"

type Maior = { tabela: string; mb: number; bytes: number }

const COLUNAS_MAIORES: Coluna<Maior>[] = [
  { chave: "tabela", rotulo: "Tabela", valor: (l) => l.tabela },
  { chave: "mb", rotulo: "Tamanho (MB)", valor: (l) => l.mb, formatar: (v) => Number(v).toFixed(2), alinhar: "dir" },
  { chave: "bytes", rotulo: "Bytes", valor: (l) => l.bytes, alinhar: "dir" },
]

function Selo({ id, tom, texto }: { id: string; tom: Tom; texto: string }) {
  return (
    <div data-testid={`banco-${id}`} className="rounded-md border px-3 py-2 text-sm font-medium"
         style={{ borderColor: `var(--cor-${tom})`, color: `var(--cor-${tom})` }}>
      {texto}
    </div>
  )
}

function Conexao({ c }: { c: Banco["conexao"] }) {
  const [tomCon, textoCon]: [Tom, string] = c.conectado
    ? ["positivo", "Banco conectado"]
    : c.configurado ? ["alerta", "Configurado, mas sem conexão"] : ["negativo", "Banco não configurado"]
  return (
    <Secao titulo="Conexão e contexto" texto="Diagnóstico mínimo do ambiente sem revelar credenciais ou identificadores."
           selo="Somente leitura">
      <div className="grid gap-3 sm:grid-cols-3">
        <Selo id="conexao" tom={tomCon} texto={textoCon} />
        <Selo id="modo" tom={c.mock_mode ? "alerta" : "positivo"} texto={c.mock_mode ? "Modo mock — dados simulados" : "Dados reais"} />
        <Selo id="owner" tom={c.owner_configurado ? "positivo" : "alerta"}
              texto={c.owner_configurado ? "Usuário configurado" : "OWNER_USER_ID ausente"} />
      </div>
      {c.avisos.length > 0 && (
        <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
          <summary className="cursor-pointer text-sm font-medium">Avisos de ambiente ({c.avisos.length})</summary>
          <ul className="mt-2 space-y-1">
            {c.avisos.map((a) => <li key={a} className="text-sm">⚠️ {a}</li>)}
          </ul>
        </details>
      )}
      {!c.configurado && (
        <Aviso tom="info">
          Adicione <code>SUPABASE_UNIFICADO_URL</code> no arquivo <strong>.env</strong> local ou em{" "}
          <strong>Settings &gt; Secrets</strong> no Streamlit Cloud.
        </Aviso>
      )}
    </Secao>
  )
}

const TOM_NIVEL: Record<"erro" | "alerta" | "sucesso", Tom> = { erro: "negativo", alerta: "alerta", sucesso: "positivo" }

function Capacidade({ cap }: { cap: CapacidadeBanco }) {
  return (
    <Secao titulo="Capacidade do banco" texto="Monitore uso, limite configurado e margem disponível para novas cargas."
           selo="Métricas agregadas">
      {!cap.ok ? (
        <Aviso tom="alerta">
          Não foi possível medir o uso atual do banco. Verifique a conexão e as permissões de leitura do PostgreSQL.
        </Aviso>
      ) : (
        <>
          {cap.mensagem && <Aviso tom={TOM_NIVEL[cap.nivel]}>{cap.mensagem}</Aviso>}
          <div className="grid gap-3 sm:grid-cols-3">
            <KpiCard id="uso" titulo="Uso atual" valor={cap.uso.valor} detalhe={cap.uso.detalhe} tom={tomDoDiag(cap.uso.tom)} />
            <KpiCard id="limite" titulo="Limite monitorado" valor={cap.limite.valor} detalhe={cap.limite.detalhe}
                     tom="info" atrasoMs={60} />
            <KpiCard id="livre" titulo="Espaço livre" valor={cap.livre.valor} detalhe={cap.livre.detalhe}
                     tom={tomDoDiag(cap.livre.tom)} atrasoMs={120} />
          </div>
          <div>
            <div role="progressbar" aria-label="Uso da cota do banco" aria-valuemin={0} aria-valuemax={100}
                 aria-valuenow={Math.round(cap.pct)} className="h-2 w-full overflow-hidden rounded-full"
                 style={{ background: "var(--borda)" }}>
              <div className="h-full" style={{ width: `${cap.pct}%`, background: `var(--cor-${tomDoDiag(cap.uso.tom)})` }} />
            </div>
            <p className="mt-1 text-xs" style={estiloSuave}>{cap.pct_texto}</p>
          </div>
          {cap.maiores.length > 0 && (
            <details className="rounded-md border px-3 py-2" style={{ borderColor: "var(--borda)" }}>
              <summary className="cursor-pointer text-sm font-medium">Maiores tabelas do banco</summary>
              <div className="mt-2">
                <Tabela rotulo="Maiores tabelas do banco" colunas={COLUNAS_MAIORES} linhas={cap.maiores}
                        idLinha={(l) => l.tabela} ordemInicial={{ chave: "bytes", sentido: "desc" }} />
              </div>
            </details>
          )}
        </>
      )}
    </Secao>
  )
}

function Schema({ schema, acao }: { schema: Banco["schema"]; acao: Acao }) {
  return (
    <Secao titulo="Integridade do schema" texto="Compare a estrutura instalada com as tabelas esperadas pelo aplicativo."
           selo="Verificação">
      {schema === null ? (
        <Aviso tom="alerta">Não foi possível verificar o schema agora.</Aviso>
      ) : (
        <>
          <div role="progressbar" aria-label="Tabelas presentes" aria-valuemin={0} aria-valuemax={schema.total}
               aria-valuenow={schema.existentes} className="h-2 w-full overflow-hidden rounded-full"
               style={{ background: "var(--borda)" }}>
            <div className="h-full"
                 style={{ width: `${schema.total ? (100 * schema.existentes) / schema.total : 0}%`, background: "var(--cor-positivo)" }} />
          </div>
          <p className="text-xs" style={estiloSuave} data-testid="schema-contagem">
            {schema.existentes}/{schema.total} tabelas presentes
          </p>
          {schema.ausentes.length === 0 ? (
            <Selo id="schema" tom="positivo" texto="Schema completo ✓" />
          ) : (
            <>
              <p className="text-sm" style={estiloSuave}>Ausentes: {schema.ausentes.join(", ")}</p>
              <ComConfirmacao rotulo={`Criar ${schema.ausentes.length} tabela(s)`} sim="Sim, criar"
                              pergunta={`Criar no banco as ${schema.ausentes.length} tabela(s) ausente(s)?`}
                              desabilitado={acao.rodando !== null}
                              aoConfirmar={() => acao.rodar("criar", async () => deCriacao(await criarTabelas()))} />
              {acao.rodando === "criar" && <p role="status" className="text-sm" style={estiloSuave}>Criando tabelas…</p>}
            </>
          )}
          <MostraSaida saida={acao.saida} />
        </>
      )}
    </Secao>
  )
}

function Corpo({ dados, acao }: { dados: Banco; acao: Acao }) {
  return (
    <div className="space-y-4">
      <Conexao c={dados.conexao} />
      {dados.conexao.configurado && (
        <>
          {dados.capacidade && <Capacidade cap={dados.capacidade} />}
          <Schema schema={dados.schema} acao={acao} />
        </>
      )}
    </div>
  )
}

export function BancoApp() {
  const [versao, setVersao] = useState(0)
  const acao = useAcao(() => setVersao((v) => v + 1))
  return (
    <>
      <p className="mb-1 text-sm" style={estiloSuave}>Verifique conexão, capacidade e schema do banco.</p>
      <p className="mb-3 text-xs" style={estiloSuave}>
        Criar as tabelas ausentes grava no banco e pede confirmação. Importar arquivos (CSV/Excel) continua no app
        Streamlit.
      </p>
      <Releitura buscar={buscarBanco} versao={versao}>{(dados) => <Corpo dados={dados} acao={acao} />}</Releitura>
    </>
  )
}
