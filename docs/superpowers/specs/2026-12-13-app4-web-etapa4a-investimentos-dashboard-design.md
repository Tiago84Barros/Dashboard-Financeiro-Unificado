# App4 web, etapa 4a: Investimentos, cabeçalho e aba Dashboard (só leitura)

Data: 2026-12-13. Segue `docs/app4_web_nova_tela.md`, o desenho geral
`2026-12-08-app4-web-migracao-design.md` e o da etapa 3e
(`2026-12-12-app4-web-etapa3e-controle-financeiro-ipca-pessoal-v2-design.md`).

## Escopo

- Entra a tela **📈 Investimentos** no menu web, em leitura, com:
  1. **Cabeçalho** de `views/investimentos.py::render`: título, legenda,
     metadados (Referência, Cotações, Fonte), os três selos (fonte, cotações
     atuais/antigas, número de proventos) e os avisos da carteira.
  2. **Barra de abas** com as cinco abas do Streamlit (Dashboard, Histórico,
     Análise, Inteligência dos Ativos com 🧠/🔒, Imposto de Renda). Só a
     Dashboard tem conteúdo; as outras dizem "Esta seção ainda está no
     Streamlit.".
  3. **Aba Dashboard, primeira metade** (`_tab_dashboard` até antes de
     "🌐 Cenário Macroeconômico"):
     - linha 1, 4 KPIs: Patrimônio Total, BR Brasil (título verbatim do
       Streamlit), Exterior, Resultado de Mercado;
     - linha 2, 3 KPIs: Renda Recebida (12M), Dividend Yield (12M), Nº de
       Ativos;
     - "🗂️ Visão Geral": 🌐 Estado da Carteira e 📐 Evolução Patrimonial;
     - "🎯 Análise de Risco": 🎯 Radar de Risco e ✅ Ações Sugeridas;
     - "🟠 Distribuição do Portfólio": rosca por tipo e barras por tipo.
- Fica para a etapa 4b: Cenário Macroeconômico, Dependências e Correlação (o
  resto da aba Dashboard). A web mostra, no fim da aba, "Cenário
  macroeconômico, dependências e correlação ainda estão no Streamlit.".
- Fica para 4c–4e e depois: Histórico, Análise, Imposto de Renda e
  Inteligência dos Ativos.

## Fonte e identidade

As mesmas leituras do Streamlit, do mesmo usuário (o contexto de usuário que
o Dashboard Geral web já usa):

| Fonte | Leitor | Falha |
|---|---|---|
| Carteira | `core.investimentos.get_carteira()` | `data_source == "error"` → `TelaIndisponivel` (503) nas duas rotas. O Streamlit mostra erro e para. |
| Proventos | `core.proventos.get_proventos()` | `data_source == "error"` → aviso "Proventos indisponíveis no momento." (texto do Streamlit). Renda 12M e DY viram `None`. |
| Evolução patrimonial | `core.investimentos.get_evolucao_patrimonial()` | `data_source == "error"` → aviso de fonte e segue para o fluxo de caixa, como o Streamlit. |
| Fluxo de caixa mensal | `core.investimentos.get_cashflow_mensal_estrito()` | exceção → aviso de fonte; série vazia. |
| Liberação da Inteligência | `core.estrategia.portao.verificar()` | já falha fechada (🔒). Só define o rótulo da aba. |

O leitor que trata exceção **e** `data_source` de erro é o `_ler` de
`api/dashboard_payload.py`. Ele sobe para `api/comum.py` como
`ler_fonte_verificada` (função única, mesmo corpo); o Dashboard Geral passa a
importá-lo. Com `padrao=None`, devolver `None` quer dizer "a fonte falhou". A
carteira não passa por ele: exceção ou `data_source == "error"` levantam
`TelaIndisponivel` direto.

Renda e DY como `None` com proventos em erro é correção de defeito (o
Streamlit mostrava R$ 0,00 e 0,00% como se fossem dado). A regra mora no core
e a view passa a mostrar "—" no mesmo caso.

## Regras que saem da view para `core/investimentos_painel.py`

Módulo novo, sem Streamlit. A view passa a importar (regra dos gêmeos). Os
nomes antigos da view continuam existindo como alias, porque testes e outros
trechos da view os usam.

| Função | Origem |
|---|---|
| `kpis_dashboard(carteira, proventos, proventos_ok)` | contas do início de `_tab_dashboard` (total, br, ext, resultado, rentab, pct_br, pct_ext, renda_12m, dy, n_efetivo) |
| `estado_carteira(carteira, n_efetivo, pct_ext)` → `(itens, aviso)` | `_estado_carteira`; o `aviso_lacuna` vira texto devolvido, e a view chama `aviso_lacuna` com ele (mesmo `codigo`) |
| `acoes_sugeridas(carteira, n_efetivo, dy)` | `_acoes_sugeridas`; devolve `tom` (`info`, `alerta`, `neutro`, `positivo`) no lugar da cor; a view traduz tom → cor |
| `radar_risco(carteira, n_efetivo, pct_ext)` | as cinco notas de `_fig_radar` |
| `evolucao_por_fluxo(cashflow, total_atual)` | a conta de `_fig_evolucao` |
| `rotulo_cotacao_viva(cv, agora)` | `_rotulo_cotacao_viva`, com `agora` explícito |
| `selo_cotacoes(carteira)` → `(rotulo, tom)` | regra do segundo selo de `render` |
| `rotulo_aba_inteligencia(disponivel)` | `views.inteligencia_ativos.rotulo_aba` (que passa a delegar) |

Atenção, regras que parecem gêmeas e não são (ficam como estão, com
comentário): o Estado da Carteira pega a primeira classe com `"FII" in nome or
"fii" in nome.lower()`; o Radar pega a primeira classe com `"FII" in nome`
(sem a busca em minúsculas). Não há registro de que a
diferença seja intencional; a etapa preserva as duas e registra no PR, sem
mudar número.

`_calc_n_efetivo`, `_split_br_ext` e `_is_exterior_position` da view são
cópias de `core/dashboard_geral_calc.py`. Passam a ser import de lá. Diferença
a verificar com teste: o core usa `or 0` (campo `None` vira 0) e a view
indexava direto (campo `None` dava erro). Para posição válida o resultado é o
mesmo; o teste de equivalência prova isso.

## API

`api/investimentos_payload.py` + roteador `api/telas/investimentos.py`
(entra em `api.main.ROTEADORES`). Só `GET`.

### `GET /api/investimentos/base`

```json
{
  "meta": {
    "referencia": "2026-12-05" | null,
    "cotacoes": "Fechamento gravado",
    "fonte_rotulo": "Dados reais" | "Modo mock",
    "fonte_tom": "positivo" | "alerta"
  },
  "selos": [
    {"rotulo": "Dados reais", "tom": "positivo"},
    {"rotulo": "Cotações atuais 3/4", "tom": "positivo"},
    {"rotulo": "12 proventos", "tom": null}
  ],
  "abas": [
    {"id": "dashboard", "rotulo": "📊 Dashboard", "disponivel": true},
    {"id": "historico", "rotulo": "📈 Histórico", "disponivel": false},
    {"id": "analise", "rotulo": "🔍 Análise", "disponivel": false},
    {"id": "inteligencia", "rotulo": "🔒 Inteligência dos Ativos", "disponivel": false},
    {"id": "imposto_renda", "rotulo": "🧾 Imposto de Renda", "disponivel": false}
  ],
  "avisos": ["..."]
}
```

Tons do Streamlit → web: `sucesso` → `positivo`, `alerta` → `alerta`,
`neutro` → `null` (selo sem cor).

### `GET /api/investimentos/dashboard`

```json
{
  "kpis": [
    {"id": "patrimonio", "titulo": "Patrimônio Total", "valor": 1000.0, "formato": "moeda", "detalhe": "4 posições ativas", "tom": "texto"},
    ...
  ],
  "estado": {"itens": [{"tipo": "positivo", "titulo": "POSITIVO", "texto": "..."}], "aviso": null},
  "evolucao": {"tipo": "snapshots" | "fluxo" | "vazio", "nota": "...", "serie": [...]},
  "radar": {"eixos": [{"rotulo": "Concentração Ativo Individual", "nota": 4.2}, ...], "legenda": "0 = mínimo · 10 = máximo para cada dimensão"},
  "acoes": [{"tag": "📋", "titulo": "...", "texto": "...", "tom": "info"}],
  "distribuicao": [{"nome": "Ações", "valor": 500.0, "cor": "#..."}],
  "avisos": ["..."]
}
```

- KPIs vão com valor **cru** e `formato` (`moeda`, `moeda_sinal`,
  `percentual`, `inteiro`); o front formata. Valor `None` aparece como "—".
- Tons dos KPIs: `texto` (cor do texto), `positivo`, `info`, `negativo`,
  `neutro` (cinza), `alerta`, `invest` (roxo). O front ganha `texto`,
  `neutro` e `invest` no tipo `Tom`, com as variáveis CSS correspondentes.
- `evolucao.serie`:
  - `snapshots`: `{rotulo, mercado, investido, proventos}` (proventos =
    `valor_com_dividendos − valor_mercado`, `None` se faltar um dos dois;
    `investido` pode ser `None`);
  - `fluxo`: `{rotulo, valor}`;
  - `vazio`: `[]`, nota "Sem dados de fluxo de caixa.".
- Notas da evolução: verbatim do Streamlit (negociações, snapshots XP, fluxo
  de caixa).

## Front

`web/src/telas/investimentos/`: `api.ts`, `tipos.ts`, `Tela.tsx` (cabeçalho +
`Abas` + aviso de só leitura), `Dashboard.tsx` e testes. `registro.ts` liga o
componente na entrada `investimentos` que já existe.

Kit novo: `GraficoRadar` (Recharts `RadarChart`, escala 0–10, com teste).

## Testes e conferência

- Core: cada função contra a view antiga em casos sintéticos (equivalência),
  e os limites (n_efetivo 5 e 10, classe 40%, DY 3%, rentab 0, total 0).
- Payload: estados (real, mock, carteira em erro → 503, proventos em erro,
  evolução em erro, fluxo em erro).
- HTTP: as duas rotas respondem; 503 com a carteira em erro; só `GET`.
- Front: tela, abas, KPIs, estado com aviso, evolução nos três tipos, radar,
  ações, distribuição vazia e cheia.
- Só dado sintético. Nada de carteira real em teste, PR ou print.
- As três abas de Configurações não mudam: o menu oficial continua sendo o
  do Streamlit.
- Conferência lado a lado: tabela nova "Investimentos" em
  `docs/app4_web_conferencia.md`, em branco.

## Layout

Liberdades usadas (registradas em `docs/app4_web_conferencia.md`):

- KPIs em grade responsiva (4 + 3 no desktop, empilham no celular).
- Estado da Carteira e Ações Sugeridas como listas de cartões com cor do tom.
- Rosca e barras lado a lado; no celular, uma embaixo da outra.
- Aviso de só leitura no topo, como no Controle Financeiro.
