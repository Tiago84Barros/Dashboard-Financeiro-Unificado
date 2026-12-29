// Carga diária do Open Finance, dentro do Supabase.
//
// pg_cron -> open_finance.disparar() -> esta função -> Pluggy -> public.transactions
// e, para cada corretora em open_finance.custodias, posição e proventos.
//
// Regras em nucleo.mjs e custodia.mjs (testadas no CI). Aqui só há entrada e saída. Resposta e
// console levam contagens e códigos, nunca descrição, valor ou número de conta.
import postgres from "npm:postgres@3.4.5";
import { dia, escolherContas, planejar, REVISAR } from "./nucleo.mjs";
import { negociosDe, papeisAConferir, planejarPosicao, planejarProventos, registrosIguais } from "./custodia.mjs";
import { clientePluggy, ErroCarga, resumoConexao } from "./pluggy.mjs";

const JANELA_DIAS = 60;
const HORAS_DESATUALIZADO = 36;
const DIAS_PROVENTOS = 365;
const DIAS_FOTO_RECENTE = 120;

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { "content-type": "application/json" } });
const menosDias = (n: number) => dia(new Date(Date.now() - n * 86_400_000));

// Nome da corretora como a B3 escreve; Rico é marca da XP.
const grupoNaB3 = (nome: string) => /^(xp|rico)\b/i.test(nome ?? "") ? "xp" : String(nome ?? "").trim().toUpperCase();

async function mesmoToken(a: string, b: string) {
  const h = async (s: string) => new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  const [x, y] = [await h(a), await h(b)];
  return x.reduce((dif, v, i) => dif | (v ^ y[i]), 0) === 0;
}

function pluggy() {
  const clientId = Deno.env.get("PLUGGY_CLIENT_ID")?.trim();
  const clientSecret = Deno.env.get("PLUGGY_CLIENT_SECRET")?.trim();
  if (!clientId || !clientSecret) throw new ErroCarga("falta_credencial");
  return clientePluggy({ clientId, clientSecret });
}
const velho = (em: string | null) => !em || Date.now() - Date.parse(em) > HORAS_DESATUALIZADO * 3_600_000;

async function ler(cfg: any, inicio: string) {
  if (!cfg.item_ids?.length) throw new ErroCarga("falta_item");
  const api = pluggy();
  const contas: any[] = [], itens: any[] = [];
  let atualizado: string | null = null, saudavel = true;
  for (const id of cfg.item_ids) {
    const item = await api.item(id);
    itens.push(item);
    if (item.status !== "UPDATED") saudavel = false;
    const em = item.lastUpdatedAt ?? null;
    if (!em) saudavel = false;
    else if (!atualizado || em < atualizado) atualizado = em;
    contas.push(...await api.contas(id));
  }
  const alvo: any = escolherContas(contas, cfg);
  if (alvo.erro) {
    // Os ids ficam no esquema fechado, para escolher qual entra na config.
    throw Object.assign(new ErroCarga(alvo.erro), {
      detalhe: { contas: contas.map((c) => ({ id: c.id, tipo: c.type, subtipo: c.subtype ?? null })) },
    });
  }
  const buscar = (id: string | null) => id ? api.transacoes(id, inicio, menosDias(0)) : [];
  const corrente = await buscar(alvo.corrente), cartao = await buscar(alvo.cartao);
  return { corrente, cartao, atualizado, desatualizado: velho(atualizado) || !saudavel, conexao: resumoConexao(itens) };
}

// As contas de cada corretora: mostram se a saída do banco entrou lá. Uma que não
// responde não segura a carga do banco; a transferência é corrigida na próxima.
async function lerCorretoras(custodias: any[], inicio: string) {
  const api = pluggy();
  let semLeitura = 0;
  const corretoras = await Promise.all(custodias.map(async (c: any) => {
    try {
      const contas = (await api.contas(c.item_id)).filter((x: any) => x.type === "BANK");
      return { nome: c.instituicao, contas: await Promise.all(contas.map((x: any) => api.transacoes(x.id, inicio, menosDias(0)))) };
    } catch {
      // Fica na lista, sem contas: a saída que cita esta não pode ir para outra.
      semLeitura++;
      return { nome: c.instituicao, contas: [] };
    }
  }));
  return { corretoras, semLeitura };
}

async function gravar(tx: any, cfg: any, plano: any) {
  // Mesma busca de core.categorias.SQL_BUSCAR_CATEGORIA: sem olhar maiúscula,
  // o tipo pesa primeiro e a do usuário ganha da global.
  const cats = await tx`select id, name, type, user_id from public.categories
                        where user_id is null or user_id = ${cfg.user_id}`;
  const achar = (nome: string, tipo: string) => {
    const c = cats.filter((x: any) => x.name.toLowerCase() === nome.toLowerCase())
      .sort((a: any, b: any) => (Number(b.type === tipo) - Number(a.type === tipo)) || (Number(!!b.user_id) - Number(!!a.user_id)));
    return c[0]?.id;
  };
  if (plano.inserir.length && !achar(REVISAR, "expense")) {
    const [nova] = await tx`insert into public.categories (user_id, name, type)
                            values (${cfg.user_id}, ${REVISAR}, 'expense') returning id, name, type, user_id`;
    cats.push(nova);
  }
  const vinculo = (x: any, transaction_id: string | null, decisao: string) => ({
    external_id: x.externalId, user_id: cfg.user_id, transaction_id, decisao,
    conta: x.conta, data: x.data, valor: x.valor, nome: x.nome,
  });
  const vinculos = [
    ...plano.vincular.map((x: any) => vinculo(x, x.transactionId, "vinculada")),
    ...plano.ignorar.map((x: any) => vinculo(x, null, x.motivo)),
  ];
  const novas = plano.inserir.map((l: any) => {
    const id = crypto.randomUUID();
    vinculos.push(vinculo(l, id, "inserida"));
    const categoria = achar(l.categoria, l.tipo) ?? achar(REVISAR, l.tipo);
    if (!categoria) throw new ErroCarga("categoria_inexistente");
    return {
      id, user_id: cfg.user_id, category_id: categoria,
      account_id: l.conta === "cartao" ? cfg.conta_cartao : cfg.conta_corrente,
      description: l.descricao, amount: l.valor, due_date: l.due_date, payment_date: l.payment_date,
      type: l.tipo, status: "settled", recurring: false, source: "open_banking",
      installment_current: l.parcela, installment_total: l.parcelas, installment_group: l.grupo,
    };
  });
  if (novas.length) await tx`insert into public.transactions ${tx(novas)}`;
  if (vinculos.length) await tx`insert into open_finance.vinculos ${tx(vinculos)}`;
  // Previsto que o banco lançou: a data passa a ser a do banco, como na
  // conciliação do extrato (core/bank_statement_import.py).
  for (const v of plano.vincular.filter((x: any) => x.baixa)) {
    await tx`update public.transactions set status = 'settled', due_date = ${v.data}, payment_date = ${v.data}
             where id = ${v.transactionId} and user_id = ${cfg.user_id} and status = 'pending'`;
  }
  for (const r of plano.revincular) {
    await tx`update open_finance.vinculos set external_id = ${r.para}, data = ${r.data}, nome = ${r.nome} where external_id = ${r.de}`;
  }
  for (const a of plano.atualizar) {
    if (a.transactionId) {
      await tx`update public.transactions set ${tx(a.campos)}
               where id = ${a.transactionId} and user_id = ${cfg.user_id} and source = 'open_banking'`;
    }
    await tx`update open_finance.vinculos set valor = ${a.valor}, data = ${a.data} where external_id = ${a.externalId}`;
  }
  for (const r of plano.reclassificar) {
    const categoria = achar(r.categoria, r.tipo);
    if (!categoria) throw new ErroCarga("categoria_inexistente");
    await tx`update public.transactions set type = ${r.tipo}, category_id = ${categoria}, description = ${r.descricao}
             where id = ${r.transactionId} and user_id = ${cfg.user_id} and source = 'open_banking'
               and account_id = ${cfg.conta_corrente}
               and type = ${r.antes.tipo} and description = ${r.antes.descricao}`;
  }
}

async function carregar(sql: any, cfg: any, custodias: any[]) {
  const inicio = [dia(cfg.corte), menosDias(JANELA_DIAS)].sort().at(-1)!;
  const banco = await ler(cfg, inicio);
  const { corretoras, semLeitura } = await lerCorretoras(custodias, inicio);
  return sql.begin(async (tx: any) => {
    const [{ ok }] = await tx`select pg_try_advisory_xact_lock(hashtext('open_finance_carga')) as ok`;
    if (!ok) throw new ErroCarga("carga_em_andamento");
    // Relê o modo aqui: quem desligou durante a leitura do banco é respeitado.
    const [{ modo }] = await tx`select modo from open_finance.config where id`;
    if (modo === "desligado") return { status: "desligado", modo };
    // Trava antes de ler, em comando separado: a edição feita na tela neste instante
    // ou já aparece na leitura, ou espera a carga acabar. Nenhuma é sobrescrita.
    await tx`select id from public.transactions
              where user_id = ${cfg.user_id} and account_id in (${cfg.conta_corrente}, ${cfg.conta_cartao})
                and greatest(payment_date, due_date) >= ${menosDias(200)}
              order by id for no key update`;
    const linhas = await tx`
      select t.id, case when t.account_id = ${cfg.conta_cartao} then 'cartao' else 'corrente' end as conta,
             t.amount as valor, t.due_date::text, t.payment_date::text, t.description as descricao,
             c.name as categoria, t.type as tipo, t.source, t.status,
             t.installment_current as parcela, t.installment_total as parcelas, t.installment_group as grupo
        from public.transactions t
        left join public.categories c on c.id = t.category_id
       where t.user_id = ${cfg.user_id}
         and t.account_id in (${cfg.conta_corrente}, ${cfg.conta_cartao})
         and greatest(t.payment_date, t.due_date) >= ${menosDias(200)}`;
    const vinculos = await tx`select external_id, transaction_id, conta, data::text, valor, nome
                                from open_finance.vinculos where user_id = ${cfg.user_id}`;
    // O app só cria esta tabela quando a primeira regra é salva.
    const [{ existe }] = await tx`select to_regclass('public.card_category_rules') is not null as existe`;
    const regras = !existe ? [] : await tx`select palavra_chave, category_name from public.card_category_rules
                             where user_id = ${cfg.user_id} order by length(palavra_chave) desc`;
    const plano: any = planejar({
      ...banco, linhas, vinculos, corretoras,
      regrasUsuario: regras.map((r: any) => [r.palavra_chave, r.category_name]),
      config: { ...cfg, corte: inicio, conferido_ate: cfg.conferido_ate ? dia(cfg.conferido_ate) : null },
    });
    const vazio = !plano.contagens.lidas_corrente && !plano.contagens.lidas_cartao;
    const escreve = modo === "gravar" && !plano.travado && !vazio;
    if (escreve) await gravar(tx, cfg, plano);
    const status = vazio ? "vazio" : plano.travado ? "travado" : banco.desatualizado ? "desatualizado" : "ok";
    // Sem gravar, o plano fica guardado para conferência, no esquema fechado.
    const detalhe = escreve ? null : { inserir: plano.inserir, ignorar: plano.ignorar, atualizar: plano.atualizar, reclassificar: plano.reclassificar,
      baixar: plano.vincular.filter((v: any) => v.baixa) };
    return { status, modo, contagens: { ...plano.contagens, corretoras_sem_leitura: semLeitura, conexao: banco.conexao }, atualizado: banco.atualizado, detalhe };
  });
}

// As compras e vendas dos papéis que sumiram, antes da transação para não segurar a trava.
// Papel com leitura que falhou fica fora do resultado: sem prova, nada muda para ele.
async function lerNegocios(sql: any, api: any, cfg: any, c: any, investimentos: any[]) {
  const linhas = await sql`
    select a.id, upper(trim(a.ticker)) as ticker, exists (
      select 1 from public.portfolio_position_snapshots s
       where s.user_id = ${cfg.user_id} and s.asset_id = a.id and s.source_system = 'open_finance'
         and s.source_table in (${c.fonte}, ${"pluggy_" + c.id}) and s.quantity > 0) as com_cotas
      from public.assets a`;
  const papeis = papeisAConferir({ investimentos, mapa: c.mapa,
    ativos: Object.fromEntries(linhas.map((a: any) => [a.ticker, a.id])),
    comCotas: linhas.filter((a: any) => a.com_cotas).map((a: any) => a.id) });
  const negocios: Record<string, any[]> = {}, falhou = new Set<string>();
  for (let n = 0; n < papeis.length; n += 5) {
    await Promise.all(papeis.slice(n, n + 5).map(async (p: any) => {
      try { const lidos = negociosDe(await api.movimentos(p.id)); (negocios[p.asset_id] ??= []).push(...lidos); } catch { falhou.add(p.asset_id); }
    }));
  }
  return Object.fromEntries(Object.entries(negocios).filter(([id]) => !falhou.has(id)));
}

// Uma corretora: posição (foto do dia) e proventos. Só insere e atualiza as
// próprias linhas; nada de outra fonte é alterado.
async function carregarCustodia(sql: any, cfg: any, c: any) {
  const api = pluggy();
  const item = await api.item(c.item_id);
  const atualizado = item.lastUpdatedAt ?? null;
  const investimentos = await api.investimentos(c.item_id);
  const inicio = c.conta_extrato ? [dia(c.inicio_proventos), menosDias(DIAS_PROVENTOS)].sort().at(-1)! : null;
  const transacoes = inicio ? await api.transacoes(c.conta_extrato, inicio, menosDias(0)) : [];
  const negocios = await lerNegocios(sql, api, cfg, c, investimentos);
  return sql.begin(async (tx: any) => {
    const [{ ok }] = await tx`select pg_try_advisory_xact_lock(hashtext('open_finance_carga')) as ok`;
    if (!ok) throw new ErroCarga("carga_em_andamento");
    const [{ modo }] = await tx`select modo from open_finance.custodias where id = ${c.id}`;
    if (modo === "desligado") return { status: "desligado", modo };
    const cadastro = await tx`select id, upper(trim(ticker)) as ticker, name, class from public.assets`;
    const ativos = Object.fromEntries(cadastro.map((a: any) => [a.ticker, a.id]));
    const iguais = registrosIguais(cadastro);
    // A carga antiga desta mesma corretora gravava como pluggy_<id>.
    // Vale a última linha do papel em cada corretora: zerada, foi vendido lá. É
    // a linha do papel, e não a foto inteira: o papel que está em duas sai das
    // duas fotos, e a falta dele não prova venda. Negativo é aluguel tomado: dívida, não cota.
    const outras = await tx`
      select distinct asset_id from (
        select distinct on (corretora, asset_id) asset_id, quantity from (
          select asset_id, quantity, report_date, source_table,
                 regexp_replace(source_table, '^(open_finance|pluggy)_', '') as corretora
            from public.portfolio_position_snapshots
           where user_id = ${cfg.user_id} and source_system = 'open_finance'
             and source_table not in (${c.fonte}, ${"pluggy_" + c.id})
             and report_date >= ${menosDias(DIAS_FOTO_RECENTE)}) s
         order by corretora, asset_id, report_date desc, source_table, quantity desc) u
       where quantity > 0`;
    // A última foto da B3 com o nome da corretora. Rico e XP aparecem lá com o
    // mesmo nome. Papel que também está em outra corretora fica com o total da B3.
    const daB3 = await tx`
      select distinct asset_id, institution from public.portfolio_position_snapshots
       where user_id = ${cfg.user_id} and source_table = 'b3_posicao' and quantity > 0
         and report_date = (select max(report_date) from public.portfolio_position_snapshots
                             where user_id = ${cfg.user_id} and source_table = 'b3_posicao')`;
    const outrasNaB3 = daB3.filter((x: any) => grupoNaB3(x.institution) !== grupoNaB3(c.instituicao));
    // A foto mais nova da B3, de qualquer corretora: decide o papel que sumiu daqui.
    const fotoB3 = await tx`
      select asset_id, asset_type as tipo, quantity > 0 as com_cotas, report_date::text as data from public.portfolio_position_snapshots
       where user_id = ${cfg.user_id} and source_table in ('b3_posicao', 'b3_posicao_detalhada')
         and report_date = (select max(report_date) from public.portfolio_position_snapshots
                             where user_id = ${cfg.user_id} and source_table in ('b3_posicao', 'b3_posicao_detalhada'))`;
    const b3 = fotoB3.length ? { data: fotoB3[0].data, papeis: fotoB3.filter((x: any) => x.com_cotas).map((x: any) => x.asset_id),
      tipos: fotoB3.map((x: any) => x.tipo) } : null;
    // A linha mantida repete as últimas cotas vistas; não conta como vista de novo.
    // fotos: as dos cinco dias até a última com cotas, e a anterior a elas.
    // vendida, encerrada: o zero depois dela foi gravado com prova, de venda ou outra.
    // saida: o primeiro zero gravado depois da última foto com cotas.
    // coberto: a última linha de zero ou mantida depois dela, que ainda vale se o papel voltar.
    // outra: a última foto de outra fonte, se ela ainda mostra o papel.
    const provado = (prova: string) => tx`exists (
        select 1 from public.portfolio_position_snapshots z
         where z.user_id = ${cfg.user_id} and z.asset_id = u.asset_id and z.source_system = 'open_finance' and z.source_table = ${c.fonte}
           and z.quantity = 0 and z.report_date > u.data::date and z.source_id like ${"%-" + prova})`;
    const anteriores = await tx`
      select u.*, (
        select min(z.report_date)::text from public.portfolio_position_snapshots z
         where z.user_id = ${cfg.user_id} and z.asset_id = u.asset_id and z.source_system = 'open_finance'
           and z.source_table = ${c.fonte} and z.quantity = 0 and z.report_date > u.data::date) as saida, (
        select max(z.report_date)::text from public.portfolio_position_snapshots z
         where z.user_id = ${cfg.user_id} and z.asset_id = u.asset_id and z.source_system = 'open_finance'
           and z.source_table = ${c.fonte} and (z.quantity = 0 or z.source_id like '%-mantida') and z.report_date > u.data::date) as coberto, (
        select max(o.report_date)::text from public.portfolio_position_snapshots o
         where o.user_id = ${cfg.user_id} and o.quantity > 0
           and (o.asset_id = u.asset_id or o.asset_id::text in (
             select jsonb_array_elements_text(${tx.json(iguais)}::jsonb -> u.asset_id::text)))
           and o.source_table not in (${c.fonte}, ${"pluggy_" + c.id})
           and o.report_date = (select max(m.report_date) from public.portfolio_position_snapshots m
                                 where m.user_id = o.user_id and m.source_system = o.source_system
                                   and m.source_table = o.source_table)) as outra, (
        select jsonb_agg(jsonb_build_object('data', f.data::text, 'quantidade', f.quantity)) from (
          select m.report_date as data, m.quantity, max(m.report_date) filter (where m.report_date < u.data::date - 5) over () as antes
            from public.portfolio_position_snapshots m
           where m.user_id = ${cfg.user_id} and m.asset_id = u.asset_id and m.source_system = 'open_finance'
             and m.source_table in (${c.fonte}, ${"pluggy_" + c.id}) and coalesce(m.source_id, '') not like '%-mantida'
             and m.quantity > 0 and m.report_date <= u.data::date) f
         where f.data >= coalesce(f.antes, u.data::date - 5)) as fotos,
        ${provado("vendida")} as vendida, ${provado("encerrada")} as encerrada
        from (
        select distinct on (s.asset_id, s.quantity < 0) s.asset_id, a.ticker, s.asset_type as tipo, s.quantity < 0 as tomado, s.report_date::text as data,
               s.quantity as quantidade, s.market_value as valor
          from public.portfolio_position_snapshots s join public.assets a on a.id = s.asset_id
         where s.user_id = ${cfg.user_id} and s.source_system = 'open_finance'
           and s.source_table in (${c.fonte}, ${"pluggy_" + c.id}) and s.quantity <> 0
           and coalesce(s.source_id, '') not like '%-mantida'
         order by s.asset_id, s.quantity < 0, s.report_date desc) u`;
    const posicao = planejarPosicao({ investimentos, ativos, mapa: c.mapa, atualizado, anteriores, iguais, negocios, b3,
      fiis: cadastro.filter((a: any) => a.class === "reit").map((a: any) => a.id),
      emOutraCorretora: [...outras, ...outrasNaB3].map((o: any) => o.asset_id) });
    // Fundo fica com o nome do cadastro: o da corretora muda e a tela classifica por ele.
    for (const l of posicao.linhas) {
      if (l.tipo === "fundo_rf") l.nome = cadastro.find((x: any) => x.id === l.assetId)?.name ?? l.nome;
    }
    const existentes = !inicio ? [] : await tx`
      select d.id, upper(trim(a.ticker)) as ticker, a.name as nome, d.type as tipo, d.payment_date::text as data, d.total_amount as total,
             coalesce(d.external_id like 'open_finance_%', false) as proprio
        from public.dividends d join public.assets a on a.id = d.asset_id
       where d.user_id = ${cfg.user_id} and d.payment_date >= ${inicio}::date - 10`;
    const vistos = await tx`select external_id, dividend_id, data::text, total, quantidade from open_finance.proventos where user_id = ${cfg.user_id}`;
    const sumiveis = !inicio ? [] : await tx`
      select p.external_id, upper(trim(a.ticker)) as ticker, p.tipo, p.data::text, p.total
        from open_finance.proventos p join public.assets a on a.id = p.asset_id
       where p.user_id = ${cfg.user_id} and p.custodia = ${c.id} and p.data >= ${inicio}`;
    const proventos = planejarProventos({ transacoes, existentes, vistos, ativos, sumiveis });
    const contagens = {
      posicoes: posicao.linhas.length, posicoes_encerradas: posicao.encerradas.length, posicoes_mantidas: posicao.mantidas.length, posicoes_sem_cadastro: posicao.semAtivo.length,
      posicoes_em_outra_corretora: posicao.repetidos.length, posicoes_sem_valor: posicao.semValor.length,
      proventos_lidos: proventos.lidos, proventos_novos: proventos.novos.length,
      proventos_conhecidos: proventos.conhecidos.length, proventos_sem_cadastro: proventos.semAtivo.length,
      proventos_nao_lidos: proventos.naoLidos.length, proventos_revinculados: proventos.revincular.length,
      proventos_corrigidos: proventos.corrigir.length, conexao: resumoConexao([item]),
      // O aviso ao dono diz desde quando as cotas mantidas não são vistas.
      ...(posicao.mantidas.length && { mantidas_desde: posicao.mantidas.map((m: any) => m.vistoEm).sort()[0] }),
    };
    const vazio = !posicao.data && !proventos.lidos;
    const escreve = modo === "gravar" && !vazio;
    if (escreve) await gravarCustodia(tx, cfg, c, posicao, proventos);
    // A primeira carga só alcança DIAS_PROVENTOS. O início passa a ser o que ela
    // leu de fato, porque a tela mostra o total "desde" essa data.
    if (escreve && inicio) await tx`update open_finance.custodias set inicio_proventos = ${inicio}
       where id = ${c.id} and inicio_proventos < ${inicio}
         and not exists (select 1 from open_finance.execucoes
                          where carga = ${c.id} and modo = 'gravar' and status in ('ok', 'desatualizado'))`;
    const status = vazio ? "vazio" : !posicao.data || posicao.semValor.length || velho(atualizado) || item.status !== "UPDATED" ? "desatualizado" : "ok";
    const avisos = { posicoes_sem_cadastro: posicao.semAtivo, em_outra_corretora: posicao.repetidos, posicoes_sem_valor: posicao.semValor, posicoes_mantidas: posicao.mantidas,
      proventos_sem_cadastro: proventos.semAtivo, proventos_nao_lidos: proventos.naoLidos };
    const detalhe = !escreve ? { ...avisos, data: posicao.data, posicoes: posicao.linhas,
        proventos_novos: proventos.novos, proventos_conhecidos: proventos.conhecidos }
      : Object.values(avisos).some((a) => a.length) ? avisos : null;
    return { status, modo, contagens, atualizado, detalhe };
  });
}

// O papel que some no mesmo dia em que foi visto continua com a linha de visto: a
// foto do dia é trocada inteira, e como mantida ele perderia as últimas cotas vistas.
const sufixo = (l: any, data: string) => l.tomado ? "-tomado" : l.quantidade === 0 ? (l.vendida ? "-vendida" : "-encerrada")
  : l.mantida && l.vistoEm !== data ? "-mantida" : "";

async function gravarCustodia(tx: any, cfg: any, c: any, posicao: any, proventos: any) {
  const foto = [...posicao.linhas, ...posicao.encerradas, ...posicao.mantidas];
  // Com papel sem valor, a foto de ontem, completa, vale mais que a de hoje furada.
  if (foto.length && !posicao.semValor.length) {
    const linhas = foto.map((l: any) => ({
      user_id: cfg.user_id, portfolio_id: c.portfolio_id, asset_id: l.assetId, report_date: posicao.data,
      quantity: l.quantidade, market_price: l.preco, market_value: l.valor,
      asset_name: l.nome, asset_type: l.tipo, is_loaned: l.tomado, institution: c.instituicao,
      currency: "BRL", country: "BR", source_system: "open_finance", source_table: c.fonte,
      source_id: `${c.fonte}-${l.codigo}${sufixo(l, posicao.data)}`,
    }));
    // A mesma data relida pode ter perdido um papel: a foto é trocada inteira.
    await tx`delete from public.portfolio_position_snapshots
              where user_id = ${cfg.user_id} and portfolio_id = ${c.portfolio_id} and report_date = ${posicao.data}
                and source_system = 'open_finance' and source_table = ${c.fonte}`;
    await tx`insert into public.portfolio_position_snapshots ${tx(linhas)}`;
    // O zero que esta carga gravou sem prova sai da história. Só depois de ler os
    // negócios: com a leitura fora do ar, nada do que já está gravado é apagado.
    for (const m of posicao.mantidas.filter((x: any) => x.lido)) {
      await tx`delete from public.portfolio_position_snapshots
                where user_id = ${cfg.user_id} and portfolio_id = ${c.portfolio_id} and asset_id = ${m.assetId}
                  and source_system = 'open_finance' and source_table = ${c.fonte} and quantity = 0 and report_date > ${m.vistoEm}`;
    }
  }
  // Papel que a foto mais nova da B3 mostra: sem isto, na noite em que não há mais nada
  // a gravar, o zero ou a linha mantida de antes seguiria escondendo a linha da B3.
  if (!posicao.semValor.length) {
    for (const b of posicao.cedidas) {
      await tx`delete from public.portfolio_position_snapshots
                where user_id = ${cfg.user_id} and portfolio_id = ${c.portfolio_id} and asset_id = ${b.assetId}
                  and source_system = 'open_finance' and source_table = ${c.fonte}
                  and ((${b.apagaZero}::boolean and quantity = 0 and report_date > ${b.vistoEm})
                    or (source_id like '%-mantida' and report_date > ${b.dataB3}))`;
    }
  }
  const registro = (p: any, dividend_id: string, decisao: string) => ({
    external_id: p.externalId, user_id: cfg.user_id, custodia: c.id, asset_id: p.assetId, tipo: p.tipo,
    data: p.data, quantidade: p.quantidade, total: p.total, dividend_id, decisao,
  });
  const registros = proventos.conhecidos.map((p: any) => registro(p, p.dividendId, "conhecido"));
  const novos = proventos.novos.map((p: any) => {
    const id = crypto.randomUUID();
    registros.push(registro(p, id, "inserido"));
    return { id, user_id: cfg.user_id, asset_id: p.assetId, type: p.tipo, total_amount: p.total,
      quantity: p.quantidade, amount_per_unit: p.quantidade ? p.total / p.quantidade : null,
      payment_date: p.data, external_id: `${c.fonte}-${p.externalId}` };
  });
  for (const r of proventos.revincular) {
    await tx`update open_finance.proventos set external_id = ${r.para}
              where external_id = ${r.de} and user_id = ${cfg.user_id}`;
  }
  // No app, só a linha que esta carga inseriu e que ainda tem os números de antes:
  // a que o usuário editou, ou que veio de outra fonte, fica como está. O valor por
  // cota é comparado com as casas que a coluna guarda.
  for (const r of proventos.corrigir) {
    await tx`update public.dividends d
                set payment_date = ${r.data}, total_amount = ${r.total}, quantity = coalesce(${r.quantidade}::numeric, d.quantity),
                    amount_per_unit = ${r.total}::numeric / nullif(coalesce(${r.quantidade}::numeric, d.quantity), 0)
               from open_finance.proventos p
              where p.external_id = ${r.externalId} and p.user_id = ${cfg.user_id} and p.decisao = 'inserido'
                and d.id = p.dividend_id and d.payment_date = ${r.antes.data} and d.total_amount = ${r.antes.total}
                and d.quantity is not distinct from p.quantidade
                and round(d.amount_per_unit, 6) is not distinct from round(p.total / nullif(p.quantidade, 0), 6)`;
    await tx`update open_finance.proventos
                set data = ${r.data}, total = ${r.total}, quantidade = coalesce(${r.quantidade}::numeric, quantidade)
              where external_id = ${r.externalId} and user_id = ${cfg.user_id}`;
  }
  if (novos.length) await tx`insert into public.dividends ${tx(novos)}`;
  if (registros.length) await tx`insert into open_finance.proventos ${tx(registros)}`;
}

// Do Postgres sai só o SQLSTATE: a mensagem pode citar a linha.
const falha = (modo: string, e: any) => ({
  status: "erro", modo, erro: e instanceof ErroCarga ? e.codigo : `interno_${e?.code ?? e?.name ?? "?"}`,
  detalhe: e instanceof ErroCarga ? (e as any).detalhe : null,
});

Deno.serve(async (req: Request) => {
  const token = req.headers.get("x-carga-token") ?? "";
  if (req.method !== "POST" || !/^[0-9a-f]{64}$/.test(token)) return json({ erro: "nao_autorizado" }, 401);
  const sql = postgres(Deno.env.get("SUPABASE_DB_URL")!, { max: 1, idle_timeout: 5, connect_timeout: 15 });
  try {
    const [segredo] = await sql`select decrypted_secret as v from vault.decrypted_secrets where name = 'open_finance_token'`;
    if (!segredo?.v || !(await mesmoToken(token, segredo.v))) return json({ erro: "nao_autorizado" }, 401);
    const [cfg] = await sql`select *, corte::text, conferido_ate::text from open_finance.config where id`;
    if (!cfg) return json({ status: "desligado" });
    const custodias = await sql`select *, inicio_proventos::text from open_finance.custodias
                                 where modo <> 'desligado' order by id`;
    // Cada carga na sua transação e na sua linha: uma que falha não segura a outra.
    const cargas: [string, string, () => Promise<any>][] = [
      ...(cfg.modo === "desligado" ? [] : [["contas", cfg.modo, () => carregar(sql, cfg, custodias)] as any]),
      ...custodias.map((c: any) => [c.id, c.modo, () => carregarCustodia(sql, cfg, c)] as any),
    ];
    const resposta: Record<string, unknown> = {};
    for (const [carga, modo, rodar] of cargas) {
      const r: any = await rodar().catch((e: any) => falha(modo, e));
      await sql`insert into open_finance.execucoes (carga, modo, status, erro, contagens, banco_atualizado_em, detalhe)
                values (${carga}, ${r.modo}, ${r.status}, ${r.erro ?? null}, ${sql.json(r.contagens ?? {})},
                        ${r.atualizado ?? null}, ${r.detalhe ? sql.json(r.detalhe) : null})`;
      const { detalhe: _, ...publico } = r;
      resposta[carga] = publico;
    }
    console.log(JSON.stringify(resposta));
    const erro = Object.values(resposta).some((r: any) => r.status === "erro");
    return json(cargas.length ? resposta : { status: "desligado" }, erro ? 500 : 200);
  } catch {
    console.error("falha_no_banco");
    return json({ erro: "falha_no_banco" }, 500);
  } finally {
    await sql.end({ timeout: 5 });
  }
});
