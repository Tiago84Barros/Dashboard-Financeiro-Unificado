import { useState } from "react"
import { CarregaDados } from "@/kit/CarregaDados"
import { dataCompleta, moeda } from "@/lib/format"
import { classeBotao, classeCampo, estiloBotao, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import { useGravacaoLancamento } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import {
  buscarOpcoesCnpj, classificarLancamentos, corrigirCategoria, criarCategoria, excluirCategoria,
  excluirLancamento, renomearCategoria,
} from "./api"
import { Confirmacao, FormLancamentoCnpj, Nota, OpcoesCategoria, Secao } from "./GravacaoComum"
import { SEM_CATEGORIA, type AoGravar } from "./gravacao"
import type { Lancamentos, OpcoesCnpj } from "./tipos"

/**
 * As gravações da aba Lançamentos, na ordem da view: Classificar, Corrigir categoria, Categorias da
 * empresa, Novo lançamento manual e Excluir lançamento manual. Cada gravação chama `aoGravar`, e a tela
 * relê lançamentos e opções.
 */
export function GravacoesLancamentos({ d, aoGravar }: { d: Lancamentos; aoGravar: AoGravar }) {
  return (
    <CarregaDados discreto buscar={buscarOpcoesCnpj}>
      {(o) => (
        <>
          {d.pendentes.length > 0 && <Classificar d={d} o={o} aoGravar={aoGravar} />}
          {d.linhas.length > 0 && <Corrigir d={d} o={o} aoGravar={aoGravar} />}
          <CategoriasDaEmpresa o={o} aoGravar={aoGravar} />
          <Secao titulo="➕ Novo lançamento manual">
            <Nota>
              Para o que não passa pelo extrato ou ainda não aconteceu. Quando o extrato trouxer o mesmo valor
              perto da data, a importação concilia em vez de duplicar.
            </Nota>
            <FormLancamentoCnpj o={o} previstoPadrao={false} aoGravar={aoGravar} />
          </Secao>
          {o.manuais.length > 0 && <ExcluirManual o={o} aoGravar={aoGravar} />}
        </>
      )}
    </CarregaDados>
  )
}

function Classificar({ d, o, aoGravar }: { d: Lancamentos; o: OpcoesCnpj; aoGravar: AoGravar }) {
  const [escolhas, setEscolhas] = useState<Record<string, string>>({})
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar)

  function salvar() {
    const lista = d.pendentes
      .map((p) => ({ id: String(p.id), categoria: escolhas[String(p.id)] ?? SEM_CATEGORIA }))
      .filter((e) => e.categoria !== SEM_CATEGORIA)
    if (!lista.length) { setRecado({ tom: "erro", texto: "Escolha a categoria de pelo menos um lançamento." }); return }
    void rodar(() => classificarLancamentos(lista))
  }

  return (
    <section className="mt-4">
      <h3 className="text-base font-semibold">Classificar ({d.pendentes.length} sem categoria)</h3>
      <Nota>A categoria escolhida vale também para os próximos extratos da mesma contraparte.</Nota>
      <form className="mt-2 grid gap-2" onSubmit={(ev) => { ev.preventDefault(); salvar() }}>
        <fieldset disabled={ocupado} className="grid gap-2">
          {d.pendentes.map((p) => {
            const id = String(p.id)
            return (
              <div key={id} data-testid={`pendente-${id}`} className="grid items-center gap-2 sm:grid-cols-[3fr_2fr]">
                <span className="text-sm">
                  {dataCompleta(p.data)} · {p.descricao} · <strong>{moeda(p.valor)}</strong>
                </span>
                <select aria-label={`Categoria de ${p.descricao}`} className={classeCampo} style={estiloCampo}
                        value={escolhas[id] ?? SEM_CATEGORIA}
                        onChange={(ev) => setEscolhas({ ...escolhas, [id]: ev.target.value })}>
                  <OpcoesCategoria o={o} />
                </select>
              </div>
            )
          })}
        </fieldset>
        <div className="flex flex-wrap items-center gap-3">
          <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>
            {ocupado ? "Salvando…" : "Salvar categorias"}
          </button>
          <RecadoDoEditor recado={recado} />
        </div>
      </form>
    </section>
  )
}

function Corrigir({ d, o, aoGravar }: { d: Lancamentos; o: OpcoesCnpj; aoGravar: AoGravar }) {
  const [id, setId] = useState(String(d.linhas[0].id))
  const atual = d.linhas.find((l) => String(l.id) === id) ?? d.linhas[0]
  const [categoria, setCategoria] = useState<string>(atual.categoria ?? SEM_CATEGORIA)
  const [lembrar, setLembrar] = useState(true)
  const { ocupado, recado, rodar } = useGravacaoLancamento(aoGravar)

  function trocar(novo: string) {
    setId(novo)
    // Como a view: a nova categoria começa na categoria atual do lançamento escolhido.
    setCategoria(d.linhas.find((l) => String(l.id) === novo)?.categoria ?? SEM_CATEGORIA)
  }

  return (
    <Secao titulo="✏️ Corrigir categoria">
      <Nota>
        Para qualquer lançamento do período, inclusive os já classificados: um aporte de sócio aceito como
        receita, por exemplo. Corrigir aqui muda a DRE e o DAS estimado. A lista segue os filtros acima.
      </Nota>
      <fieldset disabled={ocupado} className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm">Lançamento
          <select className={classeCampo} style={estiloCampo} value={id} onChange={(ev) => trocar(ev.target.value)}>
            {d.linhas.map((l) => (
              <option key={String(l.id)} value={String(l.id)}>
                {dataCompleta(l.data)} · {l.descricao} · {moeda(l.valor)} · {l.categoria_rotulo}
              </option>
            ))}
          </select>
        </label>
        <label className="grid gap-1 text-sm">Nova categoria
          <select className={classeCampo} style={estiloCampo} value={categoria} onChange={(ev) => setCategoria(ev.target.value)}>
            <OpcoesCategoria o={o} />
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm sm:col-span-2">
          <input type="checkbox" checked={lembrar} onChange={(ev) => setLembrar(ev.target.checked)} />
          Usar esta categoria para os próximos extratos desta contraparte
        </label>
      </fieldset>
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className={classeBotao} style={estiloPrimario} disabled={ocupado}
                onClick={() => void rodar(() => corrigirCategoria(id, categoria || null, lembrar))}>
          {ocupado ? "Salvando…" : "Salvar correção"}
        </button>
        <RecadoDoEditor recado={recado} />
      </div>
    </Secao>
  )
}

function CategoriasDaEmpresa({ o, aoGravar }: { o: OpcoesCnpj; aoGravar: AoGravar }) {
  const [nome, setNome] = useState("")
  const [grupo, setGrupo] = useState(o.grupo_padrao)
  const [codigo, setCodigo] = useState(o.proprias[0]?.codigo ?? "")
  const [novoNome, setNovoNome] = useState("")
  const [confirmado, setConfirmado] = useState(false)
  // Criar, renomear e excluir mexem no mesmo plano de contas: uma gravação por vez.
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar)
  const escolhida = o.proprias.find((p) => p.codigo === codigo)

  function criar() {
    if (!nome.trim()) { setRecado({ tom: "erro", texto: "Informe o nome da categoria." }); return }
    void rodar(() => criarCategoria(nome, grupo))
  }
  function renomear() {
    if (!novoNome.trim()) { setRecado({ tom: "erro", texto: "Informe o novo nome." }); return }
    void rodar(() => renomearCategoria(codigo, novoNome))
  }

  return (
    <Secao titulo="🏷️ Categorias da empresa">
      <Nota>
        Além das categorias do app, crie as suas. Cada uma entra numa linha da DRE, e é a linha que decide onde o
        valor soma: na receita (e no DAS), nas despesas ou fora do resultado.
      </Nota>
      <form className="grid gap-3" onSubmit={(ev) => { ev.preventDefault(); criar() }}>
        <fieldset disabled={ocupado} className="grid gap-3 sm:grid-cols-2">
          <label className="grid gap-1 text-sm">Nome da categoria
            <input className={classeCampo} style={estiloCampo} maxLength={60} placeholder="ex.: Comissões de vendedores"
                   value={nome} onChange={(ev) => setNome(ev.target.value)} />
          </label>
          <label className="grid gap-1 text-sm">Linha da DRE
            <select className={classeCampo} style={estiloCampo} value={grupo} onChange={(ev) => setGrupo(ev.target.value)}>
              {o.grupos.map((g) => <option key={g.valor} value={g.valor}>{g.rotulo}</option>)}
            </select>
          </label>
        </fieldset>
        <p className="text-xs" style={estiloSuave}>
          {o.grupos.map((g, i) => (
            <span key={g.valor}>{i > 0 && " · "}<strong>{g.rotulo}</strong>: {g.efeito}</span>
          ))}
        </p>
        <div>
          <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>Criar categoria</button>
        </div>
      </form>

      {o.proprias.length === 0
        ? <Nota>Nenhuma categoria criada ainda.</Nota>
        : (
          <>
            <table className="w-full text-sm" aria-label="Categorias criadas">
              <thead>
                <tr className="text-left" style={estiloSuave}><th>Categoria</th><th>Linha da DRE</th><th className="text-right">Lançamentos</th></tr>
              </thead>
              <tbody>
                {o.proprias.map((p) => (
                  <tr key={p.codigo}><td>{p.nome}</td><td>{p.grupo_rotulo}</td><td className="text-right">{p.usos}</td></tr>
                ))}
              </tbody>
            </table>
            <fieldset disabled={ocupado} className="grid gap-3 sm:grid-cols-2">
              <label className="grid gap-1 text-sm">Categoria criada
                <select className={classeCampo} style={estiloCampo} value={codigo}
                        onChange={(ev) => { setCodigo(ev.target.value); setConfirmado(false) }}>
                  {o.proprias.map((p) => <option key={p.codigo} value={p.codigo}>{p.nome}</option>)}
                </select>
              </label>
              <label className="grid gap-1 text-sm">Novo nome
                <input className={classeCampo} style={estiloCampo} maxLength={60} value={novoNome}
                       onChange={(ev) => setNovoNome(ev.target.value)} />
              </label>
            </fieldset>
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado} onClick={renomear}>Renomear</button>
              {escolhida && escolhida.usos > 0
                ? <span className="text-xs" style={estiloSuave}>
                    Só categoria sem lançamento. Troque a categoria dos lançamentos em "Corrigir categoria" antes.
                  </span>
                : (
                  <>
                    <Confirmacao texto={`Confirmo: excluir a categoria ${escolhida?.nome ?? ""}`} marcado={confirmado}
                                 ocupado={ocupado} aoMudar={setConfirmado} />
                    <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado || !confirmado}
                            onClick={() => { setConfirmado(false); void rodar(() => excluirCategoria(codigo)) }}>
                      Excluir
                    </button>
                  </>
                )}
            </div>
            <Nota>
              A linha da DRE não muda depois de criada: mudar levaria os valores já lançados de uma linha para outra
              sem aviso. Para isso, crie outra categoria e corrija os lançamentos.
            </Nota>
          </>
        )}
      <RecadoDoEditor recado={recado} />
    </Secao>
  )
}

function ExcluirManual({ o, aoGravar }: { o: OpcoesCnpj; aoGravar: AoGravar }) {
  const [id, setId] = useState(String(o.manuais[0].id))
  const [confirmado, setConfirmado] = useState(false)
  const { ocupado, recado, rodar } = useGravacaoLancamento(aoGravar)
  return (
    <Secao titulo="🗑️ Excluir lançamento manual">
      <label className="grid gap-1 text-sm">Lançamento
        <select className={classeCampo} style={estiloCampo} value={id} disabled={ocupado}
                onChange={(ev) => { setId(ev.target.value); setConfirmado(false) }}>
          {o.manuais.map((m) => (
            <option key={String(m.id)} value={String(m.id)}>{dataCompleta(m.data)} · {m.descricao} · {moeda(m.valor)}</option>
          ))}
        </select>
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <Confirmacao texto="Confirmo: excluir este lançamento" marcado={confirmado} ocupado={ocupado} aoMudar={setConfirmado} />
        <button type="button" className={classeBotao} style={estiloBotao} disabled={ocupado || !confirmado}
                onClick={() => { setConfirmado(false); void rodar(() => excluirLancamento(id)) }}>
          Excluir
        </button>
        <RecadoDoEditor recado={recado} />
      </div>
    </Secao>
  )
}
