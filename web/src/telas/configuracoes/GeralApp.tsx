import { Fragment, useState, type ReactNode } from "react"
import { useDados, type Estado } from "@/hooks/useDados"
import { CarregaDados } from "@/kit/CarregaDados"
import type { Tom } from "@/types"
import {
  buscarCategorias, buscarGeral, criarCategoria, devolverCategorias, limparMemoria, retirarCategorias,
  salvarOrcamento, salvarSecoes,
} from "./api"
import { EVENTO_SECOES } from "./eventos"
import type { Categorias, Geral, Memoria, Orcamento, RespostaGravacao, Secoes, TipoCategoria } from "./tipos"

const estiloSuave = { color: "var(--texto-suave)" }
const classeBotao = "rounded-md border px-3 py-1.5 text-sm disabled:cursor-not-allowed disabled:opacity-50"
const estiloBotao = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }
const estiloPrimario = { borderColor: "var(--cor-info)", background: "var(--cor-info)", color: "#fff" }
const classeCampo = "rounded-md border px-2 py-1.5 text-sm"
const estiloCampo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }

type Recado = { tom: Tom; texto: string } | null

/** O recado mora na aba, não no bloco: depois de gravar, o bloco relê e renasce. */
interface Gravador { aoGravar: () => void; recado: Recado; setRecado: (r: Recado) => void }

function Bloco({ indice, titulo, descricao, recado, children }: {
  indice: string; titulo: string; descricao: string; recado?: Recado; children: ReactNode
}) {
  return (
    <section className="space-y-3 rounded-xl border p-4" style={{ borderColor: "var(--borda)", background: "var(--cartao)" }}>
      <header>
        <p className="text-xs font-semibold" style={estiloSuave}>{indice}</p>
        <h3 className="text-lg font-semibold">{titulo}</h3>
        <p className="text-sm" style={estiloSuave}>{descricao}</p>
      </header>
      <MostraRecado recado={recado ?? null} />
      {children}
    </section>
  )
}

function MostraRecado({ recado }: { recado: Recado }) {
  if (!recado) return null
  return (
    <p role={recado.tom === "negativo" ? "alert" : "status"} className="rounded-md border px-3 py-2 text-sm"
       style={{ borderColor: `var(--cor-${recado.tom})`, color: "var(--texto)" }}>
      {recado.texto}
    </p>
  )
}

/** Resposta da API vira recado: erro fica na tela, acerto avisa e relê a aba. */
function useGravacao({ aoGravar, setRecado }: Gravador) {
  const [ocupado, setOcupado] = useState(false)
  async function gravar(acao: () => Promise<RespostaGravacao>, depois?: () => void) {
    setOcupado(true)
    try {
      const r = await acao()
      setRecado({ tom: r.ok ? "positivo" : "negativo", texto: r.mensagem })
      if (r.ok) { depois?.(); aoGravar() }
    } catch (e) {
      setRecado({ tom: "negativo", texto: e instanceof Error ? e.message : String(e) })
    } finally {
      setOcupado(false)
    }
  }
  return { ocupado, gravar }
}

/**
 * Carregando e erro da leitura da aba, dentro de cada bloco.
 *
 * Gravar num bloco relê a aba inteira, mas só ESSE bloco renasce: os outros
 * seguem com a leitura anterior e com o que o usuário já digitou neles (antes,
 * criar uma categoria apagava o rascunho dos limites e das seções).
 */
function Leitura({ leitura, versao, reler, children }: {
  leitura: LeituraGeral; versao: number; reler: () => void; children: (d: Geral) => ReactNode
}) {
  const { estado, ultima } = leitura
  if (ultima && ultima.pedido >= versao) return <Fragment key={versao}>{children(ultima.dados)}</Fragment>
  if (estado.tipo === "carregando") return <p role="status" style={estiloSuave}>Carregando…</p>
  if (estado.tipo === "erro") {
    return (
      <div role="alert" style={{ color: "var(--cor-negativo)" }}>
        <p>Não foi possível carregar: {estado.mensagem}</p>
        <button type="button" onClick={reler} className={`mt-2 ${classeBotao}`} style={estiloBotao}>Tentar de novo</button>
      </div>
    )
  }
  return <Fragment key={versao}>{children(estado.dados)}</Fragment>
}

interface LeituraGeral { estado: Estado<Geral>; ultima: { pedido: number; dados: Geral } | null }

// -- 02 · Seções do aplicativo ----------------------------------------------------

function nomes(lista: string[], todas: Secoes["opcionais"]) {
  return lista.map((m) => todas.find((s) => s.modulo === m)?.nome ?? m).join(", ")
}

function ConteudoSecoes({ dados, g }: { dados: Secoes; g: Gravador }) {
  const [ocultas, setOcultas] = useState<string[]>(dados.ocultas)
  const { ocupado, gravar } = useGravacao(g)
  const ordem = dados.opcionais.map((s) => s.modulo)
  const novas = ordem.filter((m) => ocultas.includes(m))
  const saem = novas.filter((m) => !dados.ocultas.includes(m))
  const voltam = ordem.filter((m) => dados.ocultas.includes(m) && !novas.includes(m))

  let resumo = `${ordem.length - novas.length} de ${ordem.length} seções ligadas, além das duas fixas.`
  if (saem.length || voltam.length) {
    const partes: string[] = []
    if (saem.length) partes.push("saem do menu: " + nomes(saem, dados.opcionais))
    if (voltam.length) partes.push("voltam ao menu: " + nomes(voltam, dados.opcionais))
    resumo += " Ao salvar, " + partes.join("; ") + "."
  }
  if (dados.leitura_falhou) {
    resumo += " Salvar fica bloqueado até a escolha salva ser lida: gravar agora apagaria o que você já tinha tirado do menu."
  }

  const alternar = (m: string) =>
    setOcultas((atual) => (atual.includes(m) ? atual.filter((x) => x !== m) : [...atual, m]))

  return (
    <>
      {dados.leitura_falhou && (
        <div className="space-y-2">
          <p role="alert" className="text-sm" style={{ color: "var(--cor-alerta)" }}>
            Não foi possível ler a sua escolha salva. Por segurança, o menu mostra todas as seções até a leitura voltar.
          </p>
          <button type="button" className={classeBotao} style={estiloBotao} onClick={g.aoGravar}>🔄 Ler de novo</button>
        </div>
      )}
      <p className="text-sm">
        Sempre no menu: <strong>{dados.fixas.map((s) => s.rotulo).join(" e ")}</strong> — a porta de entrada e o lugar onde esta escolha se desfaz.
      </p>
      <p className="text-xs" style={estiloSuave}>
        Conta nova começa só com {dados.conta_nova.join(" e ")} ligados; as outras seções ficam aqui, prontas para ligar.
      </p>
      <div className="grid gap-2 sm:grid-cols-2">
        {dados.opcionais.map((s) => (
          <label key={s.modulo} className="flex items-start gap-2 text-sm" title={s.descricao}>
            <input type="checkbox" className="mt-1" checked={!ocultas.includes(s.modulo)}
                   onChange={() => alternar(s.modulo)} />
            <span>
              {s.rotulo}
              {s.descricao && <span className="block text-xs" style={estiloSuave}>{s.descricao}</span>}
            </span>
          </label>
        ))}
      </div>
      <p className="text-xs" style={estiloSuave}>{resumo}</p>
      <button type="button" className={classeBotao} style={estiloPrimario}
              disabled={ocupado || dados.leitura_falhou || !(saem.length || voltam.length)}
              onClick={() => gravar(() => salvarSecoes(novas), () => window.dispatchEvent(new Event(EVENTO_SECOES)))}>
        💾 Salvar seções
      </button>
    </>
  )
}

// -- 03 · Categorias do Controle Financeiro ----------------------------------------

function Marcaveis({ titulo, itens, escolhidos, alternar }: {
  titulo: string; itens: { id: string; nome: string }[]; escolhidos: string[]; alternar: (id: string) => void
}) {
  return (
    <fieldset className="space-y-1">
      <legend className="text-sm font-medium">{titulo}</legend>
      <div className="grid gap-1 sm:grid-cols-3">
        {itens.map((c) => (
          <label key={c.id} className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={escolhidos.includes(c.id)} onChange={() => alternar(c.id)} />
            {c.nome}
          </label>
        ))}
      </div>
    </fieldset>
  )
}

function alternarEm(set: (f: (a: string[]) => string[]) => void) {
  return (id: string) => set((a) => (a.includes(id) ? a.filter((x) => x !== id) : [...a, id]))
}

function ConteudoCategorias({ dados, gravar, ocupado }: {
  dados: Categorias; gravar: ReturnType<typeof useGravacao>["gravar"]; ocupado: boolean
}) {
  const [nome, setNome] = useState("")
  const [retirar, setRetirar] = useState<string[]>([])
  const [devolver, setDevolver] = useState<string[]>([])
  if (dados.erro) return <p role="alert" style={{ color: "var(--cor-negativo)" }}>{dados.erro}</p>

  const rotulo = dados.rotulo
  const candidatas = dados.no_seletor.filter((c): c is typeof c & { id: string } => c.id !== null)
  const retiradas = dados.retiradas.filter((c): c is typeof c & { id: string } => c.id !== null)
  const todasEscolhidas = retirar.length > 0 && retirar.length >= candidatas.length

  return (
    <div className="space-y-3">
      {dados.sem_banco.length > 0 && (
        <p role="note" className="text-sm" style={{ color: "var(--cor-alerta)" }}>
          ⚠️ Categorias ainda não existem no banco e gravam lançamento sem categoria: {dados.sem_banco.join(", ")}.
          Rode a migration 072 (supabase_unificado/schema/072_categorias.sql) no Supabase.
        </p>
      )}
      <p className="text-xs" style={estiloSuave}>
        {dados.no_seletor.length} categoria(s) no seletor de {rotulo}: {dados.no_seletor.map((c) => c.nome).join(", ")}
      </p>
      <form className="flex flex-wrap items-end gap-2" onSubmit={(e) => {
        e.preventDefault()
        void gravar(() => criarCategoria(nome.trim(), dados.tipo), () => setNome(""))
      }}>
        <label className="flex flex-col text-sm">
          Nova categoria
          <input className={classeCampo} style={estiloCampo} value={nome} maxLength={200}
                 placeholder="Ex.: Previdência" onChange={(e) => setNome(e.target.value)} />
        </label>
        <button type="submit" className={classeBotao} style={estiloBotao} disabled={ocupado || !nome.trim()}>
          ➕ Criar categoria
        </button>
      </form>

      {candidatas.length > 0 && (
        <div className="space-y-2">
          <Marcaveis titulo="Retirar do seletor" itens={candidatas} escolhidos={retirar} alternar={alternarEm(setRetirar)} />
          <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado || !retirar.length || todasEscolhidas}
                  onClick={() => gravar(() => retirarCategorias(retirar, dados.tipo), () => setRetirar([]))}>
            ➖ Retirar categoria
          </button>
          <p className="text-xs" style={estiloSuave}>
            {todasEscolhidas
              ? `Deixe ao menos uma categoria em ${rotulo}: sem nenhuma, o lançamento seria gravado sem categoria.`
              : "Retirar só tira a opção do seu lançamento. Os lançamentos antigos continuam com a categoria, os totais não mudam e ela pode voltar quando você quiser."}
          </p>
        </div>
      )}

      {retiradas.length > 0 && (
        <div className="space-y-2">
          <Marcaveis titulo={`Retiradas de ${rotulo} (${retiradas.length})`} itens={retiradas}
                     escolhidos={devolver} alternar={alternarEm(setDevolver)} />
          <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado || !devolver.length}
                  onClick={() => gravar(() => devolverCategorias(devolver), () => setDevolver([]))}>
            ↩️ Devolver ao seletor
          </button>
        </div>
      )}
    </div>
  )
}

function BlocoCategorias({ versao, tipo, setTipo, g }: {
  versao: number; tipo: TipoCategoria; setTipo: (t: TipoCategoria) => void; g: Gravador
}) {
  const { ocupado, gravar } = useGravacao(g)
  return (
    <Bloco indice="03" titulo="🏷️ Categorias do Controle Financeiro" recado={g.recado}
           descricao="Crie as suas categorias e retire do seletor as que você não usa. Retirar não apaga lançamento.">
      <label className="flex flex-col text-sm sm:w-60">
        Tipo
        <select className={classeCampo} style={estiloCampo} value={tipo}
                onChange={(e) => { setTipo(e.target.value as TipoCategoria); g.setRecado(null) }}>
          <option value="entrada">Entrada</option>
          <option value="saida">Saída</option>
          <option value="investimento">Investimento</option>
        </select>
      </label>
      <CarregaDados buscar={() => buscarCategorias(tipo)} chave={`${tipo}#${versao}`}>
        {(dados) => <ConteudoCategorias key={`${tipo}#${versao}`} dados={dados} gravar={gravar} ocupado={ocupado} />}
      </CarregaDados>
    </Bloco>
  )
}

// -- 04 · Limites de orçamento --------------------------------------------------

function ConteudoOrcamento({ dados, g }: { dados: Orcamento; g: Gravador }) {
  const [valores, setValores] = useState<Record<string, string>>(
    () => Object.fromEntries(dados.itens.map((i) => [i.id, String(i.limite)])),
  )
  const { ocupado, gravar } = useGravacao(g)

  if (dados.erro) return <p role="alert" style={{ color: "var(--cor-negativo)" }}>{dados.erro}</p>
  if (!dados.itens.length) {
    return <p className="text-sm" style={estiloSuave}>Nenhuma categoria de despesa no seu seletor.</p>
  }

  function enviar() {
    const limites: Record<string, number> = {}
    for (const item of dados.itens) {
      const texto = valores[item.id] ?? String(item.limite)
      const n = Number(texto.replace(",", "."))
      if (!Number.isFinite(n) || n < 0 || texto.trim() === "") {
        g.setRecado({ tom: "negativo", texto: `Valor inválido em ${item.nome}: use um número maior ou igual a zero.` })
        return
      }
      limites[item.id] = n
    }
    void gravar(() => salvarOrcamento(limites))
  }

  return (
    <>
      <p className="text-xs" style={estiloSuave}>
        O limite gravado vale de {dados.mes} em diante, até você gravar outro valor num mês seguinte. Zerar encerra o
        limite daqui para a frente, sem mexer nos meses anteriores. Categoria retirada do seletor não aparece aqui.
      </p>
      <form className="space-y-3" onSubmit={(e) => { e.preventDefault(); enviar() }}>
        <div className="grid gap-2 sm:grid-cols-3">
          {dados.itens.map((item) => (
            <label key={item.id} className="flex flex-col text-sm"
                   title={item.retirada ? "Retirada do seletor, mas com limite em vigor: zere para encerrá-lo." : undefined}>
              {item.retirada ? `${item.nome} (retirada)` : item.nome}
              <input type="number" min={0} step="any" inputMode="decimal" className={classeCampo} style={estiloCampo}
                     value={valores[item.id] ?? String(item.limite)}
                     onChange={(e) => setValores((v) => ({ ...v, [item.id]: e.target.value }))} />
            </label>
          ))}
        </div>
        <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>Salvar limites</button>
      </form>
    </>
  )
}

// -- 06 · Limpar histórico da LLM -------------------------------------------------

function ConteudoMemoria({ dados, g }: { dados: Memoria; g: Gravador }) {
  const [escolha, setEscolha] = useState(dados.secoes[0]?.prefixo ?? dados.todas)
  const [confirmado, setConfirmado] = useState(false)
  const { ocupado, gravar } = useGravacao(g)
  if (dados.erro) return <p role="alert" style={{ color: "var(--cor-negativo)" }}>{dados.erro}</p>
  const quantas = escolha === dados.todas
    ? dados.total
    : dados.secoes.find((s) => s.prefixo === escolha)?.conversas ?? 0

  return (
    <>
      <label className="flex flex-col text-sm sm:w-80">
        Seção
        <select className={classeCampo} style={estiloCampo} value={escolha}
                onChange={(e) => { setEscolha(e.target.value); setConfirmado(false) }}>
          {dados.secoes.map((s) => <option key={s.prefixo} value={s.prefixo}>{`${s.rotulo} (${s.conversas})`}</option>)}
          <option value={dados.todas}>{`Todas as seções (${dados.total})`}</option>
        </select>
      </label>
      <p className="text-xs" style={estiloSuave}>
        {quantas ? `Serão apagadas ${quantas} conversa(s). Não há como desfazer.` : "Não há conversa gravada para esta escolha."}
      </p>
      {quantas > 0 && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={confirmado} onChange={(e) => setConfirmado(e.target.checked)} />
          Entendi que as conversas apagadas não voltam
        </label>
      )}
      <button type="button" className={classeBotao} style={estiloPrimario} disabled={ocupado || !quantas || !confirmado}
              onClick={() => gravar(() => limparMemoria(escolha), () => setConfirmado(false))}>
        🗑️ Apagar histórico
      </button>
    </>
  )
}

// -- a aba --------------------------------------------------------------------------

export function GeralApp() {
  // pedido: cada releitura da aba; versoes: o pedido que cada bloco esperou.
  const [pedido, setPedido] = useState(0)
  const [versoes, setVersoes] = useState<Record<string, number>>({})
  const [ultima, setUltima] = useState<LeituraGeral["ultima"]>(null)
  const [recados, setRecados] = useState<Record<string, Recado>>({})
  const [tipo, setTipo] = useState<TipoCategoria>("saida")
  const { estado } = useDados(buscarGeral, String(pedido))
  // Guarda a última leitura boa (ajuste de estado no render, sem efeito).
  if (estado.tipo === "ok" && ultima?.pedido !== pedido) setUltima({ pedido, dados: estado.dados })
  const leitura: LeituraGeral = { estado, ultima }
  const relerBloco = (bloco: string) => () => {
    const novo = pedido + 1
    setPedido(novo)
    setVersoes((v) => ({ ...v, [bloco]: novo }))
  }
  const v = (bloco: string) => versoes[bloco] ?? 0
  const g = (bloco: string): Gravador => ({
    aoGravar: relerBloco(bloco),
    recado: recados[bloco] ?? null,
    setRecado: (r) => setRecados((atual) => ({ ...atual, [bloco]: r })),
  })
  return (
    <div className="space-y-4">
      <p className="text-sm" style={estiloSuave}>
        A Estratégia e o Cenário de Investimentos se configuram em Investimentos → Inteligência dos Ativos.
      </p>
      <Bloco indice="01" titulo="🎨 Tema do aplicativo"
             descricao="Claro ou escuro: muda só quando você escolhe, pelo botão de tema do menu lateral.">
        <p className="text-xs" style={estiloSuave}>Na web, a escolha fica guardada neste navegador.</p>
      </Bloco>
      <Bloco indice="02" titulo="🧭 Seções do aplicativo" recado={recados.secoes ?? null}
             descricao="Escolha o que aparece no menu lateral e no Dashboard Geral. Tirar do menu não apaga nada: a seção volta inteira quando você a ligar.">
        <Leitura leitura={leitura} versao={v("secoes")} reler={relerBloco("secoes")}>{(d) => <ConteudoSecoes dados={d.secoes} g={g("secoes")} />}</Leitura>
      </Bloco>
      <BlocoCategorias versao={v("categorias")} tipo={tipo} setTipo={setTipo} g={g("categorias")} />
      <Bloco indice="04" titulo="🎯 Limites de orçamento" recado={recados.orcamento ?? null}
             descricao="O teto mensal de gasto por categoria de despesa que os alertas e os painéis usam.">
        <Leitura leitura={leitura} versao={v("orcamento")} reler={relerBloco("orcamento")}>{(d) => <ConteudoOrcamento dados={d.orcamento} g={g("orcamento")} />}</Leitura>
      </Bloco>
      <Bloco indice="05" titulo="👤 Trocar de usuário" descricao="Não se aplica à versão web.">
        <p className="text-xs" style={estiloSuave}>
          A versão web roda só neste computador, para o dono configurado nele: não há sessão a encerrar.
        </p>
      </Bloco>
      <Bloco indice="06" titulo="🧹 Limpar histórico da LLM" recado={recados.memoria ?? null}
             descricao="Escolha a seção cuja conversa deve ser apagada. Nada é apagado sem a escolha e o clique.">
        <Leitura leitura={leitura} versao={v("memoria")} reler={relerBloco("memoria")}>{(d) => <ConteudoMemoria dados={d.memoria} g={g("memoria")} />}</Leitura>
      </Bloco>
    </div>
  )
}
