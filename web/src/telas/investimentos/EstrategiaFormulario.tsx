import { type FormEvent, useId, useState } from "react"
import { classeBotao, classeCampo, estiloCampo, estiloPrimario, estiloSuave } from "@/telas/configuracoes/estilos"
import type { CampoEstrategia, RascunhoEstrategia, ValorCampo } from "./estrategiaApi"

// "📝 Revisar respostas": um campo por pergunta da estratégia, nos mesmos grupos e rótulos do Streamlit. O
// formulário manda tudo o que está na tela; quem decide o que mudou, valida e grava é a API (as mesmas
// core.estrategia.apresentacao.diferencas e politica.aplicar do Streamlit).

const NAO_INFORMADO = "Não informado"

type Rascunho = Record<string, ValorCampo>

function rotuloDe(c: CampoEstrategia) {
  return c.rotulo + (c.obrigatorio ? " *" : "")
}

function numeroOuNulo(texto: string): number | null {
  if (texto.trim() === "") return null
  const n = Number(texto)
  return Number.isFinite(n) ? n : null
}

function Campo({ campo, valor, mudar, maxTexto, classes, desabilitado }: {
  campo: CampoEstrategia
  valor: ValorCampo
  mudar: (v: ValorCampo) => void
  maxTexto: number
  classes: { chave: string; nome: string }[]
  desabilitado: boolean
}) {
  const id = useId()
  const rotulo = rotuloDe(campo)

  if (campo.tipo === "escolha") {
    return (
      <label htmlFor={id} className="flex flex-col gap-1 text-sm">
        {rotulo}
        <select id={id} className={classeCampo} style={estiloCampo} disabled={desabilitado}
                value={typeof valor === "string" ? valor : ""}
                onChange={(e) => mudar(e.target.value === "" ? null : e.target.value)}>
          <option value="">{NAO_INFORMADO}</option>
          {campo.opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
        </select>
      </label>
    )
  }

  if (campo.tipo === "bool") {
    const atual = valor === true ? "sim" : valor === false ? "nao" : ""
    return (
      <label htmlFor={id} className="flex flex-col gap-1 text-sm">
        {rotulo}
        <select id={id} className={classeCampo} style={estiloCampo} disabled={desabilitado} value={atual}
                onChange={(e) => mudar(e.target.value === "" ? null : e.target.value === "sim")}>
          <option value="">{NAO_INFORMADO}</option>
          <option value="sim">Sim</option>
          <option value="nao">Não</option>
        </select>
      </label>
    )
  }

  if (campo.tipo === "multi") {
    const marcados = Array.isArray(valor) ? valor : []
    return (
      <fieldset className="text-sm">
        <legend>{rotulo}</legend>
        <div className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
          {campo.opcoes.map((o) => (
            <label key={o.valor} className="flex items-center gap-1.5">
              <input type="checkbox" disabled={desabilitado} checked={marcados.includes(o.valor)}
                     onChange={(e) => mudar(e.target.checked
                       ? [...marcados, o.valor]
                       : marcados.filter((m) => m !== o.valor))} />
              {o.rotulo}
            </label>
          ))}
        </div>
      </fieldset>
    )
  }

  if (campo.tipo === "numero") {
    return (
      <label htmlFor={id} className="flex flex-col gap-1 text-sm">
        {campo.unidade ? `${rotulo} (${campo.unidade})` : rotulo}
        <input id={id} type="number" className={classeCampo} style={estiloCampo} disabled={desabilitado}
               min={campo.minimo ?? undefined} max={campo.maximo ?? undefined} step="any"
               placeholder={NAO_INFORMADO} value={typeof valor === "number" ? valor : ""}
               onChange={(e) => mudar(numeroOuNulo(e.target.value))} />
      </label>
    )
  }

  if (campo.tipo === "texto") {
    return (
      <label htmlFor={id} className="flex flex-col gap-1 text-sm">
        {rotulo}
        <input id={id} type="text" className={classeCampo} style={estiloCampo} disabled={desabilitado}
               maxLength={maxTexto} value={typeof valor === "string" ? valor : ""}
               onChange={(e) => mudar(e.target.value)} />
      </label>
    )
  }

  // alocacao / limites: um número por classe, vazio = não informado
  const porClasse = valor && typeof valor === "object" && !Array.isArray(valor) ? valor : {}
  return (
    <fieldset className="text-sm">
      <legend style={estiloSuave}>
        {rotulo + (campo.tipo === "alocacao"
          ? " — as quatro classes precisam somar 100%"
          : " — só as classes que têm limite")}
      </legend>
      <div className="mt-1 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {classes.map((c) => (
          <label key={c.chave} className="flex flex-col gap-1">
            {`${c.nome} (%)`}
            <input type="number" className={classeCampo} style={estiloCampo} disabled={desabilitado}
                   min={0} max={100} step="any" placeholder="—"
                   value={typeof porClasse[c.chave] === "number" ? (porClasse[c.chave] as number) : ""}
                   onChange={(e) => mudar({ ...porClasse, [c.chave]: numeroOuNulo(e.target.value) })} />
          </label>
        ))}
      </div>
    </fieldset>
  )
}

export function EstrategiaFormulario({ rascunho, ocupado, salvar }: {
  rascunho: RascunhoEstrategia
  ocupado: boolean
  salvar: (valores: Rascunho) => void
}) {
  const [valores, setValores] = useState<Rascunho>(
    () => Object.fromEntries(rascunho.campos.map((c) => [c.chave, c.valor])),
  )

  function enviar(ev: FormEvent) {
    ev.preventDefault()
    salvar(valores)
  }

  const grupos: { nome: string; campos: CampoEstrategia[] }[] = []
  for (const c of rascunho.campos) {
    const ultimo = grupos[grupos.length - 1]
    if (ultimo && ultimo.nome === c.grupo) ultimo.campos.push(c)
    else grupos.push({ nome: c.grupo, campos: [c] })
  }

  return (
    <form onSubmit={enviar} aria-label="Revisar respostas" className="space-y-4">
      {grupos.map((g) => (
        <div key={g.nome} className="space-y-3">
          <p className="text-sm font-semibold">{g.nome}</p>
          {g.campos.map((c) => (
            <Campo key={c.chave} campo={c} valor={valores[c.chave] ?? null} maxTexto={rascunho.max_texto}
                   classes={rascunho.classes} desabilitado={ocupado}
                   mudar={(v) => setValores((atual) => ({ ...atual, [c.chave]: v }))} />
          ))}
        </div>
      ))}
      <button type="submit" className={classeBotao} style={estiloPrimario} disabled={ocupado}>
        💾 Salvar respostas
      </button>
    </form>
  )
}
