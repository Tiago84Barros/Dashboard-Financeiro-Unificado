# App4 Web — Etapa 4e3b-2: painel "levar até o vencimento × vender antes" (desenho)

## O que entra

A segunda parte da subaba "🏦 Tesouro" da Análise de Investimentos: o painel de
venda que hoje só existe em `views/investimentos.py::_painel_tesouro_venda`.
Na 4e3b-1 a web mostrava no lugar dele a nota "O painel levar até o vencimento
× vender antes ainda está no Streamlit.". A nota sai e entra o painel:

1. **Cabeçalho:** "Tesouro Direto — levar até o vencimento ou vender antes",
   com o subtítulo "N título(s) com taxa contratada por lote" (ou "com a taxa
   de cada compra", quando os lotes vêm da Movimentação).
2. **Chips de procedência:** de que dia é o preço (curva), se a curva está
   velha, de que dia é a posição (extrato) ou até quando vão as compras da
   Movimentação.
3. **Veredito da carteira:** a pergunta, a manchete, a frase e a faixa de
   quatro números (vender tudo hoje, levar tudo até o vencimento, ganho de
   marcação líquido, imposto que a venda anteciparia).
4. **"🎯 Por título":** um card por título, com selo do veredito, motivo e as
   duas células (vender hoje × levar até o fim).
5. **Barras:** investido × líquido hoje × líquido no vencimento, por título.
6. **"📈 Título por título":** escolha do papel (padrão: o mais vantajoso de
   vender), a frase do destaque e o gráfico do papel: em cima, valor de
   mercado, valor pela taxa contratada, trajetória até o vencimento e o
   losango do líquido final; embaixo, a oscilação da marcação em %.
7. **Lacunas** do painel (lotes da Movimentação, lote sem taxa, lotes que
   divergem da custódia, sem curva, curva velha) em avisos/detalhes.

## Arquitetura

- Núcleo novo `core/investimentos_tesouro_painel_tela.py`, sem Streamlit:
  - `preparar_painel(engine, owner, *, hoje, cotacoes_de)` faz o que a view
    fazia antes de desenhar: carrega os títulos com diagnóstico, monta as
    lacunas em ordem, lê curva e cardápio, roda `ler_venda` e
    `resumo_da_carteira`, monta as séries e trajetórias e escolhe o destaque.
    Devolve `PainelVenda` (dataclass) ou `None` quando o painel não se aplica.
    Sem lotes **e** com `diagnostico["falhas"]` levanta
    `LotesDoTesouroIlegiveis` (a mesma regra de `painel_venda_aplica`).
  - Funções puras de apresentação, que hoje vivem dentro do HTML de
    `design/tesouro_painel.py`: `reais`, `chips_estado`, `kpis_hero`,
    `card_titulo`, `rotulo_curto`, `barras`, `rotulos_escolha`,
    `nome_grafico`, `grafico_titulo`.
  - `painel_para_payload(painel, hoje)` monta o dicionário da web a partir
    das mesmas funções.
- `design/tesouro_painel.py` mantém as assinaturas públicas (os testes atuais
  usam) e passa a montar HTML e figuras a partir das funções do núcleo.
- `views/investimentos.py::_painel_tesouro_venda` passa a chamar
  `preparar_painel`, registra as lacunas do núcleo no próprio módulo e
  desenha com o design, **com as mesmas chamadas `st.*`**.
- `core/investimentos_tesouro_tela.py::painel_venda_aplica` fica como está
  (a regra é a mesma; `preparar_painel` reusa `titulos_do_painel`).
- API: `montar_analise_tesouro()` troca a decisão `painel_venda_aplica` por
  `preparar_painel` lido com `ler_fonte("lotes do Tesouro", ...)`; `painel`
  substitui `nota_painel`.

## Correção de comportamento (falhas de leitura)

O Streamlit descartava `diagnostico["falhas"]`. Agora:

- **Sem lotes e com falha:** o Streamlit registra o aviso
  `tela.investimentos.tesouro_lotes_ilegiveis` ("Os lotes do Tesouro não
  puderam ser lidos (…): o painel de venda ficou de fora e os números abaixo
  são mercado × custo."), mostra o mesmo texto em `st.warning` e cai no
  caminho pobre. A API já fazia o equivalente pelo `ler_fonte`.
- **Com lotes e com falha** (o extrato não leu e a Movimentação supriu): o
  painel aparece e ganha o aviso `tela.investimentos.tesouro_lotes_leitura_parcial`
  ("Leitura parcial dos lotes do Tesouro (…): o painel mostra só o que foi
  lido."), primeiro da lista. Vale para Streamlit e web.

## Prova de equivalência

Golden gravado **antes** da extração, com dado sintético (TPRE2028,
TIPCA2029, TSELIC2027) e `date.today()` fixo, de `_painel_tesouro_venda`
inteiro: sequência de chamadas `st.*` (HTML, figuras plotly em JSON,
selectbox, caption) e sequência de lacunas, em quatro casos: extrato com curva
do dia; Movimentação com lote sem taxa, divergência e curva velha; sem curva;
sem títulos. Depois da extração tudo sai idêntico. Os casos novos de falha
ganham teste próprio. Testes da API conferem que o payload sai das mesmas
funções que alimentam o Streamlit.

## API

```
"painel_venda": bool,
"painel": null | {
  "titulo", "subtitulo",
  "chips": [{"tom": "primario"|"alerta"|"sutil"|"info", "antes", "negrito", "depois"}],
  "hero": {"veredito": "LEVAR"|"VENDER"|"SEM_RESPOSTA", "pergunta", "manchete",
           "frase", "kpis": [{"rotulo", "valor", "nota"}]},
  "titulo_cards": "Por título",
  "cards": [{"titulo", "vencimento", "veredito", "icone", "selo", "motivo",
             "celulas": [{"rotulo", "valor", "nota"}]}],
  "barras": [{"nome", "investido", "liquido_hoje", "liquido_vencimento",
              "texto_vencimento"}],
  "graficos": null | {"titulo", "nota", "pergunta", "destaque": int,
                      "frase_destaque",
                      "itens": [{"rotulo", "nome", "prazo", "titulo_reais",
                                 "titulo_oscilacao": str|null,
                                 "mercado": [{"data", "valor"}],
                                 "curva": [{"data", "valor"}],
                                 "trajetoria": [{"data", "valor"}],
                                 "final": null | {"data", "valor", "texto"},
                                 "oscilacao": [{"data", "pct"}]}]}
}
```

Datas em ISO (`_json_seguro`). Valores numéricos crus para os gráficos;
textos já formatados no Python para cards e KPIs.

## Web

`PainelVendaTesouro.tsx`, chamado por `AnaliseTesouro.tsx` quando `painel`
existe. Chips em pílulas, hero com borda na cor do veredito, faixa de quatro
KPIs, grade de cards, barras horizontais agrupadas (Recharts), `<select>`
nativo para o papel e dois gráficos (Recharts `ComposedChart` com eixo x de
tempo; a oscilação em painel próprio com a linha do zero).

## Mudanças de layout

- Chips, hero e cards seguem o desenho do Streamlit com os tokens do kit.
- Gráficos em Recharts em vez de plotly; o losango do líquido final vira um
  ponto em losango com o valor no rótulo.
- A escolha do papel é um `<select>` nativo.

## Fora de escopo

- Chat da classe (etapa 8), escrita de lotes, importação do extrato.

## Decisões fechadas

- Configurações não muda: o Streamlit segue o menu oficial.
- O cache de 30 min da série de marcação segue só no Streamlit; a API lê a
  série a cada pedido (uso local, poucos títulos).
