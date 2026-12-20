/** Estilos comuns das abas de Configurações que gravam. */
export const estiloSuave = { color: "var(--texto-suave)" }
export const classeBotao = "rounded-md border px-3 py-1.5 text-sm disabled:cursor-not-allowed disabled:opacity-50"
export const estiloBotao = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }
export const estiloPrimario = { borderColor: "var(--cor-info)", background: "var(--cor-info)", color: "#fff" }
/** Campo de arquivo: o botão do navegador ("Escolher arquivo") vira botão cheio,
 *  para não se confundir com texto. */
export const classeArquivo =
  "block text-sm cursor-pointer file:mr-3 file:cursor-pointer file:rounded-md file:border-0 " +
  "file:bg-[var(--cor-info)] file:px-4 file:py-2 file:text-sm file:font-semibold file:text-white " +
  "hover:file:opacity-90 disabled:cursor-not-allowed disabled:file:opacity-50"
export const classeCampo = "rounded-md border px-2 py-1.5 text-sm"
export const estiloCampo = { borderColor: "var(--borda)", background: "var(--cartao)", color: "var(--texto)" }
