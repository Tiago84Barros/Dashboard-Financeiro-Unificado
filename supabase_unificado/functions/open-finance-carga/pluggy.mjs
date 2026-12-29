// Cliente só leitura da Pluggy: porte de core/open_finance/pluggy.py.
// Erro carrega só um código curto; nunca segredo, texto da resposta ou dado.
const BASE = "https://api.pluggy.ai";
const REPETE = new Set([429, 500, 502, 503, 504]);
const MAX_PAGINAS = 50;

export class ErroCarga extends Error {
  constructor(codigo) { super(codigo); this.codigo = codigo; }
}

// Estado da conexão para o alerta do app: o pior estado e o vencimento mais
// próximo. Só códigos e data; campo que a Pluggy não mandar fica nulo.
// Conexão que pede ação do dono vem antes da que só está atualizando.
const gravidade = (s) => (["LOGIN_ERROR", "WAITING_USER_INPUT"].includes(s) ? 3
  : s === "UPDATED" ? 0 : s === "UPDATING" ? 1 : 2);
export function resumoConexao(itens) {
  const vencimentos = itens.map((i) => i.consentExpiresAt).filter(Boolean).sort();
  const estados = itens.map((i) => i.status).sort((a, b) => gravidade(b) - gravidade(a));
  return {
    status: estados[0] ?? null,
    consentimento_ate: vencimentos[0] ?? null,
  };
}

export function clientePluggy({ clientId, clientSecret, fetch = globalThis.fetch,
  dormir = (ms) => new Promise((r) => setTimeout(r, ms)) }) {
  let chave = null;

  async function chamar(url, init) {
    for (let n = 1; ; n++) {
      let r = null;
      try { r = await fetch(url, { ...init, signal: AbortSignal.timeout(30_000) }); } catch { /* rede */ }
      if (r && !REPETE.has(r.status)) return r;
      await r?.body?.cancel?.();
      if (n === 4) throw new ErroCarga(r ? `pluggy_http_${r.status}` : "pluggy_rede");
      const espera = Number(r?.headers.get("retry-after"));
      await dormir(Math.min(espera > 0 ? espera * 1000 : 1000 * 2 ** (n - 1), 20_000));
    }
  }

  async function autenticar() {
    const r = await chamar(`${BASE}/auth`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ clientId, clientSecret }),
    });
    if (!r.ok) throw new ErroCarga("pluggy_credencial_recusada");
    chave = (await r.json()).apiKey;
    if (!chave) throw new ErroCarga("pluggy_sem_chave");
  }

  async function get(caminho) {
    if (!chave) await autenticar();
    for (let n = 1; ; n++) {
      const r = await chamar(BASE + caminho, { headers: { "X-API-KEY": chave } });
      if (r.ok) return r.json();
      if ((r.status === 401 || r.status === 403) && n === 1) { await autenticar(); continue; }
      throw new ErroCarga(`pluggy_http_${r.status}`);
    }
  }

  async function paginas(caminho) {
    const tudo = [];
    for (let n = 1; n <= MAX_PAGINAS; n++) {
      const p = await get(`${caminho}&page=${n}`);
      if (!Array.isArray(p.results)) throw new ErroCarga("pluggy_formato");
      tudo.push(...p.results);
      if (n >= (Number(p.totalPages) || 1)) return tudo;
    }
    throw new ErroCarga("pluggy_paginacao");
  }

  return {
    item: (id) => get(`/items/${encodeURIComponent(id)}`),
    contas: (id) => paginas(`/accounts?itemId=${encodeURIComponent(id)}`),
    investimentos: (id) => paginas(`/investments?itemId=${encodeURIComponent(id)}`),
    movimentos: (id) => paginas(`/investments/${encodeURIComponent(id)}/transactions?pageSize=100`),
    async transacoes(conta, de, ate) {
      const tudo = [], vistas = new Set();
      let q = `?accountId=${encodeURIComponent(conta)}&dateFrom=${de}&dateTo=${ate}`;
      while (q) {
        if (vistas.has(q) || vistas.size >= MAX_PAGINAS) throw new ErroCarga("pluggy_paginacao");
        vistas.add(q);
        const p = await get(`/v2/transactions${q}`);
        // Resposta fora do formato não pode passar por "nenhum gasto".
        if (!Array.isArray(p.results)) throw new ErroCarga("pluggy_formato");
        tudo.push(...p.results);
        q = p.next ? (p.next.startsWith("?") ? p.next : `?${p.next}`) : null;
      }
      return tudo;
    },
  };
}
