import { useState } from "react"
import { dataCompleta, moeda } from "@/lib/format"
import { classeBotao, estiloBotao, estiloPrimario } from "@/telas/configuracoes/estilos"
import { useGravacaoLancamento, type TravaGravacao } from "@/telas/controle_financeiro/useGravacaoLancamento"
import { RecadoDoEditor } from "@/telas/investimentos/EditoresComum"
import { gravarImovel, opcoesDePagamento, reaisDoCampo } from "./api"
import { Escolha, Formulario, Marca, Texto } from "./Campos"
import type { ImoveisDividas, Imovel, Sugestao } from "./tipos"

export interface PropsFormulario {
  imovel: Imovel
  dados: ImoveisDividas
  trava: TravaGravacao
  aoGravar: (mensagem: string) => void
}

const VALOR_INVALIDO = "Escreva os valores em reais, como 1.234,56."
const erro = (texto: string) => ({ tom: "erro" as const, texto })
const opcional = (texto: string) => (texto.trim() ? reaisDoCampo(texto) : undefined)

/** Pagamento que o app acha que é deste imóvel. Nada é gravado sem o clique. */
export function LinhaSugestao({ sugestao: s, imovel, trava, aoGravar }: Omit<PropsFormulario, "dados"> & { sugestao: Sugestao }) {
  const { ocupado, recado, rodar } = useGravacaoLancamento(aoGravar, trava)
  const ids = { imovel_id: imovel.id, lancamento_id: s.lancamento_id }
  const confirmar = () => rodar(() => s.papel === "parcela"
    ? gravarImovel("parcela", ids) : gravarImovel("gasto", { ...ids, papel: s.papel }))
  return (
    <li className="grid gap-2 rounded-md border p-3 text-sm" style={{ borderColor: "var(--borda)" }}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="min-w-0 break-words">
          <strong>{s.rotulo}?</strong> {dataCompleta(s.data)} · {moeda(s.valor)} · {s.descricao ?? "sem descrição"}
        </span>
        <button type="button" disabled={ocupado} className={classeBotao} style={estiloPrimario} onClick={confirmar}
                aria-label={`Confirmar ${s.rotulo} de ${dataCompleta(s.data)}`}>Confirmar</button>
      </div>
      <RecadoDoEditor recado={recado} />
    </li>
  )
}

export function FormularioPagamento({ imovel, dados, trava, aoGravar }: PropsFormulario) {
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar, trava)
  const [pagamento, setPagamento] = useState("")
  const [papel, setPapel] = useState("")
  const [vencimento, setVencimento] = useState("")
  const [atrasado, setAtrasado] = useState(false)
  const [multa, setMulta] = useState("")
  const [podeAceitar, setPodeAceitar] = useState(false)

  // Mudou o pedido, a oferta de aceitar o valor anterior deixa de valer.
  const mudar = <T,>(definir: (v: T) => void) => (v: T) => { definir(v); setPodeAceitar(false) }

  function enviar(aceitar: boolean) {
    const valorMulta = atrasado ? opcional(multa) : undefined
    if (valorMulta === null) return setRecado(erro(VALOR_INVALIDO))
    const ids = { imovel_id: imovel.id, lancamento_id: pagamento }
    void rodar(async () => {
      if (papel !== "parcela") return gravarImovel("gasto", { ...ids, papel })
      const r = await gravarImovel("parcela", {
        ...ids, atrasado, aceitar_diferenca: aceitar, vencimento: vencimento || undefined, multa: valorMulta,
      })
      setPodeAceitar(r.pode_aceitar)
      return r
    })
  }

  return (
    <Formulario ocupado={ocupado} recado={recado} botao="Confirmar pagamento" enviar={() => enviar(false)}
      extra={podeAceitar && (
        <button type="button" disabled={ocupado} className={classeBotao} style={estiloBotao} onClick={() => enviar(true)}>
          Conferi: aceitar o valor pago
        </button>
      )}>
      <Escolha rotulo="Pagamento" valor={pagamento} mudar={mudar(setPagamento)} obrigatorio vazio="Escolha"
               opcoes={opcoesDePagamento(dados.pagamentos)} />
      <Escolha rotulo="Tipo de gasto" valor={papel} mudar={mudar(setPapel)} obrigatorio vazio="Escolha"
               opcoes={dados.papeis.filter((p) => imovel.tem_divida || p.valor !== "parcela")} />
      {papel === "parcela" && (
        <>
          <Texto rotulo="Vencimento (se diferente do pagamento)" tipo="date" valor={vencimento} mudar={mudar(setVencimento)} />
          <Marca rotulo="Paguei com atraso" valor={atrasado} mudar={mudar(setAtrasado)} />
          {atrasado && <Texto rotulo="Multa e juros do atraso (R$)" dinheiro valor={multa} mudar={mudar(setMulta)} />}
        </>
      )}
    </Formulario>
  )
}

export function FormularioValor({ imovel, dados, trava, aoGravar }: PropsFormulario) {
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar, trava)
  const [baixo, setBaixo] = useState("")
  const [alto, setAlto] = useState("")
  const [em, setEm] = useState("")
  const [fonte, setFonte] = useState("")
  const [nota, setNota] = useState("")

  function enviar() {
    const [b, a] = [reaisDoCampo(baixo), reaisDoCampo(alto)]
    if (b === null || a === null) return setRecado(erro(VALOR_INVALIDO))
    void rodar(() => gravarImovel("valor", { imovel_id: imovel.id, em, baixo: b, alto: a, fonte, nota: nota || undefined }))
  }
  return (
    <Formulario ocupado={ocupado} recado={recado} botao="Gravar valor" enviar={enviar}>
      <Texto rotulo="Valor mais baixo (R$)" dinheiro obrigatorio valor={baixo} mudar={setBaixo} />
      <Texto rotulo="Valor mais alto (R$)" dinheiro obrigatorio valor={alto} mudar={setAlto} />
      <Texto rotulo="Data" tipo="date" obrigatorio valor={em} mudar={setEm} />
      <Escolha rotulo="Fonte" obrigatorio vazio="Escolha" valor={fonte} mudar={setFonte} opcoes={dados.fontes} />
      <Texto rotulo="Observação (opcional)" valor={nota} mudar={setNota} />
    </Formulario>
  )
}

export function FormularioSaldo({ imovel, dados, trava, aoGravar }: PropsFormulario) {
  const { ocupado, recado, setRecado, rodar } = useGravacaoLancamento(aoGravar, trava)
  const [saldo, setSaldo] = useState("")
  const [parcela, setParcela] = useState("")
  const [restantes, setRestantes] = useState("")
  const [em, setEm] = useState("")
  const [construtora, setConstrutora] = useState(false)
  const [pagamento, setPagamento] = useState("")
  const [nota, setNota] = useState("")

  function enviar() {
    const [s, p] = [reaisDoCampo(saldo), opcional(parcela)]
    if (s === null || p === null) return setRecado(erro(VALOR_INVALIDO))
    void rodar(() => gravarImovel("saldo", {
      imovel_id: imovel.id, em, saldo: s, parcela: p, restantes: restantes ? Number(restantes) : undefined,
      da_construtora: construtora, lancamento_id: pagamento || undefined, nota: nota || undefined,
    }))
  }
  return (
    <Formulario ocupado={ocupado} recado={recado} botao="Gravar saldo" enviar={enviar}>
      <Texto rotulo="Saldo devedor (R$)" dinheiro obrigatorio valor={saldo} mudar={setSaldo} />
      <Texto rotulo="Data do saldo" tipo="date" obrigatorio valor={em} mudar={setEm} />
      <Texto rotulo="Parcela sem desconto (R$, opcional)" dinheiro valor={parcela} mudar={setParcela} />
      <Texto rotulo="Parcelas restantes (opcional)" tipo="number" valor={restantes} mudar={setRestantes} />
      <Escolha rotulo="Pagamento da parcela (opcional)" vazio="Nenhum" valor={pagamento} mudar={setPagamento}
               opcoes={opcoesDePagamento(dados.pagamentos)} />
      <Texto rotulo="Observação (opcional)" valor={nota} mudar={setNota} />
      <Marca rotulo="A construtora informou este saldo por escrito" valor={construtora} mudar={setConstrutora} />
    </Formulario>
  )
}
