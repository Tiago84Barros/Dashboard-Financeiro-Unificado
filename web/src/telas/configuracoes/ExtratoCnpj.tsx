/**
 * 🔁 Atualização de dados → 🏢 CNPJ → 01 Extrato da empresa.
 *
 * O mesmo fluxo do Streamlit (`views/cnpj_upload.py`): escolher o OFX, ver os
 * movimentos novos com a categoria sugerida, conferir os pares com os
 * lançamentos feitos à mão e o saldo do banco, e só então importar. A API relê
 * o arquivo a cada pedido e usa as funções do Controle CNPJ (`core/pj`); a
 * tela só guarda a categoria escolhida, os pares desmarcados e formata.
 */
import { useEffect, useRef, useState } from "react"
import { KpiCard } from "@/kit/KpiCard"
import { dataCompleta, moeda } from "@/lib/format"
import type { Tom } from "@/types"
import { type Acao, useAcao } from "./acoes"
import { type ArquivoLido, buscarCnpj, conciliarCnpj, importarCnpj, previaCnpj } from "./api"
import { emMb, lerArquivo } from "./arquivo"
import { classeArquivo, classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "./estilos"
import { Releitura } from "./Releitura"
import type { CnpjTela, ConciliacaoCnpj, ConferenciaCnpj, PreviaCnpj } from "./tipos"
import { Bloco, MostraRecado, MostraSaida } from "./ui"

/** Espera depois do último clique numa caixa antes de pedir a conciliação de novo. */
const ESPERA_MS = 300

/** Nome da categoria que deixa o movimento fora da DRE (o `SEM_CATEGORIA` do `core/pj`). */
const SEM_CATEGORIA = "Sem categoria"

/** Conciliação pronta para um pedido (`chave`): o resultado ou o erro da API. */
interface Conciliada { chave: string; resultado: ConciliacaoCnpj | null; erro: string | null }

const mensagem = (e: unknown) => (e instanceof Error ? e.message : String(e))

function Tabela({ p, categorias, mudar }: {
  p: PreviaCnpj; categorias: Record<number, string>; mudar: (indice: number, categoria: string) => void
}) {
  const th = "px-2 py-1 text-left text-xs font-semibold"
  return (
    <div className="max-h-[480px] overflow-auto rounded-md border" style={{ borderColor: "var(--borda)" }}>
      <table aria-label="Movimentos novos do extrato da empresa" className="w-full text-sm">
        <thead className="sticky top-0" style={{ background: "var(--cartao)" }}>
          <tr>
            <th className={th}>Data</th><th className={th}>Descrição</th>
            <th className={`${th} text-right`}>Valor</th><th className={th}>Categoria</th>
          </tr>
        </thead>
        <tbody>
          {p.linhas.map((l, i) => (
            <tr key={l.indice} className="border-t" style={{ borderColor: "var(--borda)" }}>
              <td className="whitespace-nowrap px-2 py-1">{dataCompleta(l.data)}</td>
              <td className="px-2 py-1">{l.descricao}</td>
              <td className="whitespace-nowrap px-2 py-1 text-right">{moeda(l.valor)}</td>
              <td className="px-2 py-1">
                <select aria-label={`Categoria da linha ${i + 1}`} className={`${classeCampo} w-full`}
                        style={estiloCampo} value={categorias[l.indice] ?? l.categoria}
                        onChange={(ev) => mudar(l.indice, ev.target.value)}>
                  {p.categorias.map((c) => <option key={c} value={c}>{c}</option>)}
                </select>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Conferencia({ c }: { c: ConferenciaCnpj }) {
  if (c.tipo === "sem_saldo") {
    return (
      <p className="text-sm" style={estiloSuave}>
        O arquivo não trouxe saldo final; a conferência de saldo fica para o próximo extrato que trouxer.
      </p>
    )
  }
  if (c.tipo === "primeiro") {
    return (
      <MostraRecado recado={{ tom: "info", texto: `Primeiro extrato com saldo: ${moeda(c.saldo_banco)} em ${dataCompleta(c.data)}. Ele define o saldo de abertura da conta, e os próximos extratos serão conferidos contra ele.` }} />
    )
  }
  const cards: [string, string, string, string, Tom][] = [
    ["banco", "Saldo do banco", moeda(c.saldo_banco), `em ${dataCompleta(c.data)}`, "neutro"],
    ["app", "Saldo do app após importar", moeda(c.saldo_app), "lançamentos + esta importação", "invest"],
    ["diferenca", "Diferença", moeda(c.diferenca), "banco − app", c.fecha ? "positivo" : "negativo"],
  ]
  const recado = c.fecha
    ? { tom: "positivo" as Tom, texto: "O saldo do app fecha com o do banco." }
    : { tom: "alerta" as Tom, texto: `Diferença de ${moeda(c.diferenca)}: falta ou sobra lançamento até ${dataCompleta(c.data)}. Causas comuns: lançamento manual pago que não aconteceu no banco, ou extrato de um período anterior ainda não importado.` }
  return (
    <div className="space-y-2" data-testid="cnpj-conferencia">
      <div className="grid gap-3 sm:grid-cols-3">
        {cards.map(([id, titulo, valor, detalhe, tom]) => (
          <KpiCard key={id} id={`cnpj-conf-${id}`} titulo={titulo} valor={valor} detalhe={detalhe} tom={tom} />
        ))}
      </div>
      <MostraRecado recado={recado} />
    </div>
  )
}

function Conciliacao({ conc, desmarcados, alternar }: {
  conc: Conciliada | null; desmarcados: number[]; alternar: (indice: number) => void
}) {
  if (!conc) return <p role="status" className="text-sm" style={estiloSuave}>Conferindo os pares e o saldo…</p>
  if (conc.erro) return <MostraRecado recado={{ tom: "negativo", texto: conc.erro }} />
  const r = conc.resultado
  if (!r) return null
  return (
    <div className="space-y-3" data-testid="cnpj-conciliacao">
      {!r.ok && (
        <MostraRecado recado={{ tom: "alerta", texto: "Não foi possível procurar os pares com os lançamentos feitos à mão agora; a importação grava os movimentos como novos." }} />
      )}
      {r.vinculos.length > 0 && (
        <fieldset className="space-y-1">
          <legend className="text-sm">
            <strong>🔗 Já lançados à mão.</strong> Marcado: o movimento concilia com o lançamento existente (o
            previsto recebe a baixa) em vez de criar outro.
          </legend>
          {r.vinculos.map((v) => (
            <label key={v.indice} className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1" checked={!desmarcados.includes(v.indice)}
                     onChange={() => alternar(v.indice)} />
              <span>
                {dataCompleta(v.data_movimento)} · {v.descricao_movimento} · {moeda(v.valor_movimento)}
                {"  ↔  "}{v.previsto ? "previsto, vence" : "lançado"} {dataCompleta(v.data)} · {v.descricao}
                {v.forca && ` (${v.forca})`}
              </span>
            </label>
          ))}
        </fieldset>
      )}
      <h4 className="font-semibold">Conferência de saldo</h4>
      <Conferencia c={r.conferencia} />
    </div>
  )
}

function Fluxo({ tela, acao }: { tela: CnpjTela; acao: Acao }) {
  const [campoArquivo, setCampoArquivo] = useState(0)
  const [arquivo, setArquivo] = useState<ArquivoLido | null>(null)
  const [previa, setPrevia] = useState<PreviaCnpj | null>(null)
  const [categorias, setCategorias] = useState<Record<number, string>>({})
  const [desmarcados, setDesmarcados] = useState<number[]>([])
  // Sobe a cada arquivo lido e quando a importação é recusada: a conciliação é refeita.
  const [rodada, setRodada] = useState(0)
  const [conc, setConc] = useState<Conciliada | null>(null)
  const [erro, setErro] = useState<string | null>(null)
  const [lendo, setLendo] = useState(false)
  const pedido = useRef(0)
  const pedidoConc = useRef(0)

  const limpar = () => {
    setArquivo(null)
    setPrevia(null)
    setCategorias({})
    setDesmarcados([])
    setConc(null)
  }

  /** Lê o arquivo e a prévia; só a resposta do último pedido vale. */
  const escolher = async (f: File | undefined) => {
    const n = ++pedido.current
    limpar()
    setErro(null)
    if (!f) return
    if (f.size > tela.tamanho_maximo) {
      setErro(`O arquivo passa do limite de ${emMb(tela.tamanho_maximo)}.`)
      return
    }
    setLendo(true)
    try {
      const lido = await lerArquivo(f)
      if (n !== pedido.current) return
      const p = await previaCnpj(lido)
      if (n !== pedido.current) return
      setArquivo(lido)
      setPrevia(p)
      setCategorias(Object.fromEntries(p.linhas.map((l) => [l.indice, l.categoria])))
      setRodada((k) => k + 1)
    } catch (e) {
      if (n !== pedido.current) return
      setErro(mensagem(e))
    } finally {
      if (n === pedido.current) setLendo(false)
    }
  }

  const mudar = (indice: number, categoria: string) =>
    setCategorias((atual) => ({ ...atual, [indice]: categoria }))

  const alternar = (indice: number) =>
    setDesmarcados((atual) => (atual.includes(indice) ? atual.filter((x) => x !== indice) : [...atual, indice]))

  // Só há o que conciliar se a prévia trouxe movimento novo ou saldo para gravar.
  const temOQueGravar = !!previa && previa.movimentos > 0 && (previa.linhas.length > 0 || previa.tem_saldo)
  // A chave junta o que muda a conciliação; a categoria não muda pares nem saldo.
  const chave = arquivo && temOQueGravar ? JSON.stringify({ desmarcar: [...desmarcados].sort((a, b) => a - b), rodada }) : null

  useEffect(() => {
    if (!chave || !arquivo) return
    const n = ++pedidoConc.current
    const espera = setTimeout(() => {
      const { desmarcar } = JSON.parse(chave) as { desmarcar: number[] }
      conciliarCnpj(arquivo, desmarcar).then(
        (resultado) => { if (n === pedidoConc.current) setConc({ chave, resultado, erro: null }) },
        (e: unknown) => { if (n === pedidoConc.current) setConc({ chave, resultado: null, erro: mensagem(e) }) },
      )
    }, ESPERA_MS)
    return () => clearTimeout(espera)
  }, [chave, arquivo])

  // Só vale a conciliação que está na tela: a importação manda os pares que ela mostrou.
  const concAtual = conc && conc.chave === chave ? conc : null
  const ocupado = acao.rodando !== null
  const podeImportar = !!arquivo && !!previa?.pode_importar && !tela.mock && !!concAtual?.resultado && !ocupado
  const soSaldo = !!previa && previa.linhas.length === 0 && previa.tem_saldo
  const pendentes = previa ? previa.linhas.filter((l) => (categorias[l.indice] ?? l.categoria) === SEM_CATEGORIA).length : 0

  const importar = () => {
    if (!arquivo || !previa || !concAtual?.resultado) return
    const r = concAtual.resultado
    const vincular = r.ok ? r.vinculos.filter((v) => v.marcado).map((v) => v.indice) : []
    const assinatura = r.ok ? r.assinatura : null
    const escolhas = previa.linhas.map((l) => ({ indice: l.indice, categoria: categorias[l.indice] ?? l.categoria }))
    void acao.rodar("importar", async () => {
      let resposta
      try {
        resposta = await importarCnpj(arquivo, escolhas, vincular, assinatura)
      } catch (e) {
        // Recusada (pares mudaram, banco fora): a conciliação é refeita antes de tentar de novo.
        setRodada((k) => k + 1)
        throw e
      }
      if (resposta.ok) {
        // Importado: o arquivo sai da tela, para não ser importado de novo por engano.
        limpar()
        setCampoArquivo((k) => k + 1)
      }
      return { tom: resposta.ok ? "positivo" : "negativo", mensagem: resposta.mensagem }
    })
  }

  return (
    <div className="space-y-3">
      {tela.mock && tela.aviso_mock && <MostraRecado recado={{ tom: "alerta", texto: tela.aviso_mock }} />}
      <div>
        <label className="block text-sm">
          <span className="mb-1 block font-medium">
            Extrato da conta da empresa ({tela.extensoes.map((e) => e.toUpperCase()).join(", ")})
          </span>
          <input key={campoArquivo} type="file" accept={tela.extensoes.map((e) => `.${e}`).join(",")}
                 className={classeArquivo} onChange={(e) => void escolher(e.target.files?.[0])} />
        </label>
        <p className="mt-1 text-xs" style={estiloSuave}>No Cora: Extrato › Exportar › OFX.</p>
      </div>
      <MostraSaida saida={acao.saida} />
      {erro && <MostraRecado recado={{ tom: "negativo", texto: erro }} />}
      {!arquivo && !erro && !lendo && (
        <p className="text-sm" style={estiloSuave}>Selecione o arquivo para ver a prévia antes de gravar.</p>
      )}
      {lendo && <p role="status" className="text-sm" style={estiloSuave}>Lendo o extrato…</p>}
      {arquivo && previa && (
        <div className="space-y-3" data-testid="cnpj-previa">
          {previa.avisos.map((a, i) => <MostraRecado key={i} recado={{ tom: "alerta", texto: a }} />)}
          {previa.movimentos > 0 && (
            <p className="text-sm" style={estiloSuave}>
              {previa.formato} · {previa.banco ?? "banco não informado"} · conta {previa.conta ?? "-"} ·{" "}
              {previa.movimentos} movimento(s) de {dataCompleta(previa.periodo_inicio)} a{" "}
              {dataCompleta(previa.periodo_fim)}
            </p>
          )}
          {previa.ja_importados > 0 && (
            <MostraRecado recado={{ tom: "info", texto: `${previa.ja_importados} movimento(s) deste arquivo já foram importados e serão ignorados.` }} />
          )}
          {previa.movimentos > 0 && previa.linhas.length === 0 && (
            <MostraRecado recado={{ tom: "positivo", texto: "Nenhum movimento novo neste arquivo." }} />
          )}
          {previa.linhas.length > 0 && (
            <>
              <h4 className="font-semibold">Categorias</h4>
              <p className="text-xs" style={estiloSuave}>
                Sugeridas pelas regras e pelo que você já classificou antes. A categoria que você escolher para uma
                contraparte vira regra para os próximos extratos.
              </p>
              <Tabela p={previa} categorias={categorias} mudar={mudar} />
            </>
          )}
          {temOQueGravar && (
            <>
              <Conciliacao conc={concAtual} desmarcados={desmarcados} alternar={alternar} />
              {pendentes > 0 && (
                <p className="text-xs" style={estiloSuave}>
                  {pendentes} movimento(s) sem categoria entram no caixa, mas ficam fora da DRE até você classificar
                  (Controle CNPJ › Lançamentos).
                </p>
              )}
              <button type="button" className={`${classeBotao} w-full`} style={estiloPrimario}
                      disabled={!podeImportar} onClick={importar}>
                {soSaldo ? "Gravar o saldo do extrato" : "Importar extrato"}
              </button>
              {acao.rodando === "importar" && (
                <p role="status" className="text-sm" style={estiloSuave}>Gravando…</p>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}

export function ExtratoCnpj() {
  const [versao, setVersao] = useState(0)
  const acao = useAcao(() => setVersao((v) => v + 1))
  return (
    <Bloco indice="01 · OFX · Controle CNPJ" titulo="Extrato da empresa"
           descricao="Confira a prévia, a categoria de cada movimento e o saldo antes de gravar.">
      <Releitura buscar={buscarCnpj} versao={versao}>{(tela) => <Fluxo tela={tela} acao={acao} />}</Releitura>
    </Bloco>
  )
}
