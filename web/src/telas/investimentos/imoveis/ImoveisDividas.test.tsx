import { fireEvent, render, screen, within } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

const { buscar, postar } = vi.hoisted(() => ({ buscar: vi.fn(), postar: vi.fn() }))
vi.mock("@/lib/api", () => ({ buscarJson: buscar, postarJson: postar }))

import { ImoveisDividas } from "./ImoveisDividas"
import type { ImoveisDividas as Dados, Imovel, Numero } from "./tipos"

const numero = (rotulo: string, baixo: number | null, alto: number | null = null, troca: Partial<Numero> = {}): Numero => ({
  rotulo, baixo, alto, tom: "texto", desatualizado: false, falta: null, nota: null, aviso: null,
  selo: { rotulo: "Estimativa · calculado das parcelas · 10/04/2030", tom: "info" }, ...troca,
})
const imovel: Imovel = {
  id: "i1", nome: "Lote Exemplo", tipo: "Terreno", area_m2: 300, tem_divida: true,
  compra: { preco: 58_000, data: "2023-05-20" },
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
    sem_registro: ["Condomínio: 03/2030"], aviso: null,
  },
  saldos: [{ em: "2029-12-10", valor: 54_000 }, { em: "2030-04-10", valor: 50_000 }],
  por_ano: [{ ano: 2029, pagas: 12, restantes: 0 }, { ano: 2030, pagas: 4, restantes: 8 }],
  ja_pago: { parcelas: 80, valor: 75_000 },
  custo_partes: [{ chave: "parcela", nome: "Parcela", valor: 950 }, { chave: "condominio", nome: "Condomínio", valor: 300 }],
}
const dados = (troca: Partial<Dados> = {}, i: Partial<Imovel> = {}): Dados => ({
  aviso: "Aviso fixo.", avisos: [], imoveis: [{ ...imovel, ...i }], ...troca,
})
const texto = (el: HTMLElement) => el.textContent?.replace(/\u00a0/g, " ")
const secao = (nome: string | RegExp) => screen.getByRole("region", { name: nome })

describe("ImoveisDividas", () => {
  beforeEach(() => {
    buscar.mockReset().mockResolvedValue(dados())
    postar.mockReset()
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

  it.each([
    [{ preco: 58_000, data: "2023-05-20" }, "Comprado por R$ 58.000,00 em 20/05/2023"],
    [{ preco: 58_000, data: null }, "Comprado por R$ 58.000,00"],
    [{ preco: null, data: "2023-05-20" }, "Comprado em 20/05/2023"],
  ])("mostra o preço e a data da compra que existem", async (compra, esperado) => {
    buscar.mockResolvedValue(dados({}, { compra }))
    render(<ImoveisDividas />)
    expect(texto(await screen.findByText(/^Comprado/))).toBe(esperado)
  })

  it("sem dado da compra, não fala em compra", async () => {
    buscar.mockResolvedValue(dados({}, { compra: null }))
    render(<ImoveisDividas />)
    expect(await screen.findByRole("article")).not.toHaveTextContent("Comprado")
  })

  it("é só leitura: sem formulário nem pagamento a confirmar", async () => {
    render(<ImoveisDividas />)
    const bloco = within(await screen.findByRole("article"))
    expect(bloco.queryByText(/Registrar|Nova faixa de mercado|Novo saldo devedor|Pagamento do mês/)).not.toBeInTheDocument()
    for (const papel of ["textbox", "combobox", "checkbox"]) expect(bloco.queryByRole(papel)).not.toBeInTheDocument()
    expect(bloco.queryByRole("button", { name: /Confirmar|Gravar/ })).not.toBeInTheDocument()
    expect(postar).not.toHaveBeenCalled()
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

  it("diz quando a soma tem pagamento ligado sozinho pelo app", async () => {
    const aviso = "Inclui 1 pagamento que o app ligou sozinho, pelo valor ou pela descrição."
    buscar.mockResolvedValue(dados({}, { pagos: { ...imovel.pagos, aviso } }))
    render(<ImoveisDividas />)
    expect(await screen.findAllByText((t) => t.includes(aviso))).toHaveLength(2)
  })

  it("sem área nem divisão, não inventa nenhuma das duas", async () => {
    buscar.mockResolvedValue(dados({}, {
      area_m2: null, precos: [], anuncios: null, quitacao: null, destino: [], pagos: { series: [], meses: [], sem_registro: [], aviso: null },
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
  it("pergunta pela rota dos imóveis e mostra a resposta", async () => {
    porRota(() => Promise.resolve(info))
    postar.mockResolvedValue({ resposta: "Pagou R$ 950.", aviso_ancoragem: null, aviso_memoria: null, lembradas: 2 })
    render(<ImoveisDividas />)
    fireEvent.click(await screen.findByRole("button", { name: "Quanto já paguei?" }))
    expect(await screen.findByText("Pagou R$ 950.")).toBeInTheDocument()
    expect(postar).toHaveBeenCalledWith(`${CHAT}/mensagem`, { pergunta: "Quanto já paguei?" })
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
