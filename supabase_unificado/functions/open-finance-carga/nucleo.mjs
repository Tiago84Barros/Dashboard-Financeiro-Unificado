// Regras da carga diária do Open Finance: LÓGICA PURA, sem rede e sem banco.
//
// O index.ts lê a Pluggy e o Postgres, chama planejar() e grava o plano. Aqui se
// decide, para cada transação do banco, uma de quatro coisas: já está no app
// (vincular), é nova (inserir), não é gasto nem renda (ignorar) ou é a mesma
// transação com outro id (revincular).
//
// A categoria do cartão reproduz core/card_categorization.py::classify(). As
// tabelas vêm de regras_cartao.mjs, gerado do Python por
// scripts/gerar_regras_open_finance.py; a equivalência é cobrada em
// tests/test_open_finance_carga.py.
import { Buffer } from "node:buffer";
import { createHash } from "node:crypto";
import REGRAS from "./regras_cartao.mjs";

export const REVISAR = "A revisar";
const DIA_MS = 86_400_000;

// ── texto e datas ───────────────────────────────────────────────────────────
export function normUp(v) {
  return String(v ?? "").normalize("NFKD").replace(/[^\x00-\x7F]/g, "")
    .replace(/\s+/g, " ").toUpperCase().trim();
}
/**
 * Dia da transação no Brasil (UTC-3 fixo: sem horário de verão desde 2019). O
 * banco manda ora só a data (meia-noite), que vale como está, ora a hora real
 * em UTC, e aí 22h do dia 20 chega como 01h do dia 21.
 */
export function dia(v) {
  const s = v instanceof Date ? v.toISOString() : String(v ?? "");
  if (!/T\d/.test(s) || /T00:00:00(\.0+)?(Z|$)/.test(s)) return s.slice(0, 10);
  const t = Date.parse(s);
  return Number.isNaN(t) ? "" : new Date(t - 3 * 3_600_000).toISOString().slice(0, 10);
}
const distDias = (a, b) => (a && b ? Math.abs(Date.parse(a) - Date.parse(b)) / DIA_MS : Infinity);
const cent = (v) => Math.round(Number(v) * 100);
const br = (iso) => iso.split("-").reverse().join("/");

/** "BURGER KING APP        BARUERI       BRA" -> "BURGER KING APP" */
export const estabelecimento = (d) => String(d ?? "").trim().split(/\s{2,}/)[0];

/** Tira CPF/CNPJ, inclusive mascarado, que o banco cola no nome. */
export const textoBanco = (d) => String(d ?? "")
  .replace(/[\d•*][\d•*.\/-]{7,}/g, " ").replace(/\s+/g, " ").trim();

/**
 * Vencimento da fatura. Compra a partir do dia de corte vai para a fatura
 * seguinte, e quem vence antes do corte (corte 25, vence 5) vence no outro mês.
 */
export function vencimento(data, { dia_corte_fatura: corte, dia_vencimento: venc }) {
  const [a, m, d] = data.split("-").map(Number);
  return new Date(Date.UTC(a, m - 1 + (d >= corte ? 1 : 0) + (venc <= corte ? 1 : 0), venc)).toISOString().slice(0, 10);
}

// ── grupo da compra parcelada ───────────────────────────────────────────────
const NS_URL = Buffer.from("6ba7b8119dad11d180b400c04fd430c8", "hex");
function uuid5(nome) {
  const h = createHash("sha1").update(NS_URL).update(nome, "utf8").digest().subarray(0, 16);
  h[6] = (h[6] & 0x0f) | 0x50; h[8] = (h[8] & 0x3f) | 0x80;
  return h.toString("hex").replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/, "$1-$2-$3-$4-$5");
}
const normLow = (v) => normUp(String(v ?? "").replace(/[_-]/g, " ")).toLowerCase();

/** O mesmo id que a fatura CSV dá: core/controle.py::_invoice_group_uuid. */
export function grupoDaCompra(final, descricao, compra, parcelas) {
  if (!(parcelas > 1)) return null;
  return uuid5(["app4-card-invoice", normLow(final), normLow(descricao), compra, String(parcelas)].join("|"));
}

const mesDe = (iso) => Number(iso.slice(0, 4)) * 12 + Number(iso.slice(5, 7));

/** Final do cartão escrito na descrição: core/cartao_credito.py::extract_card_final. */
const finalDe = (descricao) => /Cart\S*\s+(\d{4})/i.exec(String(descricao ?? ""))?.[1] ?? "";
const outroCartao = (t, l) => {
  const f = finalDe(l.descricao);
  return t.final.length === 4 && !!f && f !== t.final;
};

/** Grupo que outra parcela desta compra já tem no app; sem ela, o id calculado. */
function acharGrupo(t, linhas) {
  if (!(t.parcelas > 1)) return null;
  const irmas = linhas.filter((l) => l.grupo && l.conta === "cartao" && l.chave === t.chave
    && !outroCartao(t, l) && (!(l.parcelas > 1) || l.parcelas === t.parcelas)
    && l.parcela !== t.parcela && Math.abs(cent(l.valor) - cent(t.valor)) <= 5
    // Sem a data da compra, a parcela tem de andar junto com o mês da fatura.
    && (t.temCompra ? l.payment_date === t.compra
      : t.parcela && l.parcela && t.parcela - l.parcela === mesDe(t.vencimento) - mesDe(l.due_date)));
  return irmas[0]?.grupo ?? grupoDaCompra(t.final, t.texto, t.compra, t.parcelas);
}

// ── categoria do cartão (espelho do Python) ─────────────────────────────────
function nomeUnificado(nome, descricao) {
  const texto = String(nome ?? "").trim();
  if (!(texto in REGRAS.legados)) return texto;
  if (REGRAS.legados[texto] !== null) return REGRAS.legados[texto];
  const up = normUp(descricao);
  return REGRAS.merchant.some(([k, c]) => c === "Combustível" && up.includes(normUp(k)))
    ? "Combustível" : "Transporte";
}

/** `historico` devolve a categoria já usada para o mesmo nome, ou null. */
export function classificarCartao(categoriaBruta, descricao, valor, regrasUsuario = [], historico = () => null) {
  const low = normUp(descricao).toLowerCase();
  const up = normUp(descricao);
  if (REGRAS.pagamento.some((t) => low.includes(t))) return "Pagamento de Cartão";
  if (Number(valor || 0) < 0 || REGRAS.estorno.some((t) => low.includes(t))) return "Créditos e Estornos";
  if (REGRAS.anuidade.some((t) => low.includes(t))) return "Tarifas & Anuidade";
  for (const [palavra, cat] of regrasUsuario) {
    const pk = normUp(palavra);
    const destino = nomeUnificado(cat, palavra);
    if (pk && up.includes(pk) && REGRAS.categorias.includes(destino)) return destino;
  }
  const usada = historico();
  if (usada) return usada;
  for (const [k, cat] of REGRAS.merchant) if (up.includes(normUp(k))) return cat;
  const bruta = String(categoriaBruta ?? "").trim();
  if (bruta in REGRAS.mapa) return REGRAS.mapa[bruta];
  if (bruta in REGRAS.legados) return nomeUnificado(bruta, descricao);
  return REGRAS.categorias.includes(bruta) ? bruta : REVISAR;
}

// Só categorias da Pluggy que dizem uma coisa só. As demais erram demais para
// decidir sozinhas (assinatura aparece como "Transfers", por exemplo).
const PLUGGY = { "Electricity": "Luz", "Gas stations": "Combustível", "Groceries": "Mercado", "Pharmacy": "Saúde" };

// Texto que serve para qualquer pagamento não ensina categoria nenhuma.
const GENERICO = /^(DEBITO DE CARTAO|COMPRA A VISTA|PAGAMENTO BOLETO|PIX RECEBIDO$|PIX ENVIADO$|TED |TRANSF)/;

/** Categoria usada antes para o mesmo texto; null se nunca houve ou se variou. */
export function categoriaDoHistorico(linhas, chave) {
  if (!chave || GENERICO.test(chave)) return null;
  const usos = linhas
    .filter((l) => l.categoria && l.categoria !== REVISAR && l.chave === chave)
    .sort((a, b) => (a.data < b.data ? 1 : -1)).slice(0, 5);
  return usos.length && usos.every((u) => u.categoria === usos[0].categoria) ? usos[0].categoria : null;
}

// ── contas do banco ─────────────────────────────────────────────────────────
/**
 * Uma conta do banco para cada conta do app. Com duas candidatas não há como
 * adivinhar: a carga para e o id escolhido entra em open_finance.config.
 * Poupança e investimento nunca são escolhidos sozinhos.
 */
export function escolherContas(contas, config) {
  const uma = (tipo, escolhida, nome) => {
    const doTipo = contas.filter((c) => c.type === tipo);
    if (escolhida) {
      const c = doTipo.find((x) => x.id === escolhida);
      return c ? { id: c.id } : { erro: `conta_nao_encontrada_${nome}` };
    }
    const livres = doTipo.filter((c) => c.subtype !== "SAVINGS_ACCOUNT");
    return livres.length > 1 ? { erro: `conta_ambigua_${nome}` } : { id: livres[0]?.id ?? null };
  };
  const corrente = uma("BANK", config.pluggy_corrente, "corrente");
  const cartao = uma("CREDIT", config.pluggy_cartao, "cartao");
  const erro = corrente.erro ?? cartao.erro ?? (corrente.id || cartao.id ? null : "nenhuma_conta");
  return { erro, corrente: corrente.id ?? null, cartao: cartao.id ?? null };
}

// ── casamento um a um ───────────────────────────────────────────────────────
/** Casa cada item com no máximo um candidato, do par mais próximo ao mais distante. */
function casar(itens, candidatos, distancia) {
  const pares = [];
  for (const i of itens) for (const c of candidatos) {
    const d = distancia(i, c);
    if (d !== null) pares.push([d, i, c]);
  }
  pares.sort((a, b) => a[0] - b[0]);
  const usados = new Set(), feitos = new Map();
  for (const [, i, c] of pares) {
    if (feitos.has(i) || usados.has(c)) continue;
    feitos.set(i, c); usados.add(c);
  }
  return feitos;
}

const mesmoNome = (a, b) => !!a && !!b && (a.startsWith(b) || b.startsWith(a));

const nomeContido = (a, b) => Math.min(a.length, b.length) >= 4 && (a.includes(b) || b.includes(a));

function distLinha(t, l) {
  if (l.conta !== t.conta || cent(l.valor) !== cent(t.valor)) return null;
  const d = Math.min(distDias(t.data, l.due_date), distDias(t.data, l.payment_date));
  if (t.conta === "cartao") {
    if (l.due_date !== t.vencimento) return null;
    if (t.parcela && t.parcelas > 1 && l.parcela && l.parcela !== t.parcela) return null;
    const compra = Math.min(d, distDias(t.compra, l.payment_date));
    // A Pluggy data a parcela pelo ciclo; o app guarda a data da compra. Mesmo
    // nome, valor e fatura bastam. Com nome diferente, só no mesmo dia (±1).
    // Final diferente só desempata: a Pluggy pode mandar o do cartão físico onde
    // a fatura CSV traz o do virtual, e recusar repetiria a compra.
    const extra = outroCartao(t, l) ? 0.5 : 0;
    if (mesmoNome(t.chave, l.chave)) return compra / 1000 + extra;
    return compra <= 1 ? 1 + compra + extra : null;
  }
  // Conta a pagar ou a receber: até 3 dias do vencimento, como na conciliação
  // do extrato (JANELA_DIAS), mas longe do dia só se o nome também bater.
  if (l.status === "pending" && d > 1) {
    return d <= 3 && nomeContido(t.chave, l.chave) ? d : null;
  }
  // Lançamento manual costuma sair um dia fora do banco; o automático, não.
  if (d > (l.source === "manual" ? 1 : 0)) return null;
  return d + (mesmoNome(t.chave, l.chave) ? 0 : 0.5);
}

function distVinculo(tolerancia) {
  return (t, v) => {
    if (v.conta !== t.conta || Math.sign(v.valor) !== Math.sign(t.valor)) return null;
    // Mesmo valor em dias próximos não prova que é a mesma transação: o nome
    // tem de bater. Sem isso ela entra como nova e a antiga conta em `sumidas`.
    if (!mesmoNome(t.chave, v.nome) && !nomeContido(t.chave, v.nome ?? "")) return null;
    const dv = Math.abs(v.valor - t.valor), dd = distDias(v.data, t.data);
    return dd <= 3 && dv <= Math.abs(v.valor) * tolerancia + 0.001 ? dd + dv / 1e6 : null;
  };
}

// ── plano ───────────────────────────────────────────────────────────────────
function normalizar(tx, conta, cfg) {
  const saida = tx.type === "DEBIT";
  // Compra em outra moeda: só vale o valor já convertido.
  const bruto = tx.currencyCode && tx.currencyCode !== "BRL" ? tx.amountInAccountCurrency : tx.amount;
  if (bruto === null || bruto === undefined || !Number.isFinite(Number(bruto))) return null;
  const data = dia(tx.date);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(data) || !["DEBIT", "CREDIT"].includes(tx.type)) return null;
  const meta = tx.creditCardMetadata ?? {};
  const texto = conta === "cartao" ? estabelecimento(tx.description) : textoBanco(tx.description);
  return {
    // Só na conta corrente: no cartão, toda a fatura aberta vem como PENDING.
    pendente: conta === "corrente" && String(tx.status ?? "").toUpperCase() === "PENDING",
    id: tx.id, conta, saida, data, texto, chave: normUp(texto),
    valor: (saida ? -1 : 1) * Math.abs(cent(bruto)) / 100,
    categoriaPluggy: tx.category ?? "",
    compra: dia(meta.purchaseDate) || data, temCompra: !!dia(meta.purchaseDate),
    final: String(meta.cardNumber ?? "").replace(/\D/g, "").slice(-4),
    parcela: meta.installmentNumber ?? null,
    parcelas: meta.totalInstallments ?? null,
    vencimento: conta === "cartao" ? vencimento(data, cfg) : null,
  };
}

const MAX_DESCRICAO = 255; // transactions.description é varchar(255)

function linhaCartao(t, ctx) {
  const cat = classificarCartao(t.categoriaPluggy, t.texto, -t.valor, ctx.regrasUsuario,
    () => categoriaDoHistorico(ctx.historico.cartao, t.chave));
  const categoria = cat === REVISAR && t.saida ? PLUGGY[t.categoriaPluggy] ?? cat : cat;
  const rotulo = t.parcelas > 1 ? `${t.parcela ?? "?"}/${t.parcelas}` : "Única";
  // Mesmo formato da fatura CSV (core/controle.py::_invoice_description): a tela
  // lê o final do cartão daqui. O corte cai no nome, nunca nos rótulos.
  const fim = ` | Compra ${br(t.compra)}${t.final.length === 4 ? ` | Cartão ${t.final}` : ""} | Parcela ${rotulo}`;
  return {
    externalId: t.id, nome: t.chave, conta: "cartao", valor: t.valor, categoria,
    tipo: t.saida ? "expense" : "transfer",
    descricao: t.texto.slice(0, MAX_DESCRICAO - fim.length) + fim,
    due_date: t.vencimento, payment_date: t.compra, data: t.data,
    parcela: t.parcelas > 1 ? t.parcela : 1, parcelas: t.parcelas > 1 ? t.parcelas : 1,
    grupo: acharGrupo(t, ctx.parceladas),
  };
}

// Imposto e rendimento citam a aplicação, mas não são aporte nem resgate.
const IMPOSTO = /\bIOF\b|\bIRRF\b|\bIR SOBRE\b|IMPOSTO|TRIBUT|TARIFA|\bTAXA DE\b/;
const pagaFatura = (t) => /FATURA/.test(t.chave) || t.categoriaPluggy === "Credit card payment";
// Tarifa e fatura podem citar a corretora, mas são gasto, não dinheiro que foi para lá.
const ehGasto = (t) => pagaFatura(t) || IMPOSTO.test(t.chave) || /\b(fees?|tax(es)?)\b/i.test(t.categoriaPluggy);
const RENDIMENTO = /\bRENDIMENTOS?\b|\bJUROS\b|\bDIVIDENDOS?\b/;
const APLICACAO = /\bCDB\b|\bRDB\b|\bLCI\b|\bLCA\b|APLICACAO|RESGATE/;

const APORTE = "Aporte em Investimento", ENTRE_CONTAS = "Transferência entre Contas";
// Palavra que muita instituição tem no nome: sozinha não diz qual delas é.
const NOME_COMUM = new Set(("BANCO BANK BRASIL BRAZIL GRUPO CORRETORA CORRETORES DISTRIBUIDORA CAMBIO TITULOS VALORES MOBILIARIOS"
  + " INVESTIMENTO INVESTIMENTOS INVEST INVESTMENTS CAPITAL ASSET DIGITAL PAGAMENTOS INSTITUICAO FINANCEIRA"
  + " CTVM CCTVM DTVM CCVM CVM LTDA SA S A E DE DO DA DOS DAS").split(" "));
const palavras = (texto) => normUp(texto).split(/[^A-Z0-9]+/).filter(Boolean);
/** O texto cita a corretora quando traz todas as palavras próprias do nome dela. */
const cita = (texto, marca) => marca.length > 0 && marca.every((p) => palavras(texto).includes(p));

const DIAS_ATE_CORRETORA = 5; // TED de sexta à noite só entra na segunda; feriado soma

/** A Pluggy pode repetir o mesmo registro entre páginas. Sem id, não dá para saber. */
export function semRepetir(lista) {
  const ids = new Set();
  return lista.filter((x) => x.id == null || (!ids.has(x.id) && ids.add(x.id)));
}

const porData = (a, b) => (a.data < b.data ? -1 : a.data > b.data ? 1 : a.id < b.id ? -1 : 1);

/** Dias entre a saída e a entrada na corretora; null quando uma não prova a outra. */
function atraso(s, c) {
  const d = c.data >= s.data && cent(c.valor) === -cent(s.valor) ? distDias(c.data, s.data) : Infinity;
  return d <= DIAS_ATE_CORRETORA ? d : null;
}

// Custo de cada dia de atraso. Cresce cada vez menos: um par no mesmo dia e outro
// distante valem mais que dois pares a meio caminho.
const CUSTO_ATRASO = [0, 10, 19, 27, 34, 40];

/**
 * Casamento de maior peso entre saídas e créditos: {total, par: Map(saída -> crédito)}.
 * `pesos` é Map(saída -> Map(crédito -> peso)). A cada volta entra o caminho que mais
 * ganha, trocando de crédito quem já tinha par, até nenhum caminho ganhar mais.
 */
function casar1a1(pesos) {
  const par = new Map(), dono = new Map();
  let total = 0;
  for (;;) {
    const ganho = new Map([...pesos.keys()].filter((s) => !par.has(s)).map((s) => [s, 0]));
    const veio = new Map();
    let fim = null;
    for (let mudou = true; mudou;) {
      mudou = false;
      for (const [s, creditos] of pesos) {
        if (!ganho.has(s)) continue;
        for (const [c, peso] of creditos) {
          if (par.get(s) === c) continue;
          const g = ganho.get(s) + peso, outra = dono.get(c);
          if (!outra) {
            if (g > (fim?.g ?? 0)) fim = { g, s, c };
          } else if (g - pesos.get(outra).get(c) > (ganho.get(outra) ?? -Infinity)) {
            ganho.set(outra, g - pesos.get(outra).get(c));
            veio.set(outra, { s, c });
            mudou = true;
          }
        }
      }
    }
    if (!fim) return { total, par };
    total += fim.g;
    for (let passo = fim; passo; passo = veio.get(passo.s)) {
      par.set(passo.s, passo.c);
      dono.set(passo.c, passo.s);
    }
  }
}

/**
 * Saídas da conta que entraram numa corretora: Map(id da saída -> nome dela).
 *
 * O banco só diz "para a mesma pessoa", sem o destino. Quem prova é a corretora:
 * um crédito de transferência de mesmo valor, no mesmo dia ou logo depois. A
 * mesma entrada aparece em mais de uma conta (a digital e o extrato de
 * investimentos), então cada valor usa só a conta que explica mais saídas:
 * somar as contas daria à corretora uma saída que foi para outro lugar.
 *
 * Saída que cita uma corretora ligada só pode ser dela. A escolha olha todas as
 * corretoras de uma vez: primeiro o maior número de saídas com prova, sem soltar as
 * já gravadas como aporte; depois as que citam a corretora; depois o menor atraso.
 * Empate entre corretoras fica sem destino, nunca com a primeira da lista.
 *
 * `aporte` é a descrição da saída que o app já tem como investimento. O crédito
 * que a provou continua dela: uma saída que chega depois não pode reusá-lo.
 */
export function paraCorretoras(saidas, corretoras) {
  const destino = new Map();
  const lista = corretoras.map(({ nome, contas }) => ({
    nome: String(nome).trim(), marca: palavras(nome).filter((p) => !NOME_COMUM.has(p)),
    contas: contas.map((txs) => semRepetir(txs).map((tx) => normalizar(tx, "corrente", {}))
      .filter((c) => c && !c.saida && !c.pendente && /transfer/i.test(c.categoriaPluggy))),
  })).filter((c) => c.nome);
  const citadas = new Map(saidas.map((s) => {
    const dona = s.aporte && lista.filter((c) => normUp(descricaoCorretora(c.nome)) === normUp(s.aporte));
    if (dona?.length) return [s, dona];
    return [s, lista.filter((c) => cita(s.chave, c.marca))];
  }));
  const possiveis = saidas.filter((s) => !ehGasto(s)
    && (citadas.get(s).length || s.categoriaPluggy === "Same person transfer"));
  for (const valor of new Set(possiveis.map((s) => cent(s.valor)))) {
    const ss = possiveis.filter((s) => cent(s.valor) === valor).sort(porData);
    // Cada critério vale mais que a soma de todos os seguintes.
    const m = CUSTO_ATRASO.at(-1) * (ss.length + 1), k = ss.length + 1;
    const peso = (s, d) => m * (k * (1 + (s.aporte ? k : 0)) + (citadas.get(s).length ? 1 : 0)) - CUSTO_ATRASO[d];
    // Uma conta por corretora: todas as combinações das que têm crédito deste valor.
    let combinacoes = [[]];
    for (const c of lista) {
      const contas = c.contas.map((es) => es.filter((e) => ss.some((s) => atraso(s, e) !== null)).sort(porData)).filter((es) => es.length);
      if (contas.length) combinacoes = combinacoes.flatMap((x) => contas.map((es) => [...x, [c, es]]));
    }
    /** `so` obriga uma saída a uma corretora: o meio ponto a mais só aparece se ela couber lá. */
    const resolver = (so) => combinacoes.map((combinacao) => {
      const dona = new Map(combinacao.flatMap(([c, es]) => es.map((e) => [e, c])));
      const pesos = new Map(ss.map((s) => [s, new Map([...dona].flatMap(([e, c]) => {
        const d = atraso(s, e), preso = so?.[0] === s;
        const pode = d !== null && (!citadas.get(s).length || citadas.get(s).includes(c)) && (!preso || so[1] === c);
        return pode ? [[e, peso(s, d) + (preso ? 0.5 : 0)]] : [];
      }))]));
      const { total, par } = casar1a1(pesos);
      return { total, par: new Map([...par].map(([s, e]) => [s, dona.get(e)])) };
    }).reduce((a, b) => (b.total > a.total ? b : a));
    const melhor = resolver();
    for (const [s, c] of melhor.par) {
      const empata = lista.some((o) => o !== c && resolver([s, o]).total > melhor.total);
      if (!empata) destino.set(s.id, c.nome);
    }
  }
  return destino;
}

const descricaoCorretora = (nome) => `Transferência para ${nome}`.slice(0, MAX_DESCRICAO);

function linhaCorrente(t, ctx) {
  let tipo = t.saida ? "expense" : "income";
  let categoria = categoriaDoHistorico(ctx.historico.corrente.filter((l) => l.tipo === tipo), t.chave);
  const pl = t.categoriaPluggy;
  const corretora = ctx.destino.get(t.id);
  if (corretora) {
    [tipo, categoria] = ["investment", APORTE];
  } else if (t.saida && pagaFatura(t)) {
    categoria = "Pagamento de Cartão";
  } else if (t.saida && IMPOSTO.test(t.chave)) {
    categoria ??= "Impostos e Taxas";
  } else if (!t.saida && RENDIMENTO.test(t.chave)) {
    categoria ??= "Outros Rendimentos";
  } else if (APLICACAO.test(t.chave) || /invest|fixed income/i.test(pl)) {
    [tipo, categoria] = t.saida ? ["investment", APORTE] : ["transfer", "Resgate de Investimento"];
  } else if (pl === "Same person transfer") {
    // Salário também chega como "mesma pessoa" (portabilidade). Só vira renda
    // se repetir uma renda recente; senão fica visível, mas fora da conta.
    const renda = !t.saida && ctx.historico.corrente.find((l) => l.tipo === "income" && l.categoria
      && distDias(l.data, t.data) <= 70 && Math.abs(l.valor - t.valor) <= t.valor * 0.01);
    if (renda) categoria = renda.categoria;
    else [tipo, categoria] = ["transfer", ENTRE_CONTAS];
  } else if (!categoria) {
    categoria = t.saida ? PLUGGY[pl] ?? REVISAR : /DEVOL|ESTORNO/.test(t.chave) ? "Reembolso" : "Outros Rendimentos";
  }
  return {
    externalId: t.id, nome: t.chave, conta: "corrente", valor: t.valor, categoria, tipo,
    // `nome` guarda o texto do banco: é por ele que a transação é reconhecida se o id mudar.
    descricao: corretora ? descricaoCorretora(corretora) : t.texto.slice(0, MAX_DESCRICAO),
    due_date: t.data, payment_date: null, data: t.data, parcela: null, parcelas: null, grupo: null,
  };
}

/**
 * @param corrente, cartao  transações cruas da Pluggy
 * @param linhas    lançamentos do app: {id, conta, valor, due_date, payment_date, descricao, categoria, tipo, source, status, parcela, parcelas, grupo}
 * @param vinculos  o que cargas anteriores decidiram: {external_id, transaction_id, conta, data, valor, nome}
 * @param corretoras {nome, contas: [[transações cruas da conta], …]}: mostra para onde foi a transferência
 * @param config    {corte, conferido_ate, dia_corte_fatura, dia_vencimento, max_novos}
 */
export function planejar({ corrente, cartao, linhas, vinculos, regrasUsuario = [], corretoras = [], config }) {
  const plano = { inserir: [], vincular: [], ignorar: [], revincular: [], atualizar: [], reclassificar: [] };
  const vistos = new Set();
  const todas = [];
  let invalidas = 0;
  for (const [lista, conta] of [[corrente, "corrente"], [cartao, "cartao"]]) {
    for (const tx of lista) {
      if (vistos.has(tx.id)) continue;
      vistos.add(tx.id);
      const t = normalizar(tx, conta, config);
      if (!t) invalidas++;
      else if (t.data >= config.corte) todas.push(t);
    }
  }
  const app = linhas.map((l) => ({
    ...l, valor: Number(l.valor), due_date: dia(l.due_date), payment_date: dia(l.payment_date),
    data: dia(l.payment_date) || dia(l.due_date), chave: normUp(String(l.descricao ?? "").split(" | ")[0]),
  }));
  // Lançamento cancelado não representa dinheiro: não casa e não ensina categoria.
  const vivos = app.filter((l) => l.status !== "cancelled");
  const porId = new Map(app.map((l) => [l.id, l]));
  const vinc = vinculos.map((v) => ({ ...v, valor: Number(v.valor), data: dia(v.data) }));
  const conhecidos = new Map(vinc.map((v) => [v.external_id, v]));

  // Valor ou data mudou depois de gravado (compra em dólar, compra que o banco
  // redatou): acompanha o banco, campo a campo, só onde ninguém mexeu pelo app.
  const acompanhar = (t, v) => {
    if (cent(v.valor) === cent(t.valor) && v.data === t.data) return;
    const l = porId.get(v.transaction_id);
    const campos = {};
    if (l?.source === "open_banking") {
      if (cent(v.valor) !== cent(t.valor) && cent(l.valor) === cent(v.valor)) campos.amount = t.valor;
      if (v.data !== t.data) {
        const [antes, depois] = t.conta === "cartao" ? [vencimento(v.data, config), t.vencimento] : [v.data, t.data];
        if (l.due_date === antes && depois !== antes) campos.due_date = depois;
        if (l.payment_date === v.data && t.compra !== v.data) {
          campos.payment_date = t.compra;
          const velha = ` | Compra ${br(v.data)}`;
          if (String(l.descricao).includes(velha)) campos.description = l.descricao.replace(velha, ` | Compra ${br(t.compra)}`);
        }
      }
    }
    plano.atualizar.push({ externalId: t.id, transactionId: Object.keys(campos).length ? l.id : null, valor: t.valor, data: t.data, campos });
  };

  let novas = [], pendentes = 0;
  for (const t of todas) {
    const v = conhecidos.get(t.id);
    if (v) acompanhar(t, v);
    else if (t.pendente) pendentes++; // espera o banco lançar: pode ser cancelada
    else novas.push(t);
  }

  // Pagamento da fatura visto do lado do cartão: a saída já está na conta.
  novas = novas.filter((t) => {
    if (t.conta !== "cartao" || t.saida) return true;
    const pagto = t.categoriaPluggy === "Credit card payment" || /PAGAMENTO DE FATURA/.test(t.chave)
      || classificarCartao("", t.texto, 1) === "Pagamento de Cartão";
    if (pagto) plano.ignorar.push({ ...resumo(t), motivo: "pagamento_fatura" });
    return !pagto;
  });

  // O banco às vezes troca o id (pendente -> lançada). A decisão antiga vale,
  // inclusive "o usuário apagou".
  let sumidos = vinc.filter((v) => !vistos.has(v.external_id) && v.data >= config.corte);
  const revincular = (tolerancia) => {
    const feitos = casar(novas, sumidos, distVinculo(tolerancia));
    for (const [t, v] of feitos) {
      plano.revincular.push({ de: v.external_id, para: t.id, data: t.data, nome: t.chave });
      acompanhar(t, v);
    }
    const usados = new Set(feitos.values());
    sumidos = sumidos.filter((v) => !usados.has(v));
    novas = novas.filter((t) => !feitos.has(t));
  };

  revincular(0);
  const presos = new Set(vinc.map((v) => v.transaction_id).filter(Boolean));
  const livres = casar(novas, vivos.filter((l) => !presos.has(l.id)), distLinha);
  for (const [t, l] of livres) {
    // O banco lançou o que estava previsto: é a baixa (core/previstos.py).
    const baixa = l.conta === "corrente" && l.status === "pending";
    plano.vincular.push({ ...resumo(t), transactionId: l.id, baixa });
  }
  novas = novas.filter((t) => !livres.has(t));
  revincular(0.02);

  // Pix devolvido por inteiro: os dois lados se anulam e nenhum entra.
  // Tira só o começo ("PIX ENVIADO PARA"): o nome pode ter outro "DE" no meio.
  const nucleoNome = (t) => t.chave.replace(/^.*?\b(?:PARA|DE)\s+(?=\S)/, "");
  const devolvidos = (lista) => [...casar(
    lista.filter((t) => t.conta === "corrente" && !t.saida && /DEVOL|ESTORNO/.test(t.chave)),
    lista.filter((t) => t.conta === "corrente" && t.saida),
    (c, d) => (cent(c.valor) === -cent(d.valor) && c.data >= d.data && distDias(c.data, d.data) <= 3
      && nucleoNome(c) === nucleoNome(d) ? distDias(c.data, d.data) : null))].flat();
  const anulados = new Set(devolvidos(novas));
  for (const t of anulados) plano.ignorar.push({ ...resumo(t), motivo: "devolvido" });
  novas = novas.filter((t) => !anulados.has(t));

  // Entram também as já gravadas: cada crédito tem de ficar com a saída dele. A
  // devolvida, nesta carga ou em outra, não foi a lugar nenhum e não gasta crédito,
  // menos se já está gravada como aporte: soltar o crédito contaria o dinheiro duas vezes.
  const lancadas = todas.filter((t) => t.conta === "corrente" && !t.pendente && !anulados.has(t));
  const voltou = new Set(devolvidos(lancadas));
  const idDaLinha = new Map([
    ...vinc.map((v) => [v.external_id, v.transaction_id]),
    ...plano.revincular.map((r) => [r.para, conhecidos.get(r.de).transaction_id]),
    ...plano.vincular.map((x) => [x.externalId, x.transactionId]),
  ]);
  const aporteDe = (id) => {
    const l = porId.get(idDaLinha.get(id));
    return l?.tipo === "investment" ? String(l.descricao) : null;
  };
  // A saída que o banco não mostra mais (saiu da janela) ainda segura o crédito dela.
  const trocados = new Set(plano.revincular.map((r) => r.de));
  const antigas = vinc.filter((v) => v.conta === "corrente" && !vistos.has(v.external_id) && !trocados.has(v.external_id)
    && aporteDe(v.external_id)).map((v) => ({ id: v.external_id, data: v.data, valor: Number(v.valor), chave: normUp(v.nome),
    categoriaPluggy: "Same person transfer", aporte: aporteDe(v.external_id) }));
  const destino = paraCorretoras([...antigas, ...lancadas.filter((t) => t.saida && (!voltou.has(t) || aporteDe(t.id)))
    .map((t) => ({ ...t, aporte: aporteDe(t.id) }))], corretoras);
  const ctx = {
    regrasUsuario, destino, parceladas: [...vivos],
    historico: { cartao: vivos.filter((l) => l.conta === "cartao"), corrente: vivos.filter((l) => l.conta === "corrente") },
  };
  // A corretora pode mostrar a entrada só depois da carga que gravou a saída.
  // Muda só a linha que segue como a carga a gravou; a que o usuário editou, não.
  // O banco troca maiúscula e minúscula depois: isso não é edição.
  const comoGravada = (t, l) => {
    // Sem o histórico: ele muda depois, e uma categoria escolhida pelo usuário passaria por nossa.
    const semProva = linhaCorrente(t, { destino: new Map(), historico: { corrente: [] } });
    // A Pluggy pode mudar a categoria depois; estas duas são as de quem esperava a prova.
    return [["transfer", ENTRE_CONTAS], ["expense", REVISAR], [semProva.tipo, semProva.categoria]]
      .some(([tipo, categoria]) => l.tipo === tipo && l.categoria === categoria);
  };
  for (const t of lancadas) {
    const v = conhecidos.get(t.id), l = porId.get(v?.transaction_id);
    if (!destino.has(t.id) || voltou.has(t) || l?.source !== "open_banking" || l.conta !== v.conta
      || l.status === "cancelled" || !comoGravada(t, l)
      || normUp(l.descricao) !== normUp(t.texto.slice(0, MAX_DESCRICAO))
      || cent(l.valor) !== cent(v.valor) || l.due_date !== v.data || (l.payment_date && l.payment_date !== v.data)) continue;
    plano.reclassificar.push({ transactionId: l.id, tipo: "investment", categoria: APORTE,
      descricao: descricaoCorretora(destino.get(t.id)), antes: { tipo: l.tipo, categoria: l.categoria, descricao: l.descricao } });
  }

  for (const t of novas) {
    if (t.conta === "corrente" && config.conferido_ate && t.data <= config.conferido_ate) {
      plano.ignorar.push({ ...resumo(t), motivo: "conferido_antes" });
      continue;
    }
    const l = t.conta === "cartao" ? linhaCartao(t, ctx) : linhaCorrente(t, ctx);
    if (l.grupo) ctx.parceladas.push({ ...l, chave: t.chave });
    plano.inserir.push(l);
  }

  const conta = (c) => plano.inserir.filter((l) => l.conta === c).length;
  plano.contagens = {
    lidas_corrente: todas.filter((t) => t.conta === "corrente").length,
    lidas_cartao: todas.filter((t) => t.conta === "cartao").length,
    invalidas, pendentes, novas_corrente: conta("corrente"), novas_cartao: conta("cartao"),
    a_revisar: plano.inserir.filter((l) => l.categoria === REVISAR).length,
    vinculadas: plano.vincular.length, baixadas: plano.vincular.filter((v) => v.baixa).length,
    ignoradas: plano.ignorar.length,
    revinculadas: plano.revincular.length, atualizadas: plano.atualizar.length,
    para_corretora: plano.inserir.filter((l) => destino.has(l.externalId)).length, reclassificadas: plano.reclassificar.length,
    // Gravadas antes e que o banco deixou de mandar. A carga avisa, não apaga.
    sumidas: sumidos.filter((v) => v.transaction_id).length,
  };
  // Muita coisa nova de uma vez é sinal de casamento quebrado, não de gasto.
  plano.travado = plano.inserir.length > config.max_novos;
  return plano;
}

function resumo(t) {
  return { externalId: t.id, nome: t.chave, conta: t.conta, data: t.data, valor: t.valor };
}
