# App4 web, etapa 3c: Controle Financeiro, aba Tabelas (só leitura)

Data: 2026-12-10. Segue `docs/app4_web_nova_tela.md`, o desenho geral
`2026-12-08-app4-web-migracao-design.md` e o da etapa 3b
(`2026-12-09-app4-web-etapa3b-controle-financeiro-analises-design.md`).

## Escopo

- Entra: a aba **🧾 Tabelas** em leitura, com as três partes que o Streamlit
  monta nela:
  1. **Consulta de lançamentos**: filtros Tipo (Todos/Receitas/Despesas/Investimentos),
     Categoria, Ano, Mês, Dia, busca na descrição e "Incluir fatura de cartão
     (fluxo futuro)"; quatro KPIs (Total Filtrado, Entradas, Saídas, Investimentos);
     tabela (Data, Descrição, Categoria, Tipo, Valor, Conta) com no máximo 200 linhas
     e a legenda "Exibindo 200 de N registros." / "N lançamento(s) encontrado(s).".
  2. **Conciliação**: aviso de "possível(is) lançamento(s) em dobro no mês" (manual ×
     extrato importado), para o mês escolhido no topo da tela.
  3. **Extratos bancários importados**: filtros Status, Banco, Direção, Categoria
     e tabela (Data, Banco, Descrição, Direção, Categoria, Status, Valor), para o
     Ano/Mês escolhidos nos filtros da consulta.
- Fica no Streamlit (a aba web avisa): "✏️ Habilitar edição das linhas filtradas",
  "✏️ Habilitar edição dos extratos" e "Revisar e confirmar classificação" (todos
  gravam). Entram com a etapa de escrita.
- Fora de escopo por decisão já tomada no Streamlit: a aba **Orçamento** saiu da
  navegação em 30/09/2026 (`_tab_orcamento` não tem rota). Não migra.

## Regras que saem da view para `core/controle_financeiro_painel.py`

View e API chamam as mesmas funções.

| Função | Regra (igual à de hoje na view) |
|---|---|
| `TIPOS_CONSULTA`, `LIMITE_TABELA = 200` | os quatro tipos do rádio; o teto da tabela |
| `fluxo_do_tipo(tipo)` | `Receitas→income`, `Despesas→expense`, `Investimentos→investment`, `Todos→None` |
| `opcoes_consulta(todos)` | `{categorias: ordenadas, anos: decrescente}` calculadas sobre **todos** os lançamentos, fatura incluída |
| `dias_disponiveis(todos, ano, mes)` | dias existentes em ano+mês; `[]` se ano ou mês é `None` |
| `normalizar_consulta(todos, categoria, ano, mes, dia)` | valor fora das opções cai no padrão, como o `selectbox` do Streamlit: categoria → "Todas", ano → ano mais recente (ou `None` se não há ano), dia → `None`. `ano=ANO_TODOS` (sentinela) devolve `None` ("Todos") |
| `resumo_consulta(txs_periodo, tipo)` | `{linhas, total_filtrado, entradas, saidas, investimentos}`: `linhas` = período recortado pelo tipo; `total_filtrado` = soma de `abs(valor)` das `linhas`; Entradas/Saídas/Investimentos somam `abs(valor)` por `tipo_fluxo` sobre o **período inteiro** (independem do tipo marcado) |
| `rotulo_categoria_extrato(row)` | `categoria_confirmada_nome` → `categoria_nome` → `categoria_sugerida_texto` → "Pendente" |
| `opcoes_extratos(rows)` | `{bancos, direcoes, categorias}` ordenados, só do que existe nas linhas |
| `filtrar_extratos(rows, banco, direcao, categoria)` | "Todos"/"Todas" não filtra |

`get_transacoes_filtradas_estrito(...)` (novo, em `core/controle.py`): mesma
leitura de `get_transacoes_filtradas`, mas a falha sobe. O leitor antigo passa a
chamá-lo dentro do `try` (comportamento igual). A API usa o estrito.

A view troca as contas locais por essas funções; o comportamento na tela não muda.

## API (só GET, 127.0.0.1)

Todas sob `/api/controle-financeiro`.

`GET /tabelas?tipo=&categoria=&ano=&mes=&dia=&texto=&incluir_fatura=`
- `tipo`: um dos quatro, 422 se outro; padrão "Todos".
- `categoria`: texto, padrão "Todas".
- `ano`: omitido = ano mais recente com lançamento; `todos` = sem filtro; inteiro 2000–2100.
- `mes`: omitido ou `todos` = sem filtro; 1–12.
- `dia`: omitido ou `todos` = sem filtro; 1–31.
- `texto`: até 200 caracteres. `incluir_fatura`: bool, padrão falso.
- Valor de `categoria`/`ano`/`dia` fora das opções é normalizado (ver acima) e o
  JSON devolve o que foi de fato aplicado.

Resposta:
- `filtros`: `{tipo, categoria, ano, mes, dia, texto, incluir_fatura}` aplicados (`null` = Todos);
- `opcoes`: `{categorias, anos, dias}`;
- `kpis`: `total_filtrado {valor, quantidade}`, `entradas`, `saidas`, `investimentos` (valor cru);
- `linhas`: até 200 `{id, data (ISO), descricao, categoria, tipo, tom, valor, conta}`
  (mesmo formato do Dashboard 3a, `_linha_lancamento`); `total` (linhas do tipo
  antes do corte) e `limite`;
- `avisos`.

Falha da leitura dos lançamentos → `TelaIndisponivel` (503, mensagem fixa). Em
modo real não há fallback mock (igual ao Streamlit); aqui a falha aparece como
erro, nunca como tabela vazia.

`GET /conciliacao?ano=&mes=` (obrigatórios, 422 fora da faixa)
→ `{pares: [{valor, conta, dias, manual {data, descricao}, importado {data, descricao}}],
total, tolerancia_dias, avisos}`. Usa `get_controle` (base; falha → 503) e
`core.orcamento.duplicatas_provaveis`. Sem pares: `pares: []`.

`GET /extratos?status=&ano=&mes=&banco=&direcao=&categoria=`
- `status`: Todos|pendente|sugerida|confirmada (422 se outro); `ano`/`mes` opcionais
  (os da consulta; ausente = sem filtro); `banco`/`direcao`/`categoria` padrão "Todos"/"Todas".
- Resposta: `{disponivel, aviso, opcoes {bancos, direcoes, categorias}, linhas
  [{id, data, banco, descricao, direcao, categoria, status, valor}], total, limite}`.
  Limite de leitura 400, como o Streamlit.
- Módulo de extratos que não carrega → `disponivel: false` e
  `aviso: "Os extratos bancários não estão disponíveis no momento."`. Falha da
  leitura → 503. Em modo mock o leitor devolve `[]` (igual ao Streamlit).

`/base` passa a marcar `tabelas` como `disponivel`.

## Front

`web/src/telas/controle_financeiro/Tabelas.tsx` (consulta + KPIs + tabela),
`Conciliacao.tsx` e `Extratos.tsx`, mais testes. Filtros na URL, com prefixo
para não colidir com o mês do topo: `t_tipo`, `t_cat`, `t_ano`, `t_mes`, `t_dia`,
`t_busca`, `t_fatura`; extratos: `x_status`, `x_banco`, `x_dir`, `x_cat`. O valor
padrão de cada seletor vem da resposta (`filtros`), de modo que a URL só guarda
o que o usuário mudou. Usa `KpiCard`, `Tabela`, `FiltroSelecao`, `FiltroBusca`,
`CarregaDados`, `Avisos`. Entra no kit um `FiltroMarca` (caixa de seleção na URL).
Tipo vira `FiltroSelecao` (não rádio): mesma informação, kit já existente.
Descrição longa corta por CSS (o Streamlit cortava em 38 caracteres) e leva
`title` com o texto inteiro.

## Conferência e Configurações

- Tabela da aba em `docs/app4_web_conferencia.md`, em branco, sem valores reais.
- As três abas de Configurações **não mudam**: o menu oficial segue o Streamlit.
  O PR diz isso.
- Repositório público: só dados sintéticos.

## Limites aceitos

- A API lê sem o cache de 5 min do Streamlit (já aceito nas etapas anteriores).
- A consulta lê os lançamentos duas vezes (opções + filtrado), como a view.
