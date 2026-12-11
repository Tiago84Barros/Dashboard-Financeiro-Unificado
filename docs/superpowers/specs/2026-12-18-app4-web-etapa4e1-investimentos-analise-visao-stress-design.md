# App4 web, etapa 4e1: Investimentos › Análise (Visão Geral da carteira e Stress) — desenho

A aba 🔍 Análise de Investimentos é a maior da tela: sete subabas, das quais
três chamam LLM e quatro dependem de fonte lenta ou externa (yfinance,
Fundamentus, curva do Tesouro, renda fixa no Supabase). A etapa 4e foi
dividida em quatro PRs (ver "Sub-etapas seguintes"). Esta, a 4e1, abre a aba
na web com o trilho das sete subabas e leva as duas partes que **só leem a
carteira já carregada**: a Visão Geral sem os blocos pesados e a subaba
🌪️ Stress inteira. Nenhum leitor novo: `get_carteira`, `get_proventos` e
`core.stress_tests`, que é cálculo puro sobre as posições.

O Streamlit segue a referência de número e texto. A saída dele não muda; os
testes de captura provam isso.

## O que a aba mostra hoje (Streamlit, a referência)

`views/investimentos.py::_tab_analise(carteira, proventos)` desenha o título
"🔍 Análise do Portfólio" e `st.tabs` com sete subabas: "📋 Visão Geral",
"📈 Ações", "🏢 FIIs", "🏦 Tesouro", "🌎 Exterior", "🔔 Alertas",
"🌪️ Stress".

### Visão Geral (`with ta:`), na ordem

1. **Sem cotações** (`cotacoes_disponiveis` falso): `aviso_lacuna` com
   "Cotações não disponíveis: é preciso baixar cotações em Configurações >
   Atualização de Dados (yfinance)." (`tela.investimentos.sem_cotacoes`) e
   `st.info("**Cotações não disponíveis no momento.**")`.
2. **📋 Resumo do Portfólio.** Sem nenhuma cotação viva nem pela curva:
   `detalhe_tecnico` "Sem cotações ao vivo: valores pelas cotações do snapshot
   XP." (`investimentos.carteira.cotacoes_snapshot`). Quatro KPIs:
   - "Valor Total Investido": `fmt_moeda(total_investido)`; legenda
     "{num_ativos} ativos · N efetivo: {n_efetivo}"; cor do texto.
   - "Valor de Mercado": `fmt_moeda(total_mercado)`; legenda = as partes
     "{n}/{N} cotações ao vivo", "{n}/{N} pela curva do Tesouro",
     "{n}/{N} pela curva do Tesouro desatualizada" unidas por " · ", ou
     "Cotações da última foto"; azul.
   - "Retorno Mercado/Custo": "▲ 12.3%" / "▼ 4.0%" (ponto decimal, como o
     f-string); legenda "Mercado − Custo: {+R$ …} · sem proventos nem ajuste
     de aportes". Sem câmbio histórico: valor "Indisponível em BRL", legenda
     "Falta câmbio histórico de aquisição: {tickers ou "posição USD"}", cinza.
   - "Renda Total Recebida (12M)": `fmt_moeda(total_12m)` (ou `total_ano`, ou
     0), "Dividendos + JCP + Rendimentos", amarelo.
3. **Cartões de classe** (até 6): "% {nome}", "{pct:.1f}%", "{n} ativo(s) ·
   R$ {valor/1000:.0f}k", na cor da classe.
4. Desempenho por categoria (pesado; 4e2).
5. Posições da Carteira, cards por classe, valuations e o editor de preço
   médio (4e2; o editor grava e nunca vai para a web). Sem posições:
   `detalhe_tecnico` "Nenhuma posição encontrada: executar o ETL de
   posições." (`investimentos.carteira.sem_posicoes`) e `st.info("Nenhuma
   posição encontrada.")`.
6. **🏆 Destaques da Carteira** (título sempre; conteúdo só com posições):
   três colunas de até 5 linhas — "🏆 Maior valorização mercado/custo",
   "📉 Maior queda mercado/custo", "⚖️ Maior Peso". Linha: nome (até 24
   caracteres), selo ("▲ 12.3%", "▼ 4.0%" ou "18.0%") e `fmt_moeda(valor de
   mercado)`. Peso: vermelho a partir de 15%, amarelo a partir de 10%, cinza
   claro abaixo.
7. **⚠️ Alertas de Concentração** (posição acima de 10%): rótulo
   "CONCENTRAÇÃO ELEVADA" e "{ticker} ({classe}) representa {pct:.1f}% da
   carteira. Posições acima de 10% ampliam o risco específico."
8. **🥧 Distribuição por Classe de Ativo** (rosca por valor de mercado, cor da
   classe; vazio: "Sem dados de alocação.") e **🏆 Top 15 Posições por Custo**
   (barras horizontais por custo, cor da classe, texto "R$ 12.3k" ou
   `fmt_moeda` abaixo de mil; vazio: "Sem posições.").
9. **📊 Concentração**: "Por Classe de Ativo" (barra na cor da classe; %
   vermelho a partir de 50, amarelo a partir de 35, verde abaixo; rodapé
   "{R$} · {n} ativo(s)") e "Por Setor" (até 8; % sobre a soma dos setores;
   vermelho a partir de 40, amarelo a partir de 25, azul abaixo; rodapé R$;
   vazio: "Sem dados de setor.").
10. Chat da carteira (`render_chat_carteira`, LLM): etapa 8.

### Stress (`with ts:`)

Título "🌪️ Stress Tests Históricos" com a explicação "Quanto a carteira de
hoje perderia…". Falha de import: `aviso_lacuna`
(`tela.investimentos.stress_modulo_indisponivel`) e "Esta análise não está
disponível no momento.". Sem posições: "Sem posições na carteira para simular
cenários.". Com posições:

1. Faixa "Cenário mais severo para esta carteira" com a frase "Se **{cenário}**
   ({período}) acontecesse hoje, a carteira cairia **{x}%** — de {R$} para
   **{R$}**, uma perda de **{R$}**." e a frase da recuperação (meses medidos
   ou "O evento **ainda está em curso**…").
2. Três KPIs: "Queda no pior cenário", "Valor restante", "Tempo de
   recuperação".
3. "📉 Queda estimada por crise": barras horizontais, de cima para baixo da menor
   para a maior queda; vermelho a partir de 25%, amarelo a partir de 12%, azul abaixo;
   texto "-{q:.1f}%"; dica com descrição, período, queda, perda e
   recuperação.
4. Uma legenda por cenário em curso ("⏳ **{cenário}** está em curso…", mais
   o choque não medido, se houver).
5. "🏦 Renda fixa por indexador — {cenário}" (tabela), o `detalhe_tecnico`
   das premissas (`investimentos.stress.premissas_renda_fixa`) e um
   `aviso_lacuna` por título sem vencimento
   (`tela.investimentos.stress_sem_vencimento`, `entidade=ticker`).
6. "🎯 Onde a perda se concentra — {cenário}": legenda e tabela por classe
   (Valor hoje, Valor pós-choque, Queda, Perda, Contribuição), da maior perda
   para a menor.
7. Expansores "📋 Todos os cenários em números" e "ℹ️ Como estes números são
   calculados" (cinco itens).

## Desenho

### Núcleo (sem Streamlit nem Plotly)

- `core/investimentos_visao_geral_tela.py`: textos e dados da Visão Geral
  migrada (itens 1–3 e 6–9). Cada função devolve dicts com texto pronto e
  `tom` (`positivo`, `negativo`, `alerta`, `info`, `texto`, `neutro`); cor de
  classe vai como `cor`.
- `core/investimentos_stress_tela.py`: números do pior cenário, partes da
  frase da faixa, KPIs, barras (com as linhas da dica), notas de evento em
  curso, linhas das três tabelas, itens do "Como estes números são
  calculados", premissas da renda fixa e o aviso por título sem vencimento.
- A view ganha `_vg_resumo(carteira, proventos)` e
  `_vg_destaques_e_graficos(posicoes, por_classe, por_setor)` (chamadas de
  dentro de `with ta:`, que segue dono dos blocos pesados e do chat) e
  `_analise_stress(posicoes)` (o corpo de `with ts:`); as três delegam ao núcleo e seguem donas do HTML, do Plotly, de
  `aviso_lacuna` e de `detalhe_tecnico`. Linha que chama `aviso_lacuna(` ou
  `detalhe_tecnico(` com o texto na mesma linha fica byte a byte igual; o
  núcleo repete esse texto, e um teste prende a cópia (o texto literal da view
  tem de aparecer no núcleo).

### API (GET, 127.0.0.1)

- `GET /api/investimentos/analise/visao-geral` → `montar_analise_visao_geral()`.
  Carteira fora do ar: 503, como as outras abas. Proventos fora: renda 12M
  igual a zero, como o Streamlit com o dicionário de erro (`_montar_dict([])`
  zera os totais).

  ```
  {"kpis": [4 x {id, titulo, valor, detalhe, tom}],
   "info_cotacoes": str | None,
   "classes": [≤6 x {id, titulo, valor, detalhe, tom: "texto", cor}],
   "tem_posicoes": bool,
   "info_sem_posicoes": str | None,
   "destaques": None | {"valorizacao": [L], "queda": [L], "peso": [L]},   L = {nome, valor, selo, tom}
   "alertas_concentracao": [{rotulo, texto}],
   "distribuicao": [{nome, valor, cor}],
   "top15": [{nome, valor, tom, texto, cor, detalhes}],
   "concentracao_classe": [{nome, cor, pct_texto, tom, largura, rodape}],
   "concentracao_setor": [{nome, pct_texto, tom, largura, rodape}],
   "titulos_destaques": {valorizacao, queda, peso},
   "vazios": {alocacao, posicoes, setor},
   "nota_pendente": str, "nota_chat": str,
   "avisos": [str], "detalhes": [str]}
  ```

- `GET /api/investimentos/analise/stress` → `montar_analise_stress()`.
  Carteira fora: 503. O cálculo roda em `ler_fonte("stress tests", …)`;
  falha (inclusive de import) vira `{"disponivel": false, "texto": "Esta
  análise não está disponível no momento.", "avisos": ["Fonte indisponível:
  stress tests (Erro)."]}`. Sem posições: `{"disponivel": false, "texto":
  "Sem posições na carteira para simular cenários.", "avisos": []}`.

  ```
  {"disponivel": true,
   "banner": {"rotulo", "partes": [{texto, forte, tom}]},
   "kpis": [3 x {id, titulo, valor, detalhe, tom}],
   "titulo_grafico": str, "titulo_eixo": str,
   "barras": [{nome, valor, tom, texto, detalhes}],
   "notas_em_curso": [str],
   "indexador": None | {"titulo", "linhas": [{indexador, valor_hoje, valor_pos, queda, duration_anos}]},
   "classes": None | {"titulo", "legenda", "linhas": [{classe, valor_hoje, valor_pos, queda, perda, contribuicao}]},
   "titulo_cenarios": str,
   "cenarios": [{cenario, periodo, valor_hoje, valor_pos, queda, perda, recuperacao}],
   "titulo_como": str, "como_calcula": [str],
   "ajudas": {queda_classe, contribuicao, recuperacao},
   "avisos": [str], "detalhes": [str]}
  ```

- `montar_base`: a aba "analise" passa a `disponivel: true` e ganha
  `subabas: [{id, rotulo, disponivel}]` (sete, na ordem do Streamlit; só
  `visao_geral` e `stress` disponíveis) e `nota_subaba`.

### Web

- `Tela.tsx` leva a aba "analise" a `<Analise aba={aba} />`, que mostra
  "🔍 Análise do Portfólio" e `Abas nome="subaba"` com as sete subabas;
  subaba indisponível mostra "Esta subaba ainda está no Streamlit.".
- `AnaliseVisaoGeral.tsx` e `AnaliseStress.tsx`, cada uma com o próprio
  `CarregaDados`, avisos no topo e "Detalhe técnico" no fim.
- Kit: `KpiCard` aceita `cor`, desenhada como borda esquerda de 4px (o valor
  segue no tom `texto`; só os cartões de classe usam); `BarraFaixa` aceita
  `cor` (preenchimento por cima do tom, usado no Top 15) e `detalhes` (linhas
  da dica); `GraficoBarrasFaixa` aceita `formatarEixo`. O stress usa só
  `detalhes` e `formatarEixo`.

## Mudanças de layout (permitidas, registradas no PR)

1. Avisos de cada bloco juntos no topo do bloco.
2. Detalhes técnicos juntos num "Detalhe técnico" recolhido no fim do bloco.
3. KPIs em grade responsiva (resumo em 4 colunas no desktop; classes em até 6;
   stress em 3); destaques em 3 colunas que empilham no celular.
4. Dica das barras: valor em reais no formato do app ("Custo: R$ 12.345",
   "Perda: R$ 12.345") no lugar do formato do Plotly ("R$ 12,345"); linha de
   descrição vazia some.
5. Título do eixo do gráfico de stress vira legenda curta abaixo do gráfico;
   o eixo mostra "%" pelo `formatarEixo`.
6. Tabelas do stress com números no formato do app (`format.ts`): `moeda`,
   com centavos ("R$ 1.234,56"), no lugar de "R$ 1234.56" (indexador) e de
   "R$ 1235" (classes e cenários, que o Streamlit mostra com "R$ %.0f");
   "Contribuição" vira texto "NN%", sem a barra de progresso; "Recuperação"
   vazia quando o evento está em curso.
7. Dica da rosca com `moeda` ("R$ 1.234,56") no lugar de "R$ 1,234".
8. Faixa do pior cenário como nota com borda vermelha, sem o fundo tingido.
9. Notas novas no lugar do que ficou no Streamlit: blocos pesados da Visão
   Geral, chat da carteira e subabas não migradas.
10. Cartões de classe: a cor da classe vira borda esquerda do cartão, e o
    valor vai na cor do texto. No Streamlit o valor sai na cor crua da classe,
    que fica ilegível no tema claro.
11. Gráfico de stress com a maior queda no topo. No Plotly ela fica embaixo,
    porque as barras seguem `ordenados` (da maior queda para a menor) de baixo
    para cima. A ordem dos dados no payload é a mesma; muda só o desenho.

## Fora do escopo

- Desempenho por categoria, tabela de posições, cards por classe e valuations
  (4e2). O editor de preço médio manual grava: nunca vai para a web.
- Subabas Ações, FIIs, Tesouro, Exterior e Alertas (4e3, 4e4).
- Chats de LLM (etapa 8).
- As três abas de ⚙️ Configurações (o menu oficial segue o Streamlit).

## Sub-etapas seguintes

- **4e2 — Visão Geral, parte pesada:** Desempenho por categoria (yfinance,
  curva do Tesouro e renda fixa do Supabase; cache em processo como a
  correlação), tabela de posições (`montar_tabela` + `get_extras_tabela`),
  cards por classe e valuations da carteira. Sai a nota pendente da Visão
  Geral.
- **4e3 — Tesouro e Exterior:** painel de venda e marcação a mercado do
  Tesouro, KPIs e cartões do Exterior, valuations de Tesouro e fundamentos do
  exterior; nota do chat no lugar do LLM.
- **4e4 — Ações, FIIs e Alertas:** cartões de ação e de FII
  (Fundamentus/recon e yfinance), `_bloco_analise_classe` e os alertas, que
  fazem raspagem externa; nota do chat no lugar do LLM. Decisão pendente:
  se a web pode disparar raspagem do Fundamentus ou se lê só o que já está
  em cache.
