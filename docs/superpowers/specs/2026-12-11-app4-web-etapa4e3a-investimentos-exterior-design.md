# App4 web, etapa 4e3a: Investimentos › Análise › Exterior (desenho)

## O que entra

A subaba "Exterior" da Análise (Streamlit: `views/investimentos.py::_tab_analise`, bloco `with te:`), na web, só leitura:

- **Título** "Investimentos no Exterior", com a contagem de ativos e o % da carteira.
- **Seis KPIs**: Valor de Mercado, Custo de Referência, Retorno em BRL (ou "Indisponível" com os tickers sem câmbio histórico), Exposição Cambial, Renda Registrada (12M) e Yield sobre Custo.
- **Cards por ativo**: o mesmo `card_ativo` da etapa 4e2b, sem logo.
- **Médias da classe** (`render_valuations_classe("exterior", …)`): duas grades, uma pelo valor de mercado e outra pelo custo de aquisição. Mais os avisos de quem ficou sem custo, a legenda e a nota de vacância. A nota de vacância não se aplica ao exterior, mas a função é a mesma das Ações e dos FIIs.
- **Confronto com o universo dos EUA** (`render_db_analysis("exterior", …)`): um card por ativo com a nota/100, a classificação, o percentil e o tom do selo. Embaixo, o rodapé "Sem nota apurada" com a explicação.
- **Notas técnicas** (`detalhe_tecnico`), que vão para "Detalhes técnicos".
- Carteira sem posições no exterior: a mesma mensagem informativa do Streamlit.

Fica fora:

- **O chat da carteira** (`render_chat_carteira`), que vai para a etapa 8, a dos chats de IA.
- Nova nota: "O chat da classe ainda está no Streamlit."

Fontes:

- As médias e o confronto leem `core.us_data.scored_universe()`, a vitrine `market_us` no Supabase, por `analise_exterior_db`.
- Não há raspagem, nem chamada ao Fundamentus.
- A cotação viva já vem de `get_carteira()`, como nas outras subabas.

## Arquitetura

### Núcleo novo `core/investimentos_exterior_tela.py`

Sem Streamlit e sem HTML.

- `posicoes_exterior(posicoes)` filtra com `_is_exterior_position`.
- `montar_kpis_exterior(ext_pos, total_mkt, renda_por_ticker)` devolve:
  - `{titulo, subtitulo, kpis: [{titulo, valor, detalhe, tom}]}`;
  - os valores já formatados, com `fmt_moeda` e `f"{x:.1f}%"`, como no Streamlit;
  - `tom` entre `positivo`, `negativo`, `info`, `neutro`, `invest` e `alerta`. O roxo vira `invest`; confirmar a cor do `invest` no CSS da web.
- `fundamentos_exterior(bruto)`: a conversão `para_percentual` que hoje está na view. A view continua chamando `carregar_db`, e o núcleo só converte.

### Núcleo novo `core/investimentos_classe_tela.py`

Esse núcleo serve às Ações, aos FIIs e ao Exterior: a etapa 4e4 reaproveita.

- `montar_valuations_classe(classe, posicoes, fundamentos)` devolve:
  - `titulo`;
  - `disponivel`;
  - `grades: [{titulo, sub, cards: [{rotulo, valor}]}]`;
  - `info` (texto de "não disponível" ou "sem custo");
  - `legenda`;
  - `resultado` e `pelo_custo`, os dicts brutos que o chat recebe;
  - `lacunas: [{texto, codigo, entidade, tipo: "aviso"|"detalhe", nivel}]`, na ordem em que o Streamlit as registra.
- `montar_confronto_universo(classe, dados)` devolve:
  - `titulo`;
  - `estado` (`erro`, `vazio`, `ok` ou `nada`);
  - `mensagem`;
  - `linhas: [{ticker, subtitulo, nota, badge, extras}]`;
  - `rodape`;
  - `lacunas`.
- `design/portfolio_valuations.py::render_valuations_classe` e `design/portfolio_db_analysis.py::render_db_analysis` passam a montar pelo núcleo. Eles chamam `aviso_lacuna`/`detalhe_tecnico` para cada item de `lacunas`, na mesma ordem, e desenham o MESMO HTML.
- A web recebe as lacunas como `avisos` (tipo aviso) e `detalhes` (tipo detalhe), e não grava nada.

### Prova de equivalência

Antes de mexer:

1. Um gravador troca `st.*`, `aviso_lacuna` e `detalhe_tecnico` por um registrador. Ele grava a sequência de chamadas, com os argumentos, de três coisas: o bloco Exterior inteiro (KPIs e cards), `render_valuations_classe` e `render_db_analysis`.
2. Os casos de `render_valuations_classe`:
   - com dado;
   - sem média;
   - sem custo;
   - custo desconhecido parcial;
   - FII com a vacância.
3. Os casos de `render_db_analysis`:
   - erro;
   - vazio;
   - linhas e ausentes, para exterior, ações e FIIs;
   - FII sem validação;
   - ações sem histórico.
4. A sequência gravada vai para `tests/fixtures/` como JSON, só com dado sintético.

O teste dourado compara a sequência de depois com a gravada.

### API

`GET /api/investimentos/analise/exterior`:

- Usa `_carteira()` (503 se estiver fora) e `_proventos()` para a renda de 12 meses.
- O total da carteira é o mesmo `total_mkt` da view. Conferir de onde vem.
- `carregar_db` é `st.cache_data`, então a API chama `analise_exterior_db(chaves)` direto, dentro de `ler_fonte`. A falha vira o estado `erro`, com a mesma mensagem.
- Sem cache novo.
- Payload: `{tem_posicoes, cabecalho, kpis, cards, medias, confronto, nota_pendente, avisos, detalhes}`.
- Passa por `_json_seguro`.
- A API não grava e não chama registradores de lacuna. Um teste garante isso.

### Web

`web/src/telas/investimentos/AnaliseExterior.tsx`:

- KPIs com `KpiCard`.
- Cards com o `CardAtivo` da 4e2b, extraído para um módulo comum, se ainda estiver dentro de `AnalisePosicoes.tsx`.
- Grades de médias e cards do confronto.
- A borda esquerda e a nota usam a cor do selo, pelo tom (`sucesso→positivo`, `info→info`, `neutro→neutro`, `alerta→alerta`, `erro→negativo`). Esse mapeamento fica no núcleo Python, não no front.
- Ligar em `SUBABAS_ANALISE` (`disponivel: True`) e em `Analise.tsx`.

## Mudanças de layout

1. Os KPIs ficam numa grade responsiva de seis cards. No Streamlit são uma linha de 4 e outra de 2.
2. Os cards dos ativos ficam numa grade de 1 a 3 colunas, como no Streamlit, que usa 3.
3. As grades de médias ficam lado a lado em tela larga.
4. O confronto aparece como lista de cards com a borda colorida, igual ao Streamlit.

## Fora de escopo

- Nenhuma escrita, nenhum LLM e nenhuma raspagem.
- As três abas de ⚙️ Configurações não mudam.
- Tesouro fica para a etapa 4e3b.

## Decisões fechadas no plano

- Os KPIs vêm prontos do Python (`{id, titulo, valor, detalhe, tom}`); o front usa `KpiCard`.
- O `Card` da 4e2b sai para `CardDoAtivo.tsx` e é reaproveitado, sem mudar nada na tela de Posições.
- A API consulta o universo dos EUA uma vez só e usa o resultado para as médias e para o confronto.
- O núcleo traduz o selo do confronto em tom (sucesso→positivo, info→info, neutro→neutro, alerta→alerta, erro→negativo).
- Os núcleos devolvem as lacunas em ordem; os designs as repassam com `aviso_lacuna`/`detalhe_tecnico` de dentro do próprio módulo; a API só as separa em avisos e detalhes, sem gravar nada.
- `_nota_vacancia_financeira` continua existindo no design (um teste a chama direto).
- O golden é capturado antes da mudança, com dado sintético, e compara as chamadas `st.*` e as chamadas de lacuna como duas sequências.
