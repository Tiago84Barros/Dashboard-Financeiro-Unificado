# App4 web, etapa 4d: Investimentos, aba Histórico (evolução e proventos) — desenho

A aba 📈 Histórico de Investimentos (`views/investimentos.py::_tab_historico`,
mais `_proventos_por_ativo`, `_bloco_ganho_parcelas` e
`_editor_posicao_anterior`) é grande. Ela
tem cinco blocos: Evolução Patrimonial, Proventos, Proventos por ativo, Risco
da carteira (`views/investimentos_risco.py`) e Atribuição contra a meta
(`views/investimentos_atribuicao.py`). Esta etapa leva os três primeiros. Risco
e Atribuição vão na 4d2, com núcleo e testes próprios. Até lá a aba mostra a
nota "Risco da carteira e Atribuição contra a meta ainda estão no Streamlit.",
como a 4a fez com o Macro.

## O que a aba mostra hoje (Streamlit, a referência)

**📈 Evolução Patrimonial** (só com fotos; sem fotos, a info "Sem dados
históricos de transações para exibir.").

1. Três cartões: Valor de Mercado Atual (`evolucao.total_mercado`);
   Crescimento anual do patrimônio (`crescimento_patrimonio`, "+x,xx% a.a.",
   "Média de A a B, aportes incluídos" ou "Menos de 12 meses de histórico");
   Crescimento anual dos proventos (`crescimento_proventos`, "Média de A (R$)
   a B (R$)" ou "Menos de dois anos completos de proventos"). Cor: positivo,
   negativo ou neutro.
2. Ganho em três parcelas, sem soma (`decompor_ganho`): não realizado,
   realizado em vendas (ou "—" com o motivo), proventos recebidos (com a
   amortização à parte), a legenda "Três parcelas, sem soma…" e o detalhe
   técnico `investimentos.ganho_total.metodologia`.
3. Período Anos / 12 M / Tudo (`_recorte_evolucao`), gráfico com Valor de
   Mercado (área) e Valor Investido (pontilhado com marcadores; proventos
   acumulados na dica) e a tabela Período / Valor de mercado, mais nova em
   cima.
4. Detalhe técnico da procedência (`…procedencia_negociacoes` ou
   `…procedencia`) e a legenda do crescimento anual.
5. Avisos: exterior não recomposto; exterior sem cotação na data; na
   procedência "negociacoes", Tesouro não recomposto, sem fechamento da B3 e
   avaliado pelo custo (`_avisos_historico_reconstruido`, com
   `_meses_por_ativo`); vendas sem custo anteriores ao extrato; Valor Investido
   sem linha em fotos. Cada aviso tem a legenda curta que o Streamlit põe ao
   lado.
6. Posição anterior ao extrato da B3 (`_editor_posicao_anterior`): é um
   editor (salvar/apagar). Só aparece com venda sem custo ou declaração
   gravada.

**💵 Proventos.** Visão Mensal / Anual. Barras com o valor em cima, linha
tracejada da média (`media_por_periodo`, "Média R$ x/mês"), total no período e
a legenda (`_legenda_media_prov`). Sem série: "Sem histórico de proventos.".

**🏦 Proventos por ativo.** Situação (Todos / Na carteira / Saíram da
carteira), ativos (os 5 maiores marcados), período (Todo o histórico ou um
ano), agrupar (Anual / Mensal; dentro de um ano só Mensal), gráfico (barras
lado a lado, empilhadas, linhas). Cor fixa por ativo pela posição no ranking
histórico (`_PERF_PALETTE`). Ranking: Ativo, Total, % do selecionado, Média
por ano/mês, Períodos com pagamento. Legenda "{período} · n ativo(s) · total
R$ …. Conta só renda…". Textos de vazio: sem pagadores, nenhum na situação,
nenhum ativo escolhido, nenhum pagou no período. Carteira indisponível com
situação ≠ Todos: aviso `proventos_sem_carteira_atual` e volta para Todos.

## Desenho

**Função única no `core/`.** Módulo novo `core/investimentos_historico.py`
recebe as contas e os textos que hoje moram na view:

- `recorte_evolucao(snapshots, periodo)` e `PERIODOS_EVOLUCAO` (de
  `_recorte_evolucao`);
- `meses_por_ativo(snapshots, campo)` (de `_meses_por_ativo`);
- `cartoes_evolucao(evolucao, proventos)`: os três cartões (valor cru, texto
  do detalhe e tom);
- `parcelas_ganho(g)`: as três parcelas com valor cru, detalhe e tom;
- `avisos_historico(evolucao, snapshots, realizado)`: lista ordenada de
  `{codigo, texto, legenda}`, a mesma ordem do Streamlit;
- `legenda_media(media, unidade)` (de `_legenda_media_prov`, sem o markdown);
- `serie_proventos(proventos, visao)`: série, média, total e legenda;
- `proventos_por_ativo(eventos, carteira, situacao, ativos, periodo, agrup)`:
  opções, avisos, série por ativo, cores e ranking.

A view passa a delegar para essas funções e continua dona do desenho
(Plotly, `st.*`, `aviso_lacuna` e `detalhe_tecnico` com os mesmos códigos). Os
textos que hoje têm markdown (`**R$ x**`) saem do núcleo em texto puro, e a
view põe o negrito onde o Streamlit põe. Os textos com número usam as funções
de formato que a view já usa (`fmt_moeda`, `_fmt_pct_aa`, `_fmt_brl`), movidas
ou reexportadas pelo núcleo, para a web e o Streamlit escreverem igual.

**API.** Duas rotas GET novas:

- `GET /api/investimentos/historico` devolve `evolucao` (`vazio` com o texto,
  ou cartões, parcelas com legenda e metodologia, `periodos`: as três séries
  já recortadas `{Anos, 12 M, Tudo}` com `{rotulo, mercado, investido,
  proventos}`, `procedencia` (texto e código), legenda do crescimento,
  `avisos` `{texto, legenda}`, `posicao_anterior` só leitura: pendentes,
  declarados, total e legendas), `proventos` (`mensal` e `anual`, cada um com
  série, média, total e legenda, ou o texto de vazio), `por_ativo_base`
  (opções por situação, anos, cores fixas por ativo, carteira indisponível) e
  `nota_pendente` (Risco e Atribuição).
- `GET /api/investimentos/historico/proventos-ativo?situacao=&periodo=&agrup=&ativos=A,B`
  devolve o gráfico (períodos, séries com cor) e o ranking (linhas com Total,
  %, Média e "p/n"), a legenda e os textos de vazio. Parâmetro inválido cai
  no padrão do Streamlit (Todos, Todo o histórico, Anual, os 5 maiores).

As duas leem carteira, evolução, proventos e o resultado realizado pelas
funções com cache que o Streamlit usa. Carteira que não carrega: 503, como as
outras rotas. Evolução ou proventos que falham entram como aviso de fonte
(`ler_fonte_verificada`), sem derrubar a aba.

**Web.** `Historico.tsx` com três `Secao`: cartões (`KpiCard`), parcelas,
filtro de período (`useFiltroUrl`), `GraficoLinha` e `Tabela`; proventos com
alternância Mensal/Anual e `GraficoBarras` com linha de referência (prop nova
`referencia: {valor, rotulo}` no kit, `ReferenceLine` do Recharts); proventos
por ativo com os filtros na URL, `CarregaDados` com `chave` dos filtros e o
gráfico escolhido (barras lado a lado, empilhadas ou linhas) com a cor de cada
série vinda do payload. A posição anterior aparece só leitura, num `details`,
com a frase "Para declarar ou apagar, use o Streamlit.". `Tela.tsx` liga a aba
"historico".

## Mudanças de layout (permitidas, registradas no PR)

- Número com vírgula decimal e arredondamento da web (`casasFixas`).
- Valor em cima da barra de proventos sai: a dica do gráfico mostra o valor.
- Tabela do período ao lado do gráfico vira tabela abaixo dele em tela
  estreita.
- Avisos da evolução juntos no fim da seção, cada um com a legenda curta.
- Posição anterior só leitura (o editor fica no Streamlit).
- "Mostrar" com carteira indisponível: as opções Na carteira e Saíram ficam
  desabilitadas e o aviso aparece, em vez de trocar a escolha em silêncio.

## Fora do escopo

- Risco da carteira e Atribuição contra a meta (4d2).
- Escrita: salvar ou apagar a posição anterior continua só no Streamlit.
- As três abas de ⚙️ Configurações não mudam: o menu oficial ainda é o
  Streamlit, e a estrutura dele não muda.
