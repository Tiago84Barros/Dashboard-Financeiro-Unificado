# App4 web, etapa 3d: Controle Financeiro, aba Cartão de Crédito (só leitura)

Data: 2026-12-11. Segue `docs/app4_web_nova_tela.md`, o desenho geral
`2026-12-08-app4-web-migracao-design.md` e o da etapa 3c
(`2026-12-10-app4-web-etapa3c-controle-financeiro-tabelas-design.md`).

## Escopo

- Entra: a aba **💳 Cartão de Crédito** em leitura, com o que o Streamlit monta
  em `_tab_cartao`:
  1. **Filtros**: Ano, Mês de referência, Final do cartão, Categoria, Tipo de
     lançamento, busca na descrição, "Apenas parceladas", Valor mínimo.
  2. **Resumo executivo**: 8 KPIs (Total de compras reais, Total líquido da
     fatura, Ticket médio, Maior compra, Compras parceladas, Tarifas e
     encargos, Estornos, Categoria dominante).
  3. **Gráficos principais**: rosca de categorias (top 6 + "Outros"), barras das
     categorias que mais pesaram (top 10), barras dos maiores estabelecimentos
     (top 10).
  4. **Compras parceladas**: barras do pendente estimado (top 10), tabela
     (12 linhas), projeção das faturas futuras (até 6 meses) em barras e tabela.
  5. **Tarifas, estornos e pagamentos**: barras por tipo e tabela (20 linhas).
  6. **Evolução mensal** das compras (só com 2 meses ou mais).
  7. **Tabela detalhada de lançamentos** (leitura).
  8. **Insights automáticos** (até 5).
- Fica no Streamlit (a aba web avisa): o painel "🏷️ N lançamento(s) a
  categorizar" (grava), "✏️ Editar lançamentos" (grava) e o **Analista
  Financeiro do Cartão** (chat de IA, etapa 8). A aba web mostra só a contagem
  de lançamentos "A revisar", sem editar.
- Sem fatura importada o Streamlit mostra "Importe uma fatura em Configurações >
  Fatura do Cartão…". A aba web mostra o mesmo texto.

## Regras que saem da view para `core/cartao_credito.py`

Hoje vivem em `views/controle_financeiro.py` (linhas 2172–2790), presas ao
Streamlit só pela importação do arquivo. Vão **sem mudar de conta** para um
módulo novo, sem Streamlit, **com o mesmo nome menos o `_` inicial** (ex.:
`_card_rows_dataframe` → `card_rows_dataframe`). A view importa cada uma sob o
nome antigo (`from core.cartao_credito import card_rows_dataframe as
_card_rows_dataframe`), então o corpo da view não muda e os testes que já
importam da view seguem valendo. Uma função única, sem cópia (regra dos gêmeos).

| Grupo | Movido verbatim |
|---|---|
| Constantes | `CC_FEE_TERMS`, `CC_PAYMENT_TERMS`, `CC_REFUND_TERMS`, `CC_MERCHANT_PREFIXES`, `CC_MERCHANT_SUFFIXES`, `CC_IMPORTED_SOURCES`, `SUBSCRIPTION_BRANDS` |
| Texto | `is_credit_card_invoice_source`, `norm_ui_text`, `to_timestamp`, `extract_card_final`, `clean_card_description`, `normalize_merchant_name`, `best_merchant_label` |
| Classificação | `classify_card_movement`, `movement_invoice_value`, `annotate_card_recurrence` |
| Tabela base | `card_rows_dataframe` |
| Filtro | `apply_card_filters` |
| Análises | `prepare_category_analysis`, `prepare_merchant_analysis`, `prepare_recurring_analysis`, `prepare_future_invoice_projection`, `prepare_installment_analysis`, `prepare_non_consumption`, `summary_credit_card` |

`subscription_brand`, `prepare_subscriptions` e `prepare_annual_card_totals`
só alimentam o chat; ficam na view (etapa 8).

**Duas funções novas** (extraídas de código da view, a view passa a chamá-las):

- `padrao_ano_mes(df, ano_ref, mes_ref) -> (ano_padrao, mes_padrao)`: a regra de
  ano/mês padrão que hoje mora dentro de `_render_card_filters` (ano de
  referência se existe nos dados, senão o mais recente; mês de referência se
  existe nesse ano, senão o último mês com lançamento).
- `insights_cartao(df, projection_df, escapar=str) -> list[tuple[str, str]]`: a
  lista `(nível, texto)` que `_render_credit_card_insights` monta hoje (até 5;
  níveis `info`/`warning`/`success`). `escapar` é aplicado aos nomes que entram
  no texto: a view passa `_safe` (igual a hoje), a API usa o padrão `str` (texto
  cru no JSON). O desenho (`st.warning` etc.) continua na view.

Leitor estrito: `get_transacoes_cartao_credito_estrito()` em `core/controle.py`
(mesma consulta; a falha sobe). O `get_transacoes_cartao_credito` atual passa a
chamá-lo dentro do `try`; no modo mock continua `[]` nos dois.

## API (só GET, 127.0.0.1)

`GET /api/controle-financeiro/cartao?ref_ano=&ref_mes=&ano=&mes=&final=&categoria=&tipo=&texto=&parceladas=&valor_minimo=`

- `ref_ano` (2000–2100) e `ref_mes` (1–12): o mês escolhido no topo da tela;
  só servem para o ano/mês padrão dos filtros, como `selected_year`/
  `selected_month` na view. Obrigatórios, 422 fora da faixa.
- `ano`: ausente = padrão (ref_ano se há lançamento nele, senão o ano mais
  recente); `todos` = sem filtro; inteiro 2000–2100.
- `mes`: ausente = padrão (ref_mes se existe no ano, senão o último mês com
  lançamento); `todos` = sem filtro; 1–12.
- `final`, `categoria` (padrão "Todos"/"Todas"), `tipo` (Todos, compra, tarifa,
  estorno, pagamento, ajuste; outro valor vale "Todos", sem 422), `texto` (até 200 caracteres),
  `parceladas` (bool), `valor_minimo` (≥ 0, padrão 0).
- Valor de `final`/`categoria` fora das opções cai em "Todos"/"Todas" (como o
  `selectbox`). O JSON devolve os filtros de fato aplicados.

Resposta (números crus, datas ISO; formato só no front):

- `meta`: `fonte_rotulo`, `fonte_tom` (selo da fonte, como as outras telas);
- `vazio`: `true` se não há lançamento de fatura (a tela mostra o aviso de
  importar). Em modo mock o leitor devolve `[]`, então `vazio: true` com
  `fonte` mock;
- `a_revisar`: quantos lançamentos estão com categoria "A revisar" (todos os
  lançamentos, não só o filtro, como a view);
- `filtros` aplicados e `opcoes` `{anos, meses, finais, categorias, tipos}`;
- `sem_resultado`: `true` se o filtro não achou nada (a tela mostra "Nenhum
  lançamento encontrado para os filtros selecionados.");
- `kpis`: os 8 do resumo, cada um `{valor, descricao, tom}` (`descricao` e `tom`
  decididos no Python, igual à view: tom `negativo` em compras reais, líquido
  `negativo` se ≥ 0 e `positivo` se < 0, estornos `positivo`, tarifas `alerta`,
  maior compra `alerta`, demais `info`/neutro); `maior_compra` leva também o
  estabelecimento;
- `categorias`: `[{categoria, total, transacoes, ticket_medio, pct}]` (todas, em
  ordem; o front corta rosca e barras);
- `estabelecimentos`: top 10 `[{estabelecimento, categoria, total, transacoes,
  maior, pct, recorrencia, meses_recorrentes}]`;
- `parcelas`: `{linhas (top 12 por pendente), grafico (top 10), projecao
  [{mes, ano_mes, valor, parcelas}]}`;
- `fora_do_consumo`: `{por_tipo [{tipo, total}], linhas (top 20)}`;
- `evolucao`: `[{ano_mes, rotulo, total}]` (vazio se menos de 2 meses; a tela
  mostra "Ainda não há meses suficientes para comparar a evolução.");
- `lancamentos`: `{linhas, total, limite}`, ordenados por vencimento e compra
  (mais novos primeiro), no máximo 500 linhas `{id, vencimento, compra, final,
  tipo, descricao, categoria, parcela, recorrencia, valor_fatura, origem}`;
- `insights`: `[{tom, texto}]`, até 5, tom `info`/`alerta`/`positivo`;
- `avisos`.

Falha da leitura dos lançamentos do cartão → `TelaIndisponivel` (503, mensagem
fixa), nunca tabela vazia. A rota só **lê** (SELECT).

`/base` marca `cartao_credito` como `disponivel` (`SECOES`).

## Front

`web/src/telas/controle_financeiro/Cartao.tsx` e pequenos componentes ao lado
(`CartaoResumo`, `CartaoGraficos`, `CartaoParcelas`, `CartaoForaConsumo`,
`CartaoLancamentos`), com testes. Filtros na URL com prefixo `c_` (`c_ano`,
`c_mes`, `c_final`, `c_cat`, `c_tipo`, `c_busca`, `c_parc`, `c_min`); o padrão
de cada seletor vem da resposta, então a URL guarda só o que o usuário mudou.
Usa `KpiCard`, `Secao`, `GraficoPizza`, `GraficoBarras` (horizontal),
`GraficoLinha`, `Tabela`, `FiltroSelecao`, `FiltroBusca`, `FiltroMarca`,
`CarregaDados`, `Avisos`, `SeloFonte`. Entra no kit só o que faltar (campo
numérico para o valor mínimo). `Tela.tsx::conteudoSecao` ganha
`cartao_credito`.

## Conferência e Configurações

- Tabela da aba em `docs/app4_web_conferencia.md`, em branco, sem valores reais.
- Teste de equivalência: a API devolve os mesmos números que as funções da
  view (que agora são as do `core`), com a mesma fatura sintética.
- As três abas de Configurações **não mudam**: o menu oficial segue o
  Streamlit. O PR diz isso.
- Repositório público: só dados sintéticos.

## Limites aceitos

- A API lê sem o cache de 60 s do Streamlit (`user_cache_data(ttl=60)`).
- A tabela detalhada corta em 500 linhas (o Streamlit mostra todas); a tela
  diz "Exibindo 500 de N".
- "A revisar", edição e chat ficam no Streamlit até a etapa de escrita e a 8.
- `_prepare_subscriptions`/`_prepare_annual_card_totals` só alimentam o chat;
  não entram nesta etapa (o chat é a etapa 8) e ficam na view.
