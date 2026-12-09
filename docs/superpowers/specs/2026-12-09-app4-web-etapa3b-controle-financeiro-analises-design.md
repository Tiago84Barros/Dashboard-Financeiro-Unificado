# App4 web, etapa 3b: Controle Financeiro, aba Análises (só leitura)

Data: 2026-12-09. Segue `docs/app4_web_nova_tela.md`, o desenho geral
`2026-12-08-app4-web-migracao-design.md` e o da etapa 3a
(`2026-12-08-app4-web-etapa3a-controle-financeiro-dashboard-design.md`).

## Escopo

- Entra: a aba **📈 Análises** em leitura, com as cinco partes do Streamlit:
  1. quatro KPIs do mês escolhido (Taxa de Poupança, Despesa Média/Dia, Maior
     Categoria, Saldo Acumulado);
  2. distribuição de despesas por categoria no ano (rosca + barras + tabela),
     com seletor de ano;
  3. comparativo ano a ano (barras agrupadas + tabela);
  4. gastos com pagamento de cartão por mês (barras + tabela), com seletor de ano;
  5. evolução do patrimônio investido (barras do ano + linha acumulada + tabela).
- Fica no Streamlit: o **chat "Analista Financeiro Pessoal"** (IA com memória e
  gravação de histórico). Entra com a etapa de escrita/IA. A aba web avisa isso.
- Pendências pequenas da 3a que entram aqui (regra dos gêmeos, view × API):
  - o aporte do mês, achado no histórico, passa a ter uma função só;
  - o texto "Não há lançamentos liquidados em …" e o rótulo/tom do selo de fonte
    passam a ter uma cópia só em `core/`;
  - os tipos do front admitem `null` onde a API pode mandar `null`.

## Regras que saem da view para `core/controle_financeiro_painel.py`

A view passa a importar de lá; API e view chamam as mesmas funções.

| Função | Regra (igual à de hoje na view) |
|---|---|
| `tom_poupanca(taxa, de_caixa_anterior)` | `None` → `info`; de caixa anterior → `alerta`; ≥ 30 → `positivo`; ≥ 15 → `alerta`; senão `negativo` |
| `descricao_poupanca(taxa, saldo, investido, no_teto, de_caixa_anterior)` | texto do cartão de poupança, ou "Sem renda positiva para calcular a taxa." |
| `maior_categoria(cats)` | `{nome, gasto, pct_usado, descricao, tom}`; sem orçamento (`pct_usado` `None`): "{gasto} · sem orçamento cadastrado", tom `info`; ≥ 90 → `negativo`; ≥ 70 → `alerta`; senão `positivo`; sem categorias: "—", "Sem dados." |
| `despesa_media_dia(despesas)` | `despesas / 30` (base de 30 dias, como a tela) |
| `agrupar_categorias_pequenas(cats, min_pct=3.0, max_itens=7)` | movida da view sem mudança |
| `serie_cartao_mensal(dados, ano, hoje)` | todos os meses de jan até o mês atual (ano corrente) ou dez, com 0 onde não houve lançamento; nunca antes do último mês com dado |
| `patrimonio_investido(por_ano, anos)` | por ano: `investimentos` ou `max(0, saldo)`; mais o acumulado |
| `aporte_do_mes(historico, ano, mes)` | `investimentos` do mês no histórico; `0.0` se o mês não está nele |
| `texto_periodo_sem_lancamentos(rotulo)` e `rotulo_fonte(fonte)` | uma cópia dos textos da 3a |

Testes de equivalência: comportamento antigo congelado em tabela.

## API (só GET, 127.0.0.1)

`GET /api/controle-financeiro/analises?ano=&mes=&ano_categorias=&ano_cartao=`
(`ano`, `mes` obrigatórios, 422 fora da faixa; os dois anos opcionais, padrão =
ano mais recente com dado, como o primeiro item do seletor do Streamlit).

Resposta:
- `kpis`: `poupanca`, `despesa_dia`, `maior_categoria`, `saldo` (valor cru, tom, descrição);
- `categorias_ano`: `{ano, anos_disponiveis, itens:[{nome, gasto, pct_total}], grafico:[{nome, gasto}]}`
  (`grafico` já agrupado em "Outros"; `itens` com todas);
- `comparativo`: `{anos:[{ano, receitas, investimentos, despesas}], aviso}` (aviso se o
  histórico anual falhou ou só há 1 ano);
- `cartao`: `{ano, anos_disponiveis, meses:[{mes, rotulo, total}]}`;
- `patrimonio`: `[{ano, investido, acumulado}]`;
- `avisos`.

Fontes: `get_controle` (base; falha → `TelaIndisponivel` 503), `get_historico_anual`
(falha vem como `data_source = "real_error"` → aviso e blocos vazios),
`get_gastos_categoria_anual_estrito` e `get_gastos_cartao_mensal_estrito` (novo;
a falha sobe e vira aviso, nunca "sem despesas"). Dado ausente é `null`.
`/base` passa a marcar `analises` como `disponivel`.

## Front

`web/src/telas/controle_financeiro/Analises.tsx` + testes. Anos nos filtros da URL
(`?ano_cat=`, `?ano_cartao=`; valor inválido cai no padrão). Usa `KpiCard`,
`GraficoPizza`, `GraficoBarras`, `GraficoLinha`/barras, `Tabela`, `Avisos`.
O gráfico duplo do patrimônio (barras + linha) usa o que o kit permitir; se o kit
não combinar, dois gráficos simples (documentar).

## Conferência e Configurações

- Tabela da aba em `docs/app4_web_conferencia.md`, em branco, sem valores reais.
- As três abas de Configurações **não mudam**: o menu oficial segue o Streamlit.
  O PR diz isso.
- Repositório público: só dados sintéticos.
