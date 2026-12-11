# App4 Web — Etapa 4e3b-1: Investimentos › Análise › Tesouro (desenho)

## O que entra

A subaba "🏦 Tesouro" da Análise de Investimentos vai para a web em duas partes.
Esta (4e3b-1) leva tudo o que **não** é o painel de venda:

1. **Sem títulos:** o aviso "Sem títulos do Tesouro Direto na carteira.".
2. **Caminho pobre** (quando o painel de venda não se aplica — sem Extrato
   Analítico nem lotes remontados): os quatro KPIs de mercado × custo, o
   alerta "Marcação a mercado não disponível para estes títulos.", os cards
   da "📊 Análise por Título" e a nota de rodapé.
3. **Médias do Tesouro Direto na carteira** (`render_valuations_tesouro`):
   quatro cards, composição por indexador, lacunas.
4. **Conjuntura no banco** (`render_db_macro`): quatro cards, a série recente,
   a nota e a fonte.
5. **Painel de venda aplicável:** a web diz "O painel levar até o vencimento ×
   vender antes ainda está no Streamlit." e mostra as médias e a conjuntura.
   O painel em si (chips, veredito, cards por título, gráficos) é a 4e3b-2.

O chat da classe segue no Streamlit (nota igual à do Exterior).

## Arquitetura

- Núcleo novo `core/investimentos_tesouro_tela.py`, sem Streamlit: filtro dos
  títulos, KPIs do caminho pobre, cards por título, médias do Tesouro e
  conjuntura, cada um com as suas lacunas em ordem (formato
  `core.investimentos_classe_tela.lacuna`).
- `views/investimentos.py` (`_tesouro_kpis_carteira`,
  `_tesouro_analise_por_titulo`, o bloco do caminho pobre),
  `design/portfolio_valuations.py::render_valuations_tesouro` e
  `design/portfolio_db_analysis.py::render_db_macro` passam a usar o núcleo e
  desenham **as mesmas chamadas `st.*`** e **as mesmas lacunas**, emitidas de
  dentro do mesmo módulo (o `modulo` da lacuna vem do frame de quem chama).
- Decidir se o painel se aplica: `painel_venda_aplica(engine, owner)` no
  núcleo; é a mesma condição que faz `_painel_tesouro_venda` devolver `False`
  (sem engine, sem dono ou `carregar_titulos` vazio). A view passa a usar essa
  função antes de chamar o painel. Só leitura.
- API `GET /api/investimentos/analise/tesouro` → `montar_analise_tesouro()`.
- Web `AnaliseTesouro.tsx`; a subaba fica `disponivel: True`.

## Prova de equivalência

Golden gravado **antes** da extração, com dado sintético (TIPCA2029,
TSELIC2027, TPRE2028, TEDUCA2035, TESOURO sem ano), das funções
`_tesouro_kpis_carteira`, `_tesouro_analise_por_titulo` (com e sem MtM),
`render_valuations_tesouro` e `render_db_macro` (vazio, erro, um ano, vários
anos): sequência de chamadas `st.*` e sequência de lacunas, separadas, mais o
golden do `modulo` que chega ao `registrar_lacuna`. Depois da extração tudo
sai idêntico. Testes da API conferem que o payload usa os mesmos textos e
números que o núcleo entrega ao Streamlit.

## API

```
{"tem_titulos": false, "mensagem": "Sem títulos do Tesouro Direto na carteira.",
 "avisos": [], "detalhes": []}

{"tem_titulos": true,
 "painel_venda": bool,
 "nota_painel": "O painel levar até o vencimento × vender antes ainda está no Streamlit." | null,
 "pobre": null | {"titulo", "subtitulo", "kpis": [4 KpiTexto], "alerta",
                  "titulo_cards", "cards": [CardTitulo], "nota_cards"},
 "medias": {"titulo", "nota", "cards": [4], "composicao": str | null},
 "conjuntura": null | {"titulo", "erro": str | null, "cards": [4],
                       "anos": [{ano, selic, ipca, juros_real_ex_ante, cambio}],
                       "nota"},
 "nota_chat": "O chat da classe ainda está no Streamlit.",
 "avisos": [...], "detalhes": [...]}
```

`CardTitulo = {"titulo", "sub", "retorno", "tom", "celulas": [{"rotulo",
"valor", "tom"}], "suficiencia": {"icone", "label", "msg"}}`. Tons no
vocabulário do kit (`positivo`, `negativo`, `info`, `alerta`, `neutro`,
`texto`). Textos e números já formatados no Python.

Fonte que falha (carteira, conjuntura, decisão do painel) vira aviso
nomeado via `ler_fonte`; carteira fora do ar dá 503 como nas outras rotas.
Se a decisão do painel falhar, a API cai no caminho pobre e diz isso nos
avisos.

## Web

`AnaliseTesouro.tsx` segue `AnaliseExterior.tsx`: `CarregaDados`, `Secao`,
`KpiCard`, `Avisos`, `DetalhesTecnicos`. Cards por título em grade de duas
colunas no desktop (uma no celular), borda esquerda na cor do tom da
suficiência. A série recente da conjuntura vai numa tabela recolhível
(`<details>`).

## Mudanças de layout

- Cards por título em grade de duas colunas (no Streamlit, um por linha).
- A série recente da conjuntura abre num `<details>` em vez do expander.
- Quando o painel de venda se aplica, a web mostra a nota de que ele ainda
  está no Streamlit (o Streamlit mostra o painel).

## Fora de escopo

- O painel de venda (4e3b-2), o chat da classe (etapa 8), escrita de lotes.

## Decisões fechadas

- Painel aplicável → web mostra só nota + médias + conjuntura.
- Nada de gráfico nesta parte.
- Configurações não muda: o Streamlit segue o menu oficial.
