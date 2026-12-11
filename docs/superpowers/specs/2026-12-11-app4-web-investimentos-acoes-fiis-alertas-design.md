# App4 web — etapa 4e4: Análise › Ações, FIIs e Alertas

## Objetivo

Levar para a web as subabas **📈 Ações**, **🏢 FIIs** e **🔔 Alertas** da
Análise do Portfólio. Os números, os textos e a ordem saem do mesmo núcleo que o
Streamlit usa. O Streamlit continua sendo a referência até o fim da migração.

Fora desta etapa: o "Valuation médio do portfólio" da Visão Geral
(`render_portfolio_valuations`) e o editor de preço médio. O valuation médio vem
na 4e4b; o editor, na subetapa de escrita.

## Núcleo único: `core/investimentos_fundamentos_tela.py`

Sem Streamlit. Funções:

- `ticker_base(t)` — tira o `F` do fracionário (`len > 4`).
- `posicoes_acoes(posicoes)` — classe com ação/ações/acoes (ou "ações br"),
  **fora do exterior** (`is_exterior_position`).
- `posicoes_fiis(posicoes)` — classe com "fii" ou "fundo imob".
- `card_acao(pos, fd, price_info, alertas)` e
  `card_fii(pos, fd, price_info, renda, alertas)` — devolvem o card como dado:
  `ticker`, `nome`, `logo_url`, `preco_texto`, `variacao {tom, texto}`,
  `chips [{texto, cor}]`, `secoes [{titulo, linhas [{chave, valor, tom}]}]`.
  `tom` ∈ `neutro | positivo | negativo | atencao`. A variação no mês e em
  12 meses sai da série do yfinance aqui; a série nunca vai para o JSON.
- `alertas_consolidados(alertas)` — ordena vermelho, amarelo, verde, azul e
  devolve `[{nivel, classe_rotulo, rotulo, mensagem}]`.
- `alertas_da_carteira(acoes, fd_acoes, fiis, fd_fiis)` — os alertas das ações
  e dos FIIs, já consolidados, a partir dos mesmos fundamentos dos cards.
- Textos: `TEXTO_SEM_ACOES`, `TEXTO_SEM_FIIS`, `TEXTO_SEM_ALERTAS`,
  `DETALHE_ALERTAS_FONTE`, `NOTA_CHAT`.

O Streamlit passa a montar o HTML do card a partir desse dado
(`_stock_card_html`/`_fii_card_html` viram desenho). Um golden gravado **antes**
da extração garante HTML idêntico.

## Gêmeos corrigidos (mudança de comportamento, registrada no PR)

A aba Alertas refazia, por conta própria, o filtro e a leitura das abas Ações e
FIIs, e divergia delas:

1. o filtro de ações dos Alertas não tirava o exterior — uma ação estrangeira
   com "Ações" na classe ganhava alerta contra parâmetros da B3;
2. o filtro de FIIs dos Alertas não pegava "fundo imob";
3. os Alertas liam `get_multiplos_fund_fmt` (com Status Invest) e
   `_scrape_fii` (sem a lista nem a vacância complementar), enquanto os cards
   liam `batch_fund_fmt` e `batch_fiis`. O chip "Revisar" do card e a lista de
   alertas podiam discordar sobre o mesmo ativo.

Daqui em diante, as três abas usam `posicoes_acoes`, `posicoes_fiis` e os
mesmos carregadores (`batch_fund_fmt`, `batch_fiis`). Os alertas saem dos
mesmos fundamentos que os cards mostram.

4. Com o Fundamentus fora do ar, os carregadores não lançam: devolvem o
   ticker com os campos vazios. Os Alertas diziam "portfólio dentro dos
   parâmetros" sem ter avaliado nada (achado do Codex no PR). Agora
   `sem_fundamentos` lista o ativo sem nenhum campo que os alertas leem;
   Streamlit e web mostram o aviso com esses tickers, e a lista vazia só diz
   "dentro dos parâmetros" quando a cobertura é completa
   (`resumo_sem_alertas`). A API não guarda em cache a carga sem nenhum
   desses campos (`carga_tem_fundamentos`).

## API (só GET, 127.0.0.1)

- `GET /api/investimentos/analise/acoes`
- `GET /api/investimentos/analise/fiis`
- `GET /api/investimentos/analise/alertas`

Busca no Fundamentus e no yfinance permitida (decisão do usuário de
11/12/2026), como no Streamlit. Cache no processo da API: dicionário +
`threading.Lock`, TTL de 600 s, sem guardar falha — o padrão do macro. Valuations
da classe e confronto com o universo saem de `montar_valuations_classe` e
`montar_confronto_universo`, já usados pela subaba Exterior. Lacunas vão para
`avisos`/`detalhes`; nada é gravado. O chat da classe fica no Streamlit
(`nota_chat`).

`SUBABAS_ANALISE`: acoes, fiis e alertas passam a `disponivel: True`.

## Web

- `AnaliseFundamentos.tsx` (Ações e FIIs) e `AnaliseAlertas.tsx`.
- Um componente `CardFundamentosAtivo` desenha os dois tipos de card. O tom vira
  cor pelos tokens do tema; nenhum cálculo no front.
- Médias e confronto reaproveitam os componentes da subaba Exterior, que saem
  para `BlocosClasse.tsx`.

## Mudanças de layout

- Cards em grade responsiva (1/2/3 colunas) no lugar das 3 colunas fixas.
- Cada alerta mostra o título do nível (Risco, Atenção, Oportunidade,
  Informação) na cor do nível, com uma borda lateral da mesma cor.
- O logo cai para as quatro primeiras letras do ticker quando a imagem não
  carrega.
- Seções do card sem nenhuma linha não aparecem.

## Testes

- Golden do HTML dos cards e da lista de alertas, gravado com o código antigo.
- Testes do núcleo: filtros, chips, tons, variação, ordem dos alertas.
- Payload e HTTP da API com fontes trocadas por dublês (nenhuma rede).
- Vitest das três telas.

Configurações: as três abas não mudam enquanto o Streamlit é o menu oficial.
