// Carga diária do Open Finance, dentro do Supabase.
//
// pg_cron -> open_finance.disparar() -> esta função -> Pluggy -> public.transactions
//
// Regras em nucleo.mjs (testadas no CI). Aqui só há entrada e saída. Resposta e
// console levam contagens e códigos, nunca descrição, valor ou número de conta.
import postgres from "npm:postgres@3.4.5";
import { dia, escolherContas, planejar, REVISAR } from "./nucleo.mjs";
import { clientePluggy, ErroCarga } from "./pluggy.mjs";

const JANELA_DIAS = 60;
const HORAS_DESATUALIZADO = 36;

const json = (corpo: unknown, status = 200) =>
  new Response(JSON.stringify(corpo), { status, headers: { "content-type": "application/json" } });
const menosDias = (n: number) => dia(new Date(Date.now() - n * 86_400_000));

async function mesmoToken(a: string, b: string) {
  const h = async (s: string) => new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));
  const [x, y] = [await h(a), await h(b)];
  return x.reduce((dif, v, i) => dif | (v ^ y[i]), 0) === 0;
}

async function ler(cfg: any, inicio: string) {
  const clientId = Deno.env.get("PLUGGY_CLIENT_ID")?.trim();
  const clientSecret = Deno.env.get("PLUGGY_CLIENT_SECRET")?.trim();
  if (!clientId || !clientSecret) throw new ErroCarga("falta_credencial");
  if (!cfg.item_ids?.length) throw new ErroCarga("falta_item");
  const api = clientePluggy({ clientId, clientSecret });
  const contas: any[] = [];
  let atualizado: string | null = null, saudavel = true;
  for (const id of cfg.item_ids) {
    const item = await api.item(id);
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
  const velho = !atualizado || Date.now() - Date.parse(atualizado) > HORAS_DESATUALIZADO * 3_600_000;
  return { corrente, cartao, atualizado, desatualizado: velho || !saudavel };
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
}

async function carregar(sql: any, cfg: any) {
  const inicio = [dia(cfg.corte), menosDias(JANELA_DIAS)].sort().at(-1)!;
  const banco = await ler(cfg, inicio);
  return sql.begin(async (tx: any) => {
    const [{ ok }] = await tx`select pg_try_advisory_xact_lock(hashtext('open_finance_carga')) as ok`;
    if (!ok) throw new ErroCarga("carga_em_andamento");
    // Relê o modo aqui: quem desligou durante a leitura do banco é respeitado.
    const [{ modo }] = await tx`select modo from open_finance.config where id`;
    if (modo === "desligado") return { status: "desligado", modo };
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
      ...banco, linhas, vinculos,
      regrasUsuario: regras.map((r: any) => [r.palavra_chave, r.category_name]),
      config: { ...cfg, corte: inicio, conferido_ate: cfg.conferido_ate ? dia(cfg.conferido_ate) : null },
    });
    const vazio = !plano.contagens.lidas_corrente && !plano.contagens.lidas_cartao;
    const escreve = modo === "gravar" && !plano.travado && !vazio;
    if (escreve) await gravar(tx, cfg, plano);
    const status = vazio ? "vazio" : plano.travado ? "travado" : banco.desatualizado ? "desatualizado" : "ok";
    // Sem gravar, o plano fica guardado para conferência, no esquema fechado.
    const detalhe = escreve ? null : { inserir: plano.inserir, ignorar: plano.ignorar, atualizar: plano.atualizar,
      baixar: plano.vincular.filter((v: any) => v.baixa) };
    return { status, modo, contagens: plano.contagens, atualizado: banco.atualizado, detalhe };
  });
}

Deno.serve(async (req: Request) => {
  const token = req.headers.get("x-carga-token") ?? "";
  if (req.method !== "POST" || !/^[0-9a-f]{64}$/.test(token)) return json({ erro: "nao_autorizado" }, 401);
  const sql = postgres(Deno.env.get("SUPABASE_DB_URL")!, { max: 1, idle_timeout: 5, connect_timeout: 15 });
  try {
    const [segredo] = await sql`select decrypted_secret as v from vault.decrypted_secrets where name = 'open_finance_token'`;
    if (!segredo?.v || !(await mesmoToken(token, segredo.v))) return json({ erro: "nao_autorizado" }, 401);
    const [cfg] = await sql`select *, corte::text, conferido_ate::text from open_finance.config where id`;
    if (!cfg || cfg.modo === "desligado") return json({ status: "desligado" });
    let r: any;
    try {
      r = await carregar(sql, cfg);
    } catch (e: any) {
      // Do Postgres sai só o SQLSTATE: a mensagem pode citar a linha.
      r = { status: "erro", modo: cfg.modo, erro: e instanceof ErroCarga ? e.codigo : `interno_${e?.code ?? e?.name ?? "?"}`,
        detalhe: e instanceof ErroCarga ? (e as any).detalhe : null };
    }
    await sql`insert into open_finance.execucoes (modo, status, erro, contagens, banco_atualizado_em, detalhe)
              values (${r.modo}, ${r.status}, ${r.erro ?? null}, ${sql.json(r.contagens ?? {})},
                      ${r.atualizado ?? null}, ${r.detalhe ? sql.json(r.detalhe) : null})`;
    const { detalhe: _, ...publico } = r;
    console.log(JSON.stringify(publico));
    return json(publico, r.status === "erro" ? 500 : 200);
  } catch {
    console.error("falha_no_banco");
    return json({ erro: "falha_no_banco" }, 500);
  } finally {
    await sql.end({ timeout: 5 });
  }
});
