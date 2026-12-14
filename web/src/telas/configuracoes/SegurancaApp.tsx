import { useRef, useState, type FormEvent } from "react"
import { useDados } from "@/hooks/useDados"
import { Tabela, type Coluna } from "@/kit/Tabela"
import { buscarSeguranca, excluirConta, trocarSenha } from "./api"
import type { Seguranca, UsuarioCadastrado } from "./tipos"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "./estilos"
import { Bloco, MostraRecado, type Recado } from "./ui"

const SEM_SESSAO =
  "A web roda só neste computador e não tem tela de login: não há sessão para encerrar aqui. " +
  "A sessão do modo legado (Streamlit) continua sendo encerrada nele."

function erroDe(e: unknown) {
  return e instanceof Error ? e.message : String(e)
}

// -- Minha conta ------------------------------------------------------------------

function MinhaConta() {
  const [atual, setAtual] = useState("")
  const [nova, setNova] = useState("")
  const [confirmacao, setConfirmacao] = useState("")
  const [recado, setRecado] = useState<Recado>(null)
  const [ocupado, setOcupado] = useState(false)

  async function enviar(e: FormEvent) {
    e.preventDefault()
    setOcupado(true)
    try {
      const r = await trocarSenha(atual, nova, confirmacao)
      setRecado({ tom: r.ok ? "positivo" : "negativo", texto: r.mensagem })
    } catch (err) {
      setRecado({ tom: "negativo", texto: erroDe(err) })
    } finally {
      // Como o formulário do Streamlit (clear_on_submit): senha não fica na tela.
      setAtual(""); setNova(""); setConfirmacao("")
      setOcupado(false)
    }
  }

  return (
    <Bloco indice="Conta" titulo="Minha conta" descricao="Troque a senha da conta do dono deste computador." recado={recado}>
      <form onSubmit={enviar} className="grid gap-2 sm:max-w-sm">
        <label className="grid gap-1 text-sm">Senha atual
          <input type="password" autoComplete="current-password" value={atual}
                 onChange={(e) => setAtual(e.target.value)} className={classeCampo} style={estiloCampo} />
        </label>
        <label className="grid gap-1 text-sm">Nova senha (8 caracteres)
          <input type="password" autoComplete="new-password" maxLength={8} value={nova}
                 onChange={(e) => setNova(e.target.value)} className={classeCampo} style={estiloCampo} />
        </label>
        <label className="grid gap-1 text-sm">Confirme a nova senha
          <input type="password" autoComplete="new-password" value={confirmacao}
                 onChange={(e) => setConfirmacao(e.target.value)} className={classeCampo} style={estiloCampo} />
        </label>
        <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado || !atual || !nova}>
          Alterar minha senha
        </button>
      </form>
    </Bloco>
  )
}

// -- 01 · Proteção e sessão -------------------------------------------------------

function Protecao({ dados }: { dados: Seguranca }) {
  const tom = dados.protecao.senha_configurada ? "positivo" : "alerta"
  return (
    <Bloco indice="01" titulo="Proteção e sessão"
           descricao="Confira se o acesso está protegido e controle a sessão ativa deste navegador.">
      <div className="grid gap-2 sm:grid-cols-2">
        <p role="status" className="rounded-md border px-3 py-2 text-sm"
           style={{ borderColor: `var(--cor-${tom})`, color: "var(--texto)" }}>
          {dados.protecao.senha_configurada ? "Senha de acesso configurada" : "Sem senha (modo dev)"}
        </p>
        <p className="text-sm" style={estiloSuave}>{SEM_SESSAO}</p>
      </div>
    </Bloco>
  )
}

// -- 02 · Credencial do aplicativo ------------------------------------------------

async function sha256(texto: string) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texto))
  return Array.from(new Uint8Array(bytes), (b) => b.toString(16).padStart(2, "0")).join("")
}

function Credencial() {
  const [senha, setSenha] = useState("")
  const [hash, setHash] = useState<{ de: string; valor: string } | null>(null)
  const ultima = useRef("")

  async function digitar(valor: string) {
    setSenha(valor)
    ultima.current = valor
    if (!valor) { setHash(null); return }
    const h = await sha256(valor)
    // Só vale o hash da última digitação: um cálculo atrasado não troca o que está na tela.
    if (ultima.current === valor) setHash({ de: valor, valor: h })
  }

  const visivel = hash && hash.de === senha ? hash.valor : null
  return (
    <Bloco indice="02" titulo="Credencial do aplicativo"
           descricao="Gere o hash localmente e armazene apenas o resultado em Secrets.">
      <p className="text-xs" style={estiloSuave}>
        Cole o hash gerado no campo APP_PASSWORD do .env ou do Streamlit Secrets. Nunca use a senha em texto puro em
        produção. O cálculo é feito no próprio navegador: a senha digitada não sai desta página.
      </p>
      {!globalThis.crypto?.subtle ? (
        <p role="alert" className="text-sm" style={{ color: "var(--cor-alerta)" }}>
          Este navegador não oferece o cálculo seguro de hash nesta página. Abra a web pelo endereço local
          (127.0.0.1 ou localhost) para gerar o hash.
        </p>
      ) : (
      <label className="grid gap-1 text-sm sm:max-w-sm">🔑 Senha para gerar o hash (APP_PASSWORD)
        <input type="password" autoComplete="off" value={senha} placeholder="Digite para gerar o hash SHA-256"
               onChange={(e) => void digitar(e.target.value)} className={classeCampo} style={estiloCampo} />
      </label>
      )}
      {visivel && <code aria-label="Hash SHA-256" className="block break-all rounded-md border px-3 py-2 text-xs"
                        style={{ borderColor: "var(--borda)" }}>{visivel}</code>}
    </Bloco>
  )
}

// -- 03 · Usuários cadastrados ----------------------------------------------------

const COLUNAS: Coluna<UsuarioCadastrado>[] = [
  { chave: "nome", rotulo: "Nome", valor: (u) => u.nome },
  { chave: "email", rotulo: "E-mail", valor: (u) => u.email },
  { chave: "cadastro", rotulo: "Cadastro", valor: (u) => u.cadastro },
  { chave: "situacao", rotulo: "Situação", valor: (u) => u.situacao },
  { chave: "perfil", rotulo: "Perfil", valor: (u) => u.perfil },
  { chave: "banco", rotulo: "Banco", valor: (u) => u.banco_nome },
]

function Usuarios({ dados }: { dados: Seguranca["usuarios"] }) {
  return (
    <Bloco indice="03" titulo="Usuários cadastrados"
           descricao="Quem tem acesso ao aplicativo, com data de cadastro e situação.">
      {!dados.permitido ? <p className="text-sm" style={estiloSuave}>{dados.motivo}</p>
        : dados.erro ? <p role="alert" className="text-sm" style={{ color: "var(--cor-negativo)" }}>{dados.erro}</p>
        : (
          <>
            {dados.avisos.map((a) => (
              <p key={a} role="alert" className="text-sm" style={{ color: "var(--cor-alerta)" }}>{a}</p>
            ))}
            {dados.linhas.length === 0 ? <p className="text-sm" style={estiloSuave}>Nenhum perfil cadastrado.</p> : (
              <Tabela rotulo="Usuários cadastrados" colunas={COLUNAS} linhas={dados.linhas}
                      idLinha={(u) => `${u.banco}:${u.id}`} />
            )}
            <p className="text-xs" style={estiloSuave}>
              {dados.ativos} ativo(s) de {dados.linhas.length} perfil(is). Desativar uma pessoa é feito no banco
              (profiles.active = FALSE).
            </p>
          </>
        )}
    </Bloco>
  )
}

// -- 04 · Usuários logados agora --------------------------------------------------

function Logados({ dados }: { dados: Seguranca["logados"] }) {
  return (
    <Bloco indice="04" titulo="Usuários logados agora"
           descricao="Quantas pessoas estão com o aplicativo aberto neste momento, e quem são.">
      <p className="text-sm" style={estiloSuave}>{dados.motivo}</p>
    </Bloco>
  )
}

// -- 05 · Excluir conta -----------------------------------------------------------

function Exclusao({ dados, aoExcluir }: { dados: Seguranca["exclusao"]; aoExcluir: (r: Recado) => void }) {
  const [escolha, setEscolha] = useState("")
  const [email, setEmail] = useState("")
  const [ocupado, setOcupado] = useState(false)
  const [recado, setRecado] = useState<Recado>(null)
  const alvo = dados.candidatos.find((c) => `${c.banco}:${c.id}` === escolha) ?? null
  const confere = !!alvo && email.trim().toLowerCase() === alvo.email.trim().toLowerCase()

  async function excluir() {
    if (!alvo) return
    setOcupado(true)
    try {
      const r = await excluirConta(alvo.id, alvo.banco, email)
      const novo: Recado = { tom: r.ok ? "positivo" : "negativo", texto: r.mensagem }
      if (r.ok) aoExcluir(novo)
      else setRecado(novo)
    } catch (err) {
      setRecado({ tom: "negativo", texto: erroDe(err) })
    } finally {
      setOcupado(false)
    }
  }

  return (
    <Bloco indice="05" titulo="Excluir conta"
           descricao="Apaga uma conta e todos os dados dela, no banco onde ela mora." recado={recado}>
      {!dados.permitido ? (
        <p className="text-sm" style={estiloSuave}>
          {dados.motivo ?? "A exclusão fica bloqueada enquanto a lista de usuários não carrega."}
        </p>
      ) : dados.candidatos.length === 0 ? (
        <p className="text-sm" style={estiloSuave}>Não há outra conta além da do administrador.</p>
      ) : (
        <div className="grid gap-2 sm:max-w-md">
          <label className="grid gap-1 text-sm">Conta
            <select value={escolha} onChange={(e) => { setEscolha(e.target.value); setEmail("") }}
                    className={classeCampo} style={estiloCampo}>
              <option value="">Escolha uma conta…</option>
              {dados.candidatos.map((c) => (
                <option key={`${c.banco}:${c.id}`} value={`${c.banco}:${c.id}`}>
                  {c.nome} — {c.email} ({c.banco_nome})
                </option>
              ))}
            </select>
          </label>
          {alvo && (
            <>
              <p role="alert" className="text-sm" style={{ color: "var(--cor-negativo)" }}>
                Isto apaga a conta de {alvo.nome} e TODOS os dados dela no {alvo.banco_nome}. Não tem volta.
              </p>
              <label className="grid gap-1 text-sm">Para confirmar, digite o e-mail da conta
                <input type="text" autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)}
                       className={classeCampo} style={estiloCampo} />
              </label>
              <button type="button" className={classeBotao} disabled={ocupado || !confere} onClick={() => void excluir()}
                      style={{ ...estiloBotao, borderColor: "var(--cor-negativo)", color: "var(--cor-negativo)" }}>
                Excluir conta e todos os dados
              </button>
            </>
          )}
        </div>
      )}
    </Bloco>
  )
}

// -- aba --------------------------------------------------------------------------

export function SegurancaApp() {
  const { estado, recarregar } = useDados(buscarSeguranca)
  const [recadoExclusao, setRecadoExclusao] = useState<Recado>(null)

  function aoExcluir(r: Recado) {
    setRecadoExclusao(r)
    recarregar()
  }

  return (
    <div className="space-y-4">
      <MinhaConta />
      {estado.tipo === "carregando" && <p role="status" style={estiloSuave}>Carregando…</p>}
      {estado.tipo === "erro" && (
        <div role="alert" style={{ color: "var(--cor-negativo)" }}>
          <p>Não foi possível carregar: {estado.mensagem}</p>
          <button type="button" onClick={recarregar} className={`mt-2 ${classeBotao}`} style={estiloBotao}>
            Tentar de novo
          </button>
        </div>
      )}
      {estado.tipo === "ok" && (
        <>
          <Protecao dados={estado.dados} />
          <Credencial />
          <Usuarios dados={estado.dados.usuarios} />
          <Logados dados={estado.dados.logados} />
          <MostraRecado recado={recadoExclusao} />
          <Exclusao dados={estado.dados.exclusao} aoExcluir={aoExcluir} />
        </>
      )}
    </div>
  )
}
