# App4 web, etapa 4e2b: Investimentos › Análise › Visão Geral — Posições da Carteira (desenho)

## O que entra

A seção "🗂️ Posições da Carteira" da Visão Geral (Streamlit:
`views/investimentos.py::_tab_analise`, bloco `if posicoes:`), na web, só leitura:

- a tabela "Posições por tipo de ativo" (`design/tabela_posicoes.py`): cabeçalho
  com contagem e legenda por grupo, linhas de grupo, linhas de ativo, linha de
  total e rodapé com a metodologia e as fontes ausentes;
- o seletor "Ver posições em cards, por classe", que mostra os cards por ativo
  agrupados por classe (`_cards_por_classe`, `_header_classe`, `_card_ativo`).

Fica fora, e a nota "ainda no Streamlit" passa a dizer só isso:

- **Valuation médio do portfólio**: `load_valuation_fundamentals` raspa o
  Fundamentus ao vivo (`requests.get` em `core/fundamentus.py`). A web só lê;
  se ela pode disparar raspagem é decisão do usuário, a mesma pergunta da etapa
  4e4 (Ações e FIIs). Os valuations vão junto com essa etapa.
- **Editor de preço médio** (`_editor_preco_medio_manual`): grava. Fica para a
  subetapa de escrita.

Nova nota: "Os valuations da carteira e o editor de preço médio ainda estão no
Streamlit."

## Arquitetura

- **Núcleo novo `core/investimentos_posicoes_tela.py`** (sem Streamlit, sem
  HTML): cores e ícones de grupo, colunas com dicas, títulos, `num_br`,
  `fmt_quantidade`, o texto do 1º aporte (`aporte(iso, fonte, hoje)` → texto e
  nota), a etiqueta e o nome visível do ativo, a largura da barra de peso, a
  contagem do subtítulo, o rodapé em partes (negrito + texto) e o sufixo do
  aviso de fontes ausentes; e `montar_tela_tabela(tabela, fontes_ausentes,
  hoje)` para a API. `design/tabela_posicoes.py` passa a importar tudo isso e
  continua devolvendo o MESMO HTML, byte a byte.
- **Núcleo novo `core/investimentos_cards_tela.py`**: `url_logo`, `logos`,
  `cabecalho_classe(cls_info, renda)` e `card_ativo(pos, renda)` (rótulos,
  valores e tons das 11 linhas do card, com toda a regra de custo, cotação e
  yield), e `classes_com_cards(posicoes, por_classe, renda_por_ticker)`.
  `views/investimentos.py::_header_classe`, `_card_ativo` e `_get_logos` delegam
  e continuam devolvendo o MESMO HTML. A subaba Exterior (etapa 4e3) usa o mesmo
  `_card_ativo`, e por isso já ganha a função única (regra dos gêmeos).
- **Prova de equivalência**: antes de mexer, um gerador grava o HTML de hoje
  (tabela e cards, só com dado sintético) em `tests/fixtures/`; o teste dourado
  compara o HTML depois da mudança com o gravado.
- **API**: `GET /api/investimentos/analise/posicoes`. Usa `_carteira()` (503 se
  fora), `_proventos()` para a renda de 12 meses por ativo e
  `get_extras_tabela()` via `ler_fonte` (leitura; falha vira aviso e extras
  vazios). Sem cache novo: carteira e extras já têm cache no núcleo. A API não
  grava nada e não chama `aviso_lacuna` nem `registrar_lacuna`.
- **Web**: `AnalisePosicoes.tsx` com o seu `CarregaDados`, logo depois do
  Desempenho por Categoria e só quando há posições. Tabela própria (o `Tabela`
  do kit não tem linha de grupo nem célula composta) e grade de cards.

## Mudanças de layout

1. Cabeçalho da tabela e primeira coluna fixos ao rolar.
2. Legenda por grupo em chips com a cor do grupo e o % do patrimônio.
3. Rodapé com os rótulos em negrito, como no Streamlit, mas em texto da web.
4. Logo do card com `<img>` que some quando o CDN falha (no Streamlit, imagem
   de fundo transparente por cima das iniciais).
5. Seletor dos cards como botão de alternância; os cards ficam em grade
   responsiva (1 a 4 colunas, no Streamlit sempre 4).

## Fora de escopo

- Nenhuma escrita. Nenhum LLM. Nenhuma raspagem.
- As três abas de ⚙️ Configurações não mudam: o menu oficial ainda é o Streamlit.
