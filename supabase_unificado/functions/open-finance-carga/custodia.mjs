// Regras puras da carga de investimentos: posição e proventos de uma corretora.
// Sem rede e sem banco, para rodar no Node dos testes.
import { dia, semRepetir } from "./nucleo.mjs";

// Number(null) e Number("") dão zero; aqui ausente é NaN.
const numero = (v) => v == null || v === "" ? NaN : Number(v);
const centavos = (v) => Math.round(Number(v) * 100);
const limpo = (s) => String(s ?? "").normalize("NFD").replace(/[\u0300-\u036f]/g, "")
  .toUpperCase().replace(/\s+/g, " ").trim();
const DIAS_DE_FOLGA = 5;

// O mesmo ticker-base de core.investimentos._base_ticker: o fracionário AAAA3F e
// AAAA3 são o mesmo papel, com dois cadastros. A Movimentação da B3 grava todo
// fundo no ticker genérico CFF, e o código dele só aparece no começo do nome. Um
// teste prende as duas regras.
const CODIGO_NA_CORRETORA = {
  "4606422UNA": "PIER11", "5082123CA1": "VINCI-IV", "50786035000176": "TREND-PE-XIX",
};
export function tickerBase(ticker, nome) {
  const t = String(ticker ?? "").trim().toUpperCase(), n = String(nome ?? "").trim().toUpperCase();
  const unico = Object.entries(CODIGO_NA_CORRETORA).find(([b3]) => t === b3 || n.startsWith(`${b3} - `))?.[1] ?? t;
  return unico.length > 4 && unico.endsWith("F") ? unico.slice(0, -1) : unico;
}

/**
 * {asset_id: [asset_ids do mesmo papel]}, só dos papéis com dois códigos no
 * cadastro. É a identidade com que a carteira junta as fotos
 * (core/mesmo_ativo.py::SQL_ASSET_ID_UNICO); o fracionário fica à parte lá também.
 */
export function registrosIguais(cadastro) {
  const grupos = new Map();
  for (const a of cadastro) {
    const t = String(a.ticker ?? "").trim().toUpperCase(), codigo = CODIGO_NA_CORRETORA[t] ?? t;
    if (codigo) grupos.set(codigo, [...(grupos.get(codigo) ?? []), a.id]);
  }
  return Object.fromEntries([...grupos.values()].filter((ids) => ids.length > 1)
    .flatMap((ids) => ids.map((id) => [id, ids])));
}

// ---------------------------------------------------------------- proventos

const TICKER = "([A-Z]{4}\\d{1,2}B?)";
// Os padrões do extrato em Excel (rico_extrato_conta.py) e mais dois: o JCP e o
// reembolso do aluguel, que vem com o ISIN no lugar do ticker.
const PADROES = [
  [new RegExp(`^RENDIMENTOS? DE CLIENTES ${TICKER} S/ ?([\\d.,]+)`), "reit_income"],
  [new RegExp(`^DIVIDENDOS? DE CLIENTES ${TICKER} S/ ?([\\d.,]+)`), "dividend"],
  [new RegExp(`^JUROS S/ ?CAPITAL DE CLIENTES ${TICKER} S/ ?([\\d.,]+)`), "jcp"],
  [new RegExp(`^RENDIMENTOS? FUNDO FECHADO BALCAO ${TICKER}\\b`), "reit_income"],
];
const REEMBOLSO = /^CREDITO DE REEMBOLSO DE EVENTO (\w{12})\b/;
// O que parece provento e nenhum padrão reconheceu vira aviso, não some.
const PARECE = /RENDIMENTO|DIVIDENDO|JUROS S\/|AMORTIZA|REEMBOLSO DE EVENTO/;

/** Ticker do ISIN de ação ON, PN e de cota de fundo. Outro tipo: null. */
export function tickerDoIsin(isin) {
  const m = /^BR([A-Z]{4})(ACNOR|ACNPR|CTF)/.exec(isin);
  return m ? m[1] + { ACNOR: "3", ACNPR: "4", CTF: "11" }[m[2]] : null;
}

/** Cotas são inteiras: ponto e vírgula só separam milhar. */
const cotas = (s) => Number(s.replace(/[.,]/g, "")) || null;

/** Provento da linha do extrato, "?" se parece um e não foi lido, ou null. */
export function lerProvento(t) {
  // O sinal não basta: há conexão que manda o débito com valor positivo.
  if (!(Number(t.amount) > 0) || t.type === "DEBIT" || t.status === "PENDING") return null;
  const texto = limpo(t.description);
  const base = { externalId: t.id, data: dia(t.date), total: centavos(t.amount) / 100 };
  for (const [re, tipo] of PADROES) {
    const m = re.exec(texto);
    if (m) return { ...base, ticker: m[1], tipo, quantidade: m[2] ? cotas(m[2]) : null };
  }
  const isin = REEMBOLSO.exec(texto)?.[1];
  const ticker = isin && tickerDoIsin(isin);
  if (ticker) return { ...base, ticker, tipo: "lending_reimbursement", quantidade: null };
  // Amortização de título público devolve principal: não é provento.
  return PARECE.test(texto) && !/TESOURO DIRETO/.test(texto) ? "?" : null;
}

// Mesma equivalência de common._tipo_canonico_sql.
const canonico = (tipo) => tipo === "lending_reimbursement" ? "reit_income" : tipo;
const distancia = (a, b) => Math.abs(Date.parse(a) - Date.parse(b)) / 86_400_000;

/**
 * Separa o que a corretora pagou em `novos` (vão para dividends) e `conhecidos`
 * (o app já tem, por outra fonte). Cada linha do app casa uma vez só: dois
 * créditos iguais no mesmo dia são dois proventos. As cópias do mesmo pagamento
 * por fontes diferentes valem por uma linha, com a mesma regra das telas.
 *
 * existentes: linhas de dividends {id, ticker, nome, tipo, data, total, proprio};
 * proprio: gravada por uma carga do Open Finance, que nunca é cópia de outra.
 * vistos: ids da Pluggy já decididos em outra noite, para não voltar a gravar o
 * que o usuário apagou.
 * sumiveis: os vistos desta corretora dentro do período lido, com {external_id,
 * ticker, tipo, data, total}. O que não voltou na leitura pode ter trocado de id:
 * o crédito igual herda a decisão antiga (`revincular`), como em planejar().
 * corrigir: créditos já decididos que a corretora mudou de valor, data ou
 * quantidade, com os números de antes. Quem grava preserva o que o usuário editou.
 */
export function planejarProventos({ transacoes, existentes, vistos, ativos, sumiveis = [] }) {
  const jaVistos = new Set(vistos.map((v) => v.external_id));
  const usados = new Set(vistos.map((v) => v.dividend_id).filter(Boolean));
  const novos = [], conhecidos = [], semAtivo = [], naoLidos = [];
  const lidos = [];
  for (const t of semRepetir(transacoes)) {
    const p = lerProvento(t);
    if (p === "?") naoLidos.push({ data: dia(t.date), descricao: t.description });
    else if (p) lidos.push(p);
  }
  lidos.sort((a, b) => a.data.localeCompare(b.data) || a.externalId.localeCompare(b.externalId));
  const recebidos = new Set(transacoes.map((t) => t.id));
  const sumidos = sumiveis.filter((v) => !recebidos.has(v.external_id));
  const revincular = [], trocados = new Set(), corrigir = [];
  const porId = new Map(vistos.map((v) => [v.external_id, v]));
  const conferir = (p, v) => {
    if (v?.total == null) return;
    const quantidade = p.quantidade != null && p.quantidade !== numero(v.quantidade) ? p.quantidade : null;
    if (centavos(v.total) === centavos(p.total) && v.data === p.data && quantidade == null) return;
    corrigir.push({ externalId: p.externalId, data: p.data, total: p.total, quantidade,
      antes: { data: v.data, total: Number(v.total) } });
  };
  for (const p of lidos) conferir(p, porId.get(p.externalId));
  const igual = (x, p, folga) => tickerBase(x.ticker, x.nome) === tickerBase(p.ticker)
    && canonico(x.tipo) === canonico(p.tipo) && centavos(x.total) === centavos(p.total) && distancia(x.data, p.data) <= folga;
  const maisPerto = (p) => (a, b) => distancia(a.data, p.data) - distancia(b.data, p.data);
  for (const folga of [0, DIAS_DE_FOLGA]) {
    for (const p of lidos) {
      if (jaVistos.has(p.externalId) || trocados.has(p.externalId)) continue;
      const v = sumidos.filter((x) => igual(x, p, folga)).sort(maisPerto(p))[0];
      if (!v) continue;
      sumidos.splice(sumidos.indexOf(v), 1);
      trocados.add(p.externalId);
      revincular.push({ de: v.external_id, para: p.externalId });
      conferir(p, porId.get(v.external_id));
    }
  }
  // As telas somam uma vez o que tem o mesmo papel, data, tipo e valor. Se cada
  // cópia casasse com um crédito, o segundo sumiria das somas.
  const pagamentos = new Map();
  for (const x of existentes) {
    const chave = x.proprio ? x.id : [tickerBase(x.ticker, x.nome), x.data, x.tipo, centavos(x.total)].join("|");
    if (!pagamentos.has(chave) || usados.has(x.id)) pagamentos.set(chave, x);
  }
  const pendentes = lidos.filter((p) => !jaVistos.has(p.externalId) && !trocados.has(p.externalId));
  // Primeiro todas as datas exatas; só depois as próximas. Senão um pagamento
  // tomaria a linha do vizinho.
  for (const folga of [0, DIAS_DE_FOLGA]) {
    for (const p of pendentes) {
      if (p.dividendId) continue;
      const achado = [...pagamentos.values()]
        .filter((x) => !usados.has(x.id) && igual(x, p, folga)).sort(maisPerto(p))[0];
      if (achado) { p.dividendId = achado.id; usados.add(achado.id); }
    }
  }
  for (const p of pendentes) {
    const assetId = ativos[p.ticker];
    if (!assetId) semAtivo.push(p);
    else (p.dividendId ? conhecidos : novos).push({ ...p, assetId });
  }
  return { novos, conhecidos, revincular, corrigir, semAtivo, naoLidos, lidos: lidos.length };
}

// ------------------------------------------------------------------ posição

const TIPO = { STOCK: "stock", REAL_ESTATE_FUND: "fii", ETF: "etf", TREASURY: "tesouro", CDB: "fixed_income" };
const TESOURO = [[/^(LFT|TESOURO SELIC)\b/, "TSELIC"], [/^LTN\b/, "TPRE"], [/^NTN-?B PRINC/, "TIPCA"]];

/** Código do papel no app. O Tesouro vem com ISIN; aqui ele é nome e ano. */
export function tickerDaPosicao(inv) {
  // O ISIN do Tesouro começa por BRSTN, mesmo quando a classificação não vem.
  if (inv.subtype !== "TREASURY" && !/^BRSTN/i.test(inv.code ?? "")) return String(inv.code ?? "").trim().toUpperCase();
  const prefixo = TESOURO.find(([re]) => re.test(limpo(inv.name)))?.[1];
  const ano = inv.dueDate && dia(inv.dueDate).slice(0, 4);
  return prefixo && ano ? prefixo + ano : "";
}

// Só estes têm venda com nota. Título e fundo vencem ou são resgatados; direito
// de subscrição (final 1, 2, 9, 10 e 12 a 15) caduca. Neles, sumir é sair.
const PRECISA_DE_VENDA = new Set(["stock", "fii", "etf"]);
const DIREITO = /^[A-Z]{4}(1|2|9|10|1[2-5])$/;
const vivo = (i) => i.status !== "TOTAL_WITHDRAWAL" && numero(i.quantity) !== 0;

// O mapa identifica o fundo pelo CNPJ e vale antes do código.
const ativoDe = (i, ativos, mapa) => mapa?.[i.code] ?? ativos[tickerDaPosicao(i)];

/** Papéis que a corretora ainda lista sem cotas e que a carga já viu com cotas:
 *  [{id, asset_id}]. Só deles é preciso ler os movimentos. Dever o papel em
 *  aluguel (quantidade negativa) não é ter cotas: a venda ainda é conferida. */
export function papeisAConferir({ investimentos, ativos, mapa, comCotas }) {
  const vivos = new Set(investimentos.filter((i) => vivo(i) && !(numero(i.quantity) < 0)).map((i) => ativoDe(i, ativos, mapa)));
  return semRepetir(investimentos.filter((i) => !vivo(i)))
    .map((i) => ({ id: i.id, asset_id: ativoDe(i, ativos, mapa) }))
    .filter((p) => p.id && comCotas.includes(p.asset_id) && !vivos.has(p.asset_id));
}

/** As entradas (positivas) e vendas (negativas) do papel. A transferência recebida
 *  soma cotas como a compra, e a sem direção declarada também, por cautela. Imposto e
 *  transferência enviada não provam saída. */
export const negociosDe = (movimentos) => semRepetir(movimentos)
  .filter((m) => m.type === "SELL" || m.type === "BUY" || (m.type === "TRANSFER" && m.movementType !== "DEBIT"))
  .map((m) => ({ data: dia(m.tradeDate ?? m.date), quantidade: (m.type === "SELL" ? -1 : 1) * Math.abs(numero(m.quantity)) }));

// A venda está provada quando os negócios feitos depois de uma foto levam as cotas
// dela a zero. A foto pode mostrar as cotas até a venda liquidar: por isso contam as
// fotos de até cinco dias antes da última, e a anterior a elas. As vendas também têm
// de cobrir a maior foto dali em diante, senão uma compra que a foto ainda não
// mostrava passaria por saída. A recompra entra na conta e desfaz a venda.
// Venda do mesmo dia da foto não conta: não dá para saber se ela já a descontou.
// A compra feita até cinco dias antes da foto, ou no dia dela, pode não estar nela.
// Está quando a foto anterior à compra, mais os negócios entre as duas, não passa
// desta. Sem foto anterior, a do mesmo dia e a da foto mais velha ficam em dúvida.
// Na dúvida, as vendas têm de cobrir a compra também.
const vendido = (a, negocios) => {
  const fotos = a.fotos ?? [{ data: a.data, quantidade: a.quantidade }];
  const soma = (lista) => lista.reduce((s, n) => s + n.quantidade, 0);
  if (!negocios.some((n) => n.quantidade < 0 && (n.data > a.data || distancia(n.data, a.data) <= DIAS_DE_FOLGA))) return false;
  const naFoto = (n, f) => {
    const g = fotos.filter((x) => x.data < n.data).sort((x, y) => x.data < y.data ? -1 : 1).at(-1);
    if (!g) return n.data < f.data && distancia(f.data, a.data) <= DIAS_DE_FOLGA;
    return numero(g.quantidade) + soma(negocios.filter((m) => m.data > g.data && m.data <= f.data)) <= numero(f.quantidade) + 1e-6;
  };
  return fotos.some((f) => {
    const emDuvida = negocios.filter((n) => n.quantidade > 0 && n.data <= f.data && distancia(f.data, n.data) <= DIAS_DE_FOLGA && !naFoto(n, f));
    const depois = negocios.filter((n) => n.data > f.data);
    const maior = Math.max(...fotos.filter((x) => x.data >= f.data).map((x) => numero(x.quantidade)));
    return numero(f.quantidade) + soma(emDuvida) + soma(depois) <= 1e-6 && -soma(depois.filter((n) => n.quantidade < 0)) + 1e-6 >= maior;
  });
};

/**
 * Foto única da corretora: tudo numa data só, a mais recente entre os papéis.
 * Posição zerada não entra. Papel sem cadastro no app é avisado, nunca criado.
 *
 * ativos: {ticker: asset_id}; mapa: {CNPJ do fundo: asset_id};
 * atualizado: quando a corretora atualizou os dados. É a data da foto quando
 * tudo foi vendido e não há papel vivo para dar a data. Também é a data da
 * foto quando um papel sai e a última foto dele não é mais velha que os que ficaram.
 * emOutraCorretora: asset_ids com cotas na última linha de outra carga do Open
 * Finance ou que a B3 mostra em outra corretora. Esses ficam de fora: a carteira guarda uma
 * foto por papel, e a desta corretora esconderia as cotas da outra.
 * iguais: registrosIguais do cadastro. A B3 pode ter o papel sob outro código.
 * fiis: ids de cota negociada em bolsa; no mapa, o resto é fundo de balcão.
 * anteriores: [{asset_id, ticker, tipo, tomado, data, saida, coberto, outra}], a última foto não zerada de
 * cada papel nesta corretora, por esta carga ou pela que ela substitui. As cotas próprias e o
 * aluguel tomado vêm separados: vender as cotas e seguir devendo o papel também é saída. O que saiu
 * entra zerado, senão uma foto antiga ficaria valendo. O zero se repete toda
 * noite, porque só vale a última foto de cada fonte. Ele para quando `outra`, a
 * foto mais nova do papel em outra fonte, passa de cinco dias da saida: é cota de
 * outra corretora. Antes disso pode ser a B3 com a venda ainda sem liquidar.
 * negocios: {asset_id: negociosDe(...)}, sem os papéis cuja leitura falhou. Ação, FII
 * e ETF só são zerados com venda que cubra as cotas. A corretora também esconde papel
 * que o dono não vendeu; sem a venda, ele vai em `mantidas`, com as últimas cotas e
 * valor vistos. `lido` diz se os negócios foram lidos: só então o zero antigo é apagado.
 * b3: {data, papeis, tipos}, a última foto da B3, os asset_ids com cotas e as classes
 * nela. Mais nova que a última vez que o papel foi visto, é ela que decide: se mostra
 * o papel, vale a linha dela, e ele vai em `cedidas`: nada é gravado aqui, e o zero e a
 * linha mantida que a esconderiam são apagados; se não mostra, mas traz a classe
 * dele, ele saiu. Sem a classe, a aba pode ter faltado no arquivo: não prova nada.
 * anteriores.vendida e .encerrada: o zero já gravado teve prova, de venda ou outra.
 * Vale enquanto o papel não voltar, mesmo que a leitura de hoje falhe.
 * semValor: papel sem quantidade ou sem valor. Ausente não é zero; com um
 * deles a foto do dia não serve, e quem chama mantém a anterior. O papel vivo que
 * não dá para identificar também entra aqui quando outro sumiu na mesma noite:
 * podem ser o mesmo. Sem classificação, vale o tipo da última foto.
 */
export function planejarPosicao({ investimentos, ativos, mapa, emOutraCorretora, atualizado = null, anteriores = [], fiis = [], iguais = {}, negocios = {}, b3 = null }) {
  const vivos = semRepetir(investimentos).filter(vivo);
  // Lista vazia não prova venda: pode ser falha da corretora.
  let data = vivos.map((i) => dia(i.date)).filter(Boolean).sort().at(-1)
    ?? (investimentos.length && !vivos.length && atualizado ? dia(atualizado) : null);
  const fora = new Set(emOutraCorretora.flatMap((id) => [id, ...(iguais[id] ?? [])])), linhas = new Map(), semCodigo = [], semAtivo = [], repetidos = [], semValor = [];
  for (const i of vivos) {
    const doMapa = mapa?.[i.code], ticker = tickerDaPosicao(i);
    const assetId = ativoDe(i, ativos, mapa);
    const tipo = doMapa ? (fiis.includes(doMapa) ? "fii" : "fundo_rf")
      : TIPO[i.subtype] ?? anteriores.find((a) => a.asset_id === assetId)?.tipo;
    // Valor bruto, como a B3 publica.
    const quantidade = numero(i.quantity), valor = numero(i.amount ?? i.balance);
    const resumo = { codigo: ticker, nome: i.name, subtipo: i.subtype ?? null, quantidade, valor };
    if (!assetId && !ticker) semCodigo.push(resumo);
    if (!assetId || !tipo) { semAtivo.push(resumo); continue; }
    if (fora.has(assetId)) { repetidos.push(resumo); continue; }
    if (!Number.isFinite(valor) || !Number.isFinite(quantidade)) { semValor.push(resumo); continue; }
    // Quantidade negativa é aluguel tomado: dívida, como no extrato da B3.
    const tomado = quantidade < 0, chave = `${assetId}|${tomado}`;
    const l = linhas.get(chave) ?? { assetId, codigo: ticker, nome: i.name, tipo, tomado, quantidade: 0, valor: 0 };
    l.quantidade += quantidade;
    l.valor += tomado ? -Math.abs(valor) : valor;
    linhas.set(chave, l);
  }
  const presentes = new Set([...linhas.values()].map((l) => l.assetId));
  const proprios = new Set([...linhas.values()].filter((l) => !l.tomado).map((l) => l.assetId));
  const sumiram = anteriores
    .filter((a) => !(a.tomado ? presentes : proprios).has(a.asset_id) && !fora.has(a.asset_id)
      && !(a.saida && a.outra > a.saida && distancia(a.outra, a.saida) > DIAS_DE_FOLGA));
  // A última foto do papel que saiu pode ser do dia dos que ficaram, ou mais nova.
  // Se a corretora atualizou os dados depois dela, a foto leva a data dessa
  // atualização: na data antiga o zero apagaria cotas que ainda existiam no dia.
  // Vale também nas noites seguintes, enquanto os que ficaram não têm data mais nova.
  const visto = atualizado && dia(atualizado);
  const antesDoZero = sumiram.some((a) => a.data >= data && a.data < visto);
  // O papel que voltou também: numa foto mais velha, o último zero ou a última linha
  // mantida continuaria valendo no lugar das cotas de hoje.
  const voltou = anteriores.some((a) => presentes.has(a.asset_id) && a.coberto > data && a.coberto <= visto);
  if (data && visto && (antesDoZero || voltou)) data = visto;
  const naB3 = new Set((b3?.papeis ?? []).flatMap((id) => [id, ...(iguais[id] ?? [])]));
  const destino = (a) => {
    if (a.tomado || a.vendida || !PRECISA_DE_VENDA.has(a.tipo) || DIREITO.test(a.ticker)) return "saiu";
    // Com o aluguel tomado na foto de hoje, a linha da B3 ficaria escondida por ela.
    if (b3?.data > a.data && naB3.has(a.asset_id)) return presentes.has(a.asset_id) ? "mantido" : "b3";
    return a.encerrada || (b3?.data > a.data && b3.tipos.includes(a.tipo)) ? "saiu" : "mantido";
  };
  const conferidos = sumiram.filter((a) => data && a.data <= data)
    .map((a) => ({ ...a, vendida: !a.tomado && (a.vendida || vendido(a, negocios[a.asset_id] ?? [])) }))
    .map((a) => ({ ...a, destino: destino(a) }));
  const mantidas = conferidos.filter((a) => a.destino === "mantido")
    .map((a) => ({ assetId: a.asset_id, codigo: a.ticker, nome: a.ticker, tipo: a.tipo, tomado: false, mantida: true,
      vistoEm: a.data, lido: a.asset_id in negocios, quantidade: numero(a.quantidade), valor: numero(a.valor), preco: numero(a.valor) / numero(a.quantidade) }));
  // A B3 responde por estes: o que esta carga gravou no lugar deles tem de sair.
  const cedidas = conferidos.filter((a) => a.destino === "b3")
    .map((a) => ({ assetId: a.asset_id, vistoEm: a.data, dataB3: b3.data, apagaZero: a.asset_id in negocios || !!a.encerrada }));
  // Cotas que seguem valendo, aqui ou na B3, não convivem com um zero.
  const seguem = new Set(conferidos.filter((a) => a.destino !== "saiu").map((a) => a.asset_id));
  const sairam = conferidos.filter((a) => a.destino === "saiu" && !seguem.has(a.asset_id));
  // Um zero por papel, mesmo que as cotas e o aluguel tenham saído juntos.
  const encerradas = [...new Map(sairam.map((a) => [a.asset_id, a])).values()]
    .map((a) => ({ assetId: a.asset_id, codigo: a.ticker, nome: a.ticker, tipo: a.tipo,
      tomado: false, vendida: sairam.some((s) => s.asset_id === a.asset_id && s.vendida), quantidade: 0, valor: 0, preco: null }));
  const saiuHoje = sairam.some((a) => !a.saida);
  if (saiuHoje) semValor.push(...semCodigo);
  return {
    data, semAtivo, repetidos, semValor, encerradas, mantidas, cedidas,
    linhas: [...linhas.values()].map((l) => ({
      ...l, valor: centavos(l.valor) / 100,
      // PU do Tesouro vem da curva oficial, não daqui.
      preco: l.tipo === "tesouro" ? null : Math.abs(l.valor / l.quantidade),
    })),
  };
}
