import { fireEvent, render, screen, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const { buscar, postar } = vi.hoisted(() => ({ buscar: vi.fn(), postar: vi.fn() }))
vi.mock("@/lib/api", () => ({ buscarJson: buscar, postarJson: postar }))

import { reaisDoCampo } from "./api"
import { ImoveisDividas } from "./ImoveisDividas"
import type { ImoveisDividas as Dados, Imovel, Numero } from "./tipos"

const numero = (rotulo: string, baixo: number | null, alto: number | null = null, troca: Partial<Numero> = {}): Numero => ({
  rotulo, baixo, alto, tom: "texto", desatualizado: false, falta: null, nota: null, aviso: null,
  selo: { rotulo: "Estimativa · calculado das parcelas · 10/04/2030", tom: "info" }, ...troca,
})
const imovel: Imovel = {
  id: "i1", nome: "Lote Exemplo", tipo: "Terreno", area_m2: 300, tem_divida: true,
  liquido: { ...numero("Líquido estimado", 7_000, 16_500, { aviso: "Não desconta corretagem nem imposto." }),
             detalhes: [numero("Taxa de venda", 3_000, 3_500)] },
  precos: [
    { preco: 60_000, largura: 85.71, partes: [
      { chave: "divida", rotulo: "Dívida", valor: 50_000, pct: 83.33 },
      { chave: "taxa", rotulo: "Taxa de venda", valor: 3_000, pct: 5 },
      { chave: "liquido", rotulo: "Sobra", valor: 7_000, pct: 11.67 },
    ] },
    { preco: 70_000, largura: 100, partes: [
      { chave: "divida", rotulo: "Dívida", valor: 50_000, pct: 71.43 },
      { chave: "taxa", rotulo: "Taxa de venda", valor: 3_500, pct: 5 },
      { chave: "liquido", rotulo: "Sobra", valor: 16_500, pct: 23.57 },
    ] },
  ],
  valor: { ...numero("Valor de mercado", 60_000, 70_000), detalhes: [] },
  saldo: { ...numero("Saldo devedor", 50_000), detalhes: [numero("Com desconto para quitar", 47_500)] },
  quitacao: {
    ...numero("Falta para quitar", 14), quitada: false, fim: "2031-06-01", pagas: 86, total: 100,
    caminho: [{ mes: "2030-04-01", hoje: 50_000, juros: 50_000 }, { mes: "2030-05-01", hoje: 46_000, juros: 46_230 },
              { mes: "2030-12-01", hoje: 21_000, juros: 21_860 }, { mes: "2031-06-01", hoje: 0, juros: 0 }],
    aviso_caminho: "Cálculo sem a correção futura pelo IPCA, que também aumenta a parcela.",
  },
  anuncios: {
    aviso: "Preço pedido no anúncio não é preço de venda.",
    faixas: [{ rotulo: "No mesmo condomínio", proprio: true, baixo: 200, alto: 200, estimado: false },
             { rotulo: "Em condomínios parecidos", proprio: false, baixo: 250, alto: 300, estimado: true }],
    itens: [
      { chave: "proprio:1", nome: "Lote Exemplo", proprio: true, preco: 60_000, area_m2: 300, preco_m2: 200, largura: 66.67,
        parcelado: null, estimado: false, fonte: "site de exemplo", url: "https://anuncios.example/1", visto_em: "2030-04-15", data_da_fonte: null,
        desatualizado: false, observacao: null },
      { chave: "similar:2", nome: "Condomínio Modelo", proprio: false, preco: 50_000, area_m2: null, preco_m2: null, largura: null,
        parcelado: true, estimado: true, fonte: "outro site", url: null, visto_em: "2029-10-01", data_da_fonte: "2029-09-30",
        desatualizado: true, observacao: "esquina" },
    ],
  },
  custo: { ...numero("Custo mensal de 04/2030", 1_250), detalhes: [] },
  destino: [{ chave: "patrimonio", rotulo: "Virou patrimônio", valor: 490, pct: 39.2 }, { chave: "custo", rotulo: "Foi custo", valor: 760, pct: 60.8 }],
  pagos: {
    series: [{ chave: "parcela", nome: "Parcela" }, { chave: "condominio", nome: "Condomínio" }],
    meses: [{ mes: "2030-03-01", parcela: 940, condominio: null }, { mes: "2030-04-01", parcela: 950, condominio: 300 }],
    sem_registro: ["Condomínio: 03/2030"],
  },
  saldos: [{ em: "2029-12-10", valor: 54_000 }, { em: "2030-04-10", valor: 50_000 }],
  por_ano: [{ ano: 2029, pagas: 12, restantes: 0 }, { ano: 2030, pagas: 4, restantes: 8 }],
  ja_pago: { parcelas: 80, valor: 75_000 },
  custo_partes: [{ chave: "parcela", nome: "Parcela", valor: 950 }, { chave: "condominio", nome: "Condomínio", valor: 300 }],
  sugestoes: [{ lancamento_id: "p1", papel: "parcela", rotulo: "Parcela", data: "2030-04-10", descricao: "Boleto", valor: 950 }],
}
const dados = (troca: Partial<Dados> = {}, i: Partial<Imovel> = {}): Dados => ({
  aviso: "Aviso fixo.", avisos: [], imoveis: [{ ...imovel, ...i }], gravacao_desligada: null,
  pagamentos: [{ id: "p2", data: "2030-04-11", descricao: "Outro", valor: 990 }],
  fontes: [{ valor: "corretor", rotulo: "corretor" }],
  papeis: [{ valor: "parcela", rotulo: "Parcela" }, { valor: "condominio", rotulo: "Condomínio" }], ...troca,
})
const ok = { ok: true, mensagem: "Gravado.", pode_aceitar: false }
const ROTA = "/api/configuracoes/imoveis-dividas"
const texto = (el: HTMLElement) => el.textContent?.replace(/\u00a0/g, " ")
/** Leituras da aba, sem contar a busca do chat. */
const leituras = () => buscar.mock.calls.filter(([url]) => !String(url).startsWith("/api/chat/")).length
/** Os três formulários ficam abertos: cada teste olha só o seu. */
const formulario = async (nome: string) => {
  render(<ImoveisDividas />)
  return within(await screen.findByRole("group", { name: nome }))
}
const secao = (nome: string | RegExp) => screen.getByRole("region", { name: nome })

describe("ImoveisDividas", () => {
  beforeEach(() => {
    buscar.mockReset().mockResolvedValue(dados())
    postar.mockReset().mockResolvedValue(ok)
  })

  it("mostra faixas, selo e avisos que vêm da API", async () => {
    render(<ImoveisDividas />)
    expect(await screen.findByText("Aviso fixo.")).toBeInTheDocument()
    expect(texto(screen.getByRole("group", { name: "Líquido estimado" })))
      .toMatch(/Sobra, se vender hojeR\$ 7\.000 a R\$ 16\.500Estimativa.*Valor exato: R\$ 7\.000,00 a R\$ 16\.500,00.*Não desconta corretagem/)
    expect(texto(screen.getByRole("group", { name: "Saldo devedor" })))
      .toMatch(/R\$ 50\.000R\$ 47\.500 com desconto para quitar.*Valor exato: R\$ 50\.000,00Estimativa · calculado das parcelas · 10\/04\/2030.*R\$ 47\.500,00/)
  })

  it("mostra tipo, área e a divisão do valor que veio da API", async () => {
    render(<ImoveisDividas />)
    expect(await screen.findByText("Terreno · 300 m²")).toBeInTheDocument()
    const linhas = within(within(secao("Se vender hoje")).getByRole("table")).getAllByRole("row")
    expect(linhas.map(texto)).toEqual([
      "ContaNo valor mais baixoNo valor mais alto", "Preço de vendaR$ 60.000,00R$ 70.000,00", "DívidaR$ 50.000,00R$ 50.000,00",
      "Taxa de vendaR$ 3.000,00R$ 3.500,00", "SobraR$ 7.000,00R$ 16.500,00",
    ])
  })

  it("se vender hoje, põe mercado, dívida e sobra na mesma régua", async () => {
    render(<ImoveisDividas />)
    await screen.findByText("Aviso fixo.")
    const barras = within(secao("Se vender hoje")).getAllByRole("listitem")
    expect(barras.map(texto)).toEqual([
      "Mercado, mínimoR$ 60.000", "Mercado, máximoR$ 70.000", "Saldo cheioR$ 50.000", "Saldo com descontoR$ 47.500",
      "Sobra, mínimoR$ 7.000", "Sobra, máximoR$ 16.500",
    ])
    const largura = (li: HTMLElement) => parseFloat((li.querySelector("[aria-hidden] > span") as HTMLElement).style.width)
    expect(largura(barras[1])).toBe(100)
    expect(largura(barras[4])).toBeCloseTo(10)
  })

  it("sobra negativa aparece negativa e na cor de alerta", async () => {
    buscar.mockResolvedValue(dados({}, { liquido: { ...imovel.liquido, baixo: -4_000, alto: 5_000 } }))
    render(<ImoveisDividas />)
    await screen.findByText("Aviso fixo.")
    const barra = within(secao("Se vender hoje")).getByText("Sobra, mínimo").closest("li")!
    expect(texto(barra)).toMatch(/-R\$ 4\.000|R\$ -4\.000/)
    expect((barra.querySelector("[aria-hidden] > span") as HTMLElement).style.background).toBe("var(--cor-negativo)")
  })

  it("compara o que já foi pago com a dívida, sem fingir que a soma é completa", async () => {
    render(<ImoveisDividas />)
    expect(await screen.findByRole("img", { name: /^Para onde vai o dinheiro: Parcelas pagas, .*75\.000,00; Saldo devedor, .*50\.000,00$/ })).toBeInTheDocument()
    expect(texto(secao("Para onde vai o dinheiro"))).toMatch(/Soma de 80 das 86 parcelas pagas.*A entrada não está registrada/)
  })

  it("abre o custo do mês por tipo, com o total", async () => {
    render(<ImoveisDividas />)
    await screen.findByText("Aviso fixo.")
    expect(texto(secao("Custo mensal de 04/2030"))).toMatch(/ParcelaR\$ 950,00CondomínioR\$ 300,00Total no mêsR\$ 1\.250,00.*virou patrimônio R\$ 490,00; foi custo R\$ 760,00/)
  })

  it("rosca sem IPTU nem manutenção não chama a soma de total e diz o que falta", async () => {
    buscar.mockResolvedValue(dados({}, { custo: { ...numero("Custo mensal de 04/2030", 1_250, null, { falta: "Não inclui: IPTU do mês, manutenção do mês." }), detalhes: [] } }))
    render(<ImoveisDividas />)
    const rosca = texto(await screen.findByRole("region", { name: "Custo mensal de 04/2030" }))
    expect(rosca).toMatch(/Soma do registradoR\$ 1\.250,00.*Não inclui: IPTU do mês, manutenção do mês\./)
    expect(rosca).not.toContain("Total no mês")
  })

  it("custo sem condomínio não vira rosca", async () => {
    buscar.mockResolvedValue(dados({}, { custo: { ...numero("Custo mensal de 04/2030", null, null, { falta: "Falta: condomínio." }), detalhes: [] } }))
    render(<ImoveisDividas />)
    expect(texto(await screen.findByRole("group", { name: "Custo mensal de 04/2030" }))).toMatch(/faltandoFalta: condomínio\./)
    expect(screen.queryByRole("region", { name: "Custo mensal de 04/2030" })).not.toBeInTheDocument()
  })

  it("conta as parcelas de cada ano", async () => {
    render(<ImoveisDividas />)
    await screen.findByText("Aviso fixo.")
    expect(texto(secao("Parcelas por ano"))).toMatch(/16 pagas · 8 restantes · termina em 06\/2031.*2029120203048/)
  })

  it("sem área nem divisão, não inventa nenhuma das duas", async () => {
    buscar.mockResolvedValue(dados({}, {
      area_m2: null, precos: [], anuncios: null, quitacao: null, destino: [], pagos: { series: [], meses: [], sem_registro: [] },
      saldos: [], por_ano: [], ja_pago: null, custo_partes: [], liquido: { ...numero("Líquido estimado", null, null, { falta: "Falta: saldo." }), detalhes: [] },
    }))
    render(<ImoveisDividas />)
    expect(await screen.findByText("Terreno")).toBeInTheDocument()
    expect(screen.queryByRole("img")).not.toBeInTheDocument()
    expect(screen.queryByText("Saldo devedor no tempo")).not.toBeInTheDocument()
    expect(screen.queryByText(/Lotes parecidos à venda/)).not.toBeInTheDocument()
    expect(screen.queryByRole("group", { name: "Falta para quitar" })).not.toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Valor de mercado" })).toBeInTheDocument()
  })

  it("dado ausente é 'faltando', e dado velho é 'desatualizado'", async () => {
    buscar.mockResolvedValue(dados({}, {
      liquido: { ...imovel.liquido, detalhes: [numero("Taxa de venda", null, null, { falta: "Falta: valor de mercado." })] },
      saldo: { ...numero("Saldo devedor", 50_000, null, { desatualizado: true }), detalhes: [] },
    }))
    render(<ImoveisDividas />)
    const taxa = await screen.findByRole("group", { name: "Taxa de venda" })
    expect(within(taxa).getByText("faltando")).toBeInTheDocument()
    expect(texto(taxa)).not.toContain("R$")
    expect(within(screen.getByRole("group", { name: "Saldo devedor" })).getByText("desatualizado")).toBeInTheDocument()
  })

  it("diz quanto tempo falta, em que mês acaba e quanto já foi pago", async () => {
    render(<ImoveisDividas />)
    expect(texto(await screen.findByRole("group", { name: "Falta para quitar" })))
      .toMatch(/1 ano e 2 meses.*14 parcelas · última em 06\/2031/)
    expect(screen.getByRole("progressbar", { name: "Parcelas pagas" })).toHaveAttribute("aria-valuetext", "86 de 100 parcelas pagas")
    expect(screen.getByRole("img", { name: /mês a mês, do primeiro registro até a quitação/ })).toBeInTheDocument()
    expect(screen.getByText(/sem a correção futura pelo IPCA/)).toBeInTheDocument()
    // A tabela pula os meses do meio e mostra o começo, dezembro e o fim.
    const linhas = within(within(secao("Saldo devedor no tempo")).getByRole("table")).getAllByRole("row").slice(1)
    expect(linhas.map((l) => l.firstElementChild?.textContent)).toEqual(["04/2030", "12/2030", "06/2031"])
  })

  it.each([[1, "1 mês"], [12, "1 ano"], [24, "2 anos"], [57, "4 anos e 9 meses"]])("%i parcelas são %s", async (n, esperado) => {
    buscar.mockResolvedValue(dados({}, { quitacao: { ...imovel.quitacao!, baixo: n } }))
    render(<ImoveisDividas />)
    expect(within(await screen.findByRole("group", { name: "Falta para quitar" })).getByText(esperado)).toBeInTheDocument()
  })

  it("dívida paga aparece como quitada, sem anel nem previsão", async () => {
    buscar.mockResolvedValue(dados({}, { quitacao: { ...imovel.quitacao!, baixo: 0, quitada: true, fim: null, caminho: [] }, saldos: [] }))
    render(<ImoveisDividas />)
    const grupo = await screen.findByRole("group", { name: "Falta para quitar" })
    expect(within(grupo).getByText("Quitada")).toBeInTheDocument()
    expect(texto(grupo)).not.toContain("última em")
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument()
    expect(screen.queryByText("Saldo devedor no tempo")).not.toBeInTheDocument()
  })

  it("sem os juros, o caminho fica com uma conta só", async () => {
    const caminho = imovel.quitacao!.caminho.map((p) => ({ ...p, juros: null }))
    buscar.mockResolvedValue(dados({}, { quitacao: { ...imovel.quitacao!, caminho } }))
    render(<ImoveisDividas />)
    await screen.findByText("Saldo devedor no tempo")
    expect(screen.queryByText("Só com os juros")).not.toBeInTheDocument()
  })

  it("mês sem pagamento é 'sem registro', nunca zero", async () => {
    render(<ImoveisDividas />)
    expect(await screen.findByText(/Condomínio: 03\/2030\./)).toBeInTheDocument()
    const linha = within(within(secao("Quanto você pagou por mês")).getByRole("table")).getByText("03/2030").closest("tr")!
    expect(texto(linha)).toBe("03/2030R$ 940,00sem registro")
  })

  it("compara os lotes à venda, com fonte, data e aviso", async () => {
    render(<ImoveisDividas />)
    const cartao = await screen.findByRole("region", { name: /Lotes parecidos à venda/ })
    expect(texto(cartao)).toMatch(/Em condomínios parecidos · inclui preço estimadoR\$ 250 a R\$ 300\/m².*não é preço de venda/)
    const [meu, outro] = within(cartao).getAllByRole("listitem")
    expect(texto(meu)).toMatch(/Lote Exemplo 300 m² · R\$ 60\.000R\$ 200\/m².*visto em 15\/04\/2030 · anúncio sem data/)
    expect(texto(meu)).not.toMatch(/estimado/)
    expect((meu.querySelector("[aria-hidden]") as HTMLElement).style.width).toBe("66.67%")
    expect(within(meu).getByRole("link")).toHaveAttribute("href", "https://anuncios.example/1")
    expect(texto(outro)).toMatch(/área não informada · R\$ 50\.000 parcelado \(preço estimado\)sem preço por m².*anúncio de 30\/09\/2029 · desatualizado · esquina/)
    expect(outro.querySelector("[aria-hidden]")).toBeNull()
    expect(within(outro).queryByRole("link")).not.toBeInTheDocument()
  })

  it("a taxa diz sobre o que foi calculada", async () => {
    buscar.mockResolvedValue(dados({}, {
      liquido: { ...imovel.liquido, detalhes: [numero("Taxa de venda", 2_500, null, { nota: "Calculada sobre o preço de compra." })] },
    }))
    render(<ImoveisDividas />)
    const taxa = await screen.findByRole("group", { name: "Taxa de venda" })
    expect(texto(taxa)).toMatch(/R\$ 2\.500,00.*Calculada sobre o preço de compra\./)
  })

  it("sem imóvel, a aba diz que não há nenhum em vez de ficar em branco", async () => {
    buscar.mockResolvedValue(dados({ imoveis: [] }))
    render(<ImoveisDividas />)
    expect(await screen.findByText("Nenhum imóvel cadastrado.")).toBeInTheDocument()
    expect(screen.queryByRole("article")).not.toBeInTheDocument()
  })

  it("falha de leitura mostra o erro e deixa tentar de novo", async () => {
    buscar.mockRejectedValueOnce(new Error("sem leitura"))
    render(<ImoveisDividas />)
    expect(await screen.findByText(/sem leitura/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole("button"))
    expect(await screen.findByRole("article")).toHaveTextContent("Lote Exemplo")
  })

  it("só grava a sugestão depois do clique, e recarrega", async () => {
    render(<ImoveisDividas />)
    const botao = await screen.findByRole("button", { name: "Confirmar Parcela de 10/04/2030" })
    expect(postar).not.toHaveBeenCalled()
    fireEvent.click(botao)
    expect(postar).toHaveBeenCalledWith(`${ROTA}/parcela`, { imovel_id: "i1", lancamento_id: "p1" })
    expect(await screen.findByText("Gravado.")).toBeInTheDocument()
    expect(leituras()).toBe(2)
  })

  it("parcela que não bate só grava depois de aceitar", async () => {
    postar.mockResolvedValueOnce({ ok: false, mensagem: "Conferir parcela.", pode_aceitar: true })
    const tela = await formulario("Pagamento do mês")
    fireEvent.change(tela.getByLabelText("Pagamento"), { target: { value: "p2" } })
    fireEvent.change(tela.getByLabelText("Tipo de gasto"), { target: { value: "parcela" } })
    fireEvent.click(tela.getByRole("button", { name: "Confirmar pagamento" }))
    expect(await tela.findByText("Conferir parcela.")).toBeInTheDocument()
    expect(leituras()).toBe(1)
    fireEvent.click(tela.getByRole("button", { name: /aceitar o valor pago/ }))
    expect(postar.mock.calls.map((c) => c[1].aceitar_diferenca)).toEqual([false, true])
    expect(await screen.findByText("Gravado.")).toBeInTheDocument()
  })

  it("condomínio vai para a rota de gasto", async () => {
    const tela = await formulario("Pagamento do mês")
    fireEvent.change(tela.getByLabelText("Pagamento"), { target: { value: "p2" } })
    fireEvent.change(tela.getByLabelText("Tipo de gasto"), { target: { value: "condominio" } })
    fireEvent.click(tela.getByRole("button", { name: "Confirmar pagamento" }))
    expect(postar).toHaveBeenCalledWith(`${ROTA}/gasto`, { imovel_id: "i1", lancamento_id: "p2", papel: "condominio" })
  })

  it("valor de mercado: recusa texto que não é dinheiro e grava a faixa", async () => {
    const tela = await formulario("Nova faixa de mercado")
    const baixo = tela.getByLabelText("Valor mais baixo (R$)")
    fireEvent.change(baixo, { target: { value: "60.00.0" } })
    fireEvent.change(tela.getByLabelText("Valor mais alto (R$)"), { target: { value: "70.000,50" } })
    fireEvent.change(tela.getByLabelText("Data"), { target: { value: "2030-04-10" } })
    fireEvent.change(tela.getByLabelText("Fonte"), { target: { value: "corretor" } })
    fireEvent.click(tela.getByRole("button", { name: "Gravar valor" }))
    expect(tela.getByRole("alert")).toHaveTextContent("Escreva os valores em reais")
    expect(postar).not.toHaveBeenCalled()
    fireEvent.change(baixo, { target: { value: "" } })
    fireEvent.change(baixo, { target: { value: "60.000" } })
    fireEvent.click(tela.getByRole("button", { name: "Gravar valor" }))
    expect(postar).toHaveBeenCalledWith(`${ROTA}/valor`,
      { imovel_id: "i1", em: "2030-04-10", baixo: 60_000, alto: 70_000.5, fonte: "corretor", nota: undefined })
  })

  it("saldo da construtora", async () => {
    const tela = await formulario("Novo saldo devedor")
    fireEvent.change(tela.getByLabelText("Saldo devedor (R$)"), { target: { value: "0" } })
    fireEvent.change(tela.getByLabelText("Data do saldo"), { target: { value: "2030-04-10" } })
    fireEvent.change(tela.getByLabelText("Parcelas restantes (opcional)"), { target: { value: "0" } })
    fireEvent.click(tela.getByLabelText(/A construtora informou/))
    fireEvent.click(tela.getByRole("button", { name: "Gravar saldo" }))
    expect(postar).toHaveBeenCalledWith(`${ROTA}/saldo`,
      expect.objectContaining({ saldo: 0, restantes: 0, da_construtora: true, em: "2030-04-10" }))
  })

  it("os formulários ficam à vista, e o de saldo só existe com dívida", async () => {
    buscar.mockResolvedValue(dados({}, { tem_divida: false }))
    render(<ImoveisDividas />)
    expect(await screen.findByRole("group", { name: "Pagamento do mês" })).toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Nova faixa de mercado" })).toBeInTheDocument()
    expect(screen.queryByRole("group", { name: "Novo saldo devedor" })).not.toBeInTheDocument()
  })

  it("com a gravação desligada, não oferece formulário", async () => {
    buscar.mockResolvedValue(dados({ gravacao_desligada: "Modo mock ativo." }))
    render(<ImoveisDividas />)
    expect(await screen.findByText("Modo mock ativo.")).toBeInTheDocument()
    expect(screen.queryByRole("button")).not.toBeInTheDocument()
  })
})

it("reaisDoCampo entende o ponto de milhar", () => {
  expect(["60.000", "60.000,5", "60000", "60000.50", "1.234.567,89"].map(reaisDoCampo))
    .toEqual([60_000, 60_000.5, 60_000, 60_000.5, 1_234_567.89])
  expect(["", "abc", "60.00.0", "-5", "1,234"].map(reaisDoCampo)).toEqual([null, null, null, null, null])
})

describe("conversa com IA", () => {
  const CHAT = "/api/chat/imoveis-dividas"
  const info = {
    titulo: "Converse", tem_posicoes: true, disponivel: true, mensagem_indisponivel: "", sugestoes: ["Quanto já paguei?"],
    placeholder: "Pergunte", espera: "Lendo…", lembradas: 0, aviso_memoria: null,
  }
  beforeEach(() => { buscar.mockReset(); postar.mockReset() })
  const porRota = (chat: () => Promise<unknown>, lista: Dados = dados()) =>
    buscar.mockImplementation((url: string) => (url === CHAT ? chat() : Promise.resolve(lista)))
  const responder = () => postar.mockImplementation((url: string) =>
    Promise.resolve(url === `${CHAT}/mensagem` ? { resposta: "Pagou R$ 950.", aviso_ancoragem: null, aviso_memoria: null, lembradas: 2 } : ok))

  it("pergunta pela rota dos imóveis e continua na tela depois de gravar", async () => {
    porRota(() => Promise.resolve(info))
    responder()
    render(<ImoveisDividas />)
    fireEvent.click(await screen.findByRole("button", { name: "Quanto já paguei?" }))
    expect(await screen.findByText("Pagou R$ 950.")).toBeInTheDocument()
    expect(postar).toHaveBeenCalledWith(`${CHAT}/mensagem`, { pergunta: "Quanto já paguei?" })
    fireEvent.click(screen.getByRole("button", { name: "Confirmar Parcela de 10/04/2030" }))
    expect(await screen.findByText("Gravado.")).toBeInTheDocument()
    expect(await screen.findByRole("group", { name: "Saldo devedor" })).toBeInTheDocument()
    expect(screen.getByText("Pagou R$ 950.")).toBeInTheDocument()
  })

  it("sem imóvel não busca o chat", async () => {
    porRota(() => Promise.resolve(info), dados({ imoveis: [] }))
    render(<ImoveisDividas />)
    expect(await screen.findByText("Nenhum imóvel cadastrado.")).toBeInTheDocument()
    expect(buscar).not.toHaveBeenCalledWith(CHAT)
  })

  it("chat fora do ar não esconde os imóveis", async () => {
    porRota(() => Promise.reject(new Error("Chat indisponível.")))
    render(<ImoveisDividas />)
    expect(await screen.findByText(/Chat indisponível\./)).toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Saldo devedor" })).toBeInTheDocument()
  })
})
