# App4 web, etapa 4e2a: Investimentos › Análise › Visão Geral — Desempenho por Categoria (desenho)

## O que entra

A seção "📈 Desempenho por Categoria" da Visão Geral (Streamlit:
`views/investimentos.py::_secao_desempenho_categorias`), na web, só leitura:

- seletor de período (6M, 12M, 24M, 5A, No ano; padrão 12M);
- placar de cartões por categoria, do melhor para o pior retorno, com minigráfico;
- gráfico de linhas do retorno acumulado por categoria, com eventos de mercado
  (pregões de ±5% no Ibovespa ou no S&P 500) marcados em linhas pontilhadas;
- rodapé, lista de eventos e "Fontes e metodologia" (tabela + nota).

Os outros blocos pesados da Visão Geral (tabela de posições, cards por classe,
valuations) ficam para a 4e2b. A nota "ainda no Streamlit" perde "Desempenho por
categoria, ".

## Arquitetura

- **Núcleo novo `core/investimentos_desempenho_tela.py`** (sem Streamlit e sem
  Plotly): leva da view a busca do histórico de preços (yfinance com reserva em
  `asset_quotes`), a montagem das séries por categoria (`series_categorias`),
  os eventos do período, os cartões, os pontos do minigráfico, a tabela da
  metodologia e todos os textos. Carregadores e o aviso de lacuna entram por
  injeção, para a view e a API usarem o mesmo código (regra dos gêmeos).
- **View**: mantém todos os nomes que os testes usam
  (`_series_desempenho_categorias`, `_load_performance_history`,
  `_fig_desempenho_categorias`, `_cards_desempenho_categorias`,
  `_rotulos_sem_colisao`, `_AMOSTRA_GRAFICO`, `_secao_desempenho_categorias`) e
  delega ao núcleo. HTML, Plotly, `aviso_lacuna`, caches e `key=` não mudam.
- **API**: `GET /api/investimentos/analise/desempenho?periodo=12M`. Período
  inválido cai em 12M. Usa a carteira (`_carteira()`, 503 se fora), lê os aportes
  com `ler_fonte`, guarda o payload por uma hora (só payload com séries).
  Lacuna vira texto em `avisos`; a API não grava `app_lacunas` (só GET, sem escrita).
- **Web**: `AnaliseDesempenho.tsx`, com seu próprio `CarregaDados` por período,
  e um gráfico novo do kit, `GraficoLinhasTempo` (eixo de tempo, legenda que liga
  e desliga, linha do zero, marcos verticais).

## Mudanças de layout

1. Placar em grade de cartões (como no Streamlit), minigráfico em SVG.
2. A legenda vira botões que ligam e desligam a linha; o retorno final de cada
   categoria vai no botão, no lugar do rótulo no fim da linha.
3. Eventos como linhas verticais pontilhadas com rótulo curto (como no
   Streamlit), sem alternar a altura do rótulo além de duas faixas.
4. O período escolhido fica na URL (`periodo_cat`).
5. Eixo X em mm/aaaa (no Streamlit, mm/aa).

## Fora de escopo

- Nenhuma escrita. Nenhum LLM.
- As três abas de ⚙️ Configurações não mudam: o menu oficial ainda é o Streamlit.
