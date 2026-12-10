# App4 web, etapa 4b: Investimentos, cenário macro e dependências macro (só leitura)

Data: 2026-12-14. Segue `docs/app4_web_nova_tela.md`, o desenho geral
`2026-12-08-app4-web-migracao-design.md` e o da etapa 4a
(`2026-12-13-app4-web-etapa4a-investimentos-dashboard-design.md`).

## Escopo

Continua a aba **Dashboard** de 📈 Investimentos, depois de
"🟠 Distribuição do Portfólio", com três seções de `_tab_dashboard`:

1. **🌐 Cenário Macroeconômico**: os seis indicadores (SELIC, IPCA 12M, CDI,
   USD / BRL, IBOVESPA, S&P 500) e a nota de fontes.
2. **📐 Dependências Macro do Portfólio**: a sensibilidade da carteira a seis
   fatores, de 0 a 100 cada, com faixa (alta, moderada, baixa), o alerta de
   concentração e a leitura por fator.
3. **🧭 Ativos expostos aos fatores macro**: escolha do fator, gráfico e
   tabela das 12 posições que mais contribuem para ele.

Fica para a etapa **4c**: 🧬 Correlação entre ativos (matriz, pares, faixas
de confiança, carregadores de preço). É a parte mais pesada da aba (até 28
séries de preço por yfinance, com reserva no banco e PU do Tesouro pela
curva) e merece etapa própria. A nota do fim da aba passa a dizer
"Correlação entre ativos ainda está no Streamlit.".

A numeração seguinte anda uma casa: 4d Histórico, 4e Análise, 4f Imposto de
Renda; depois Inteligência dos Ativos e Portfólio Global.

## Fonte e identidade

| Fonte | Leitor | Falha |
|---|---|---|
| Indicadores macro | `core.investimentos_macro.buscar_indicadores_macro()` (sai de `views/investimentos.py::_get_macro_dados`, sem mudar a conta) | Cada indicador que falha vira `None`; a tela diz "indisponível", nunca um valor fixo (regra que já vale no Streamlit). A rota não dá 503: os indicadores não dependem da carteira. |
| Carteira | `core.investimentos.get_carteira()` (a mesma da 4a) | `data_source == "error"` → `TelaIndisponivel` (503) na rota de dependências. |

Indicadores macro não são do usuário: são públicos (BCB/SGS e Yahoo). O
Streamlit guarda 15 minutos (`user_cache_data(ttl=900)`). A API guarda o
mesmo tempo num cache em memória do processo, sem Streamlit, com trava para
duas abas não buscarem ao mesmo tempo. O teste esvazia esse cache.

## Regras que saem da view para `core/investimentos_macro.py`

Módulo novo, sem Streamlit e sem Plotly. A view passa a chamar estas funções
e mantém os nomes antigos importáveis (`# noqa: F401 - nome antigo segue
importável`), porque os testes atuais os usam.

| Hoje na view | No core | Observação |
|---|---|---|
| `_MACRO_FATORES`, `_MACRO_COEF` | `FATORES`, `COEFICIENTES` | Mesmos valores e a mesma ordem do dict, que decide o casamento por substring. |
| `_macro_coefs_for_class` | `coeficientes_da_classe(classe)` | Primeiro casamento de substring em `classe.lower()`, na ordem do dict; senão `default`. |
| `_calc_dependencias_macro` | `dependencias_macro(por_classe)` | `[{"fator", "exposicao"}]`, `exposicao = round(Σ pct/100 × coef × 100, 1)`; `[]` sem `por_classe`. A view usava um laço próprio igual ao `_macro_coefs_for_class`; os dois passam a usar `coeficientes_da_classe` (gêmeo eliminado). |
| `_calc_dependencias_macro_ativos` | `dependencias_macro_ativos(posicoes)` | Lista de dicts com as chaves de hoje (`Ticker`, `Ativo`, `Rotulo`, `Nome`, `Classe`, `Peso (%)`, `Valor`, um campo por fator, `Exposicao Total`). A view faz `pd.DataFrame(...)` disso, como antes. Posição com peso ≤ 0 fica fora. |
| `_faixa_sensibilidade` | `faixa_sensibilidade(v)` | Devolve `(rótulo, tom)`: ≥ 70 → ("Alta", "negativo"); ≥ 50 → ("Moderada", "alerta"); senão ("Baixa", "info"). A view traduz o tom na cor de antes. |
| `_sensibilidade_da_classe` | `sensibilidade_da_classe(classe, fator)` | `round(coef × 100, 0)`; `0.0` para fator desconhecido. |
| cor das barras de `_fig_macro_ativos` | `tom_contribuicao(v)` | ≥ 10 → "negativo"; ≥ 5 → "alerta"; senão "info". |
| `sort_values(fator).head(12)` da tabela e do gráfico | `ranking_do_fator(linhas, fator, n=12)` | Ordem decrescente da contribuição, **estável** (empate fica na ordem das posições). O pandas usava quicksort, que não garante ordem no empate; a diferença só aparece com contribuições iguais. |
| `_is_rf_ou_tesouro`, `_label_tesouro_codigo` | já existem em `core/dashboard_geral_calc.py` (`is_rf_ou_tesouro`, `label_tesouro_codigo`), idênticos | A view passa a importar de lá (gêmeos eliminados). |
| `_asset_display_label` | `rotulo_ativo_macro(pos)` | **Não é gêmeo** de `dashboard_geral_calc.portfolio_position_label`: para renda fixa com nome igual ao ticker, este devolve o ticker; o outro devolve "classe ticker" quando o ticker não começa por letra. Fundir mudaria o rótulo de uma das telas. Fica separado, com o motivo no docstring e no PR. |
| `_short_asset_label` (48, "...") | `rotulo_curto_macro(texto)` | **Não é gêmeo** de `dashboard_geral_calc.short_asset_label` (30, "…"): tamanho e reticências diferentes por tela. Mesmo motivo acima. |
| textos da seção | constantes e funções de texto | Ver abaixo. A view e a API usam os mesmos. |

Textos que passam a morar no core (verbatim do Streamlit, hoje inline):

- `TITULO_MACRO = "🌐 Cenário Macroeconômico"`, `SUB_MACRO = "Dados atualizados a cada 15 minutos"`.
- `FONTES_MACRO`: "Fontes: BCB/SGS (SELIC, IPCA, CDI; PTAX como reserva do câmbio) · Yahoo Finance (câmbio, bolsas). Fonte fora do ar aparece como indisponível, nunca como valor fixo."
- `INDICADORES_MACRO`: as seis definições `(chave, título, detalhe, tom)`:
  - `selic`, "SELIC", "Meta SELIC a.a.", "negativo"
  - `ipca_12m`, "IPCA 12M", "Acumulado 12 meses", "alerta"
  - `cdi`, "CDI", "CDI anualizado (base 252)", "alerta"
  - `usdbrl`, "USD / BRL", "Câmbio atual", "info"
  - `ibovespa`, "IBOVESPA", "Índice Bovespa (pts)", "positivo"
  - `sp500`, "S&P 500", "Índice S&P 500 (pts)", "positivo"
- `explicacao_dependencias(soma)`: o texto do `st.info` com
  `{soma:.0f}`.
- `alerta_concentracao(deps)`: o texto do `st.warning` quando o maior fator
  tem `exposicao >= 60`; `None` abaixo disso ou sem `deps`.
- `COMO_CALCULA_DEPENDENCIAS`: o `st.caption` "Como é calculado: ...".
- `SEM_ALOCACAO = "Sem dados de alocação para calcular dependências macro."`
- `LEGENDA_FAIXAS`: `[("70–100 alta", "negativo"), ("50–69 moderada", "alerta"), ("0–49 baixa", "info")]`.
- `explicacao_ativos(total, fator)`: o texto do `st.info` "**Como ler os números:** ..." com `{total:.0f}` e o fator.
- `NOTA_ATIVOS`: o `st.caption` "Sensibilidades são coeficientes fixos por classe ...".
- `AJUDA_PESO`, `AJUDA_SENSIBILIDADE`, `AJUDA_CONTRIBUICAO`: os três `help` da tabela.

O markdown do Streamlit (`**negrito**`, `*itálico*`, `` `código` ``) fica no
texto. O front mostra esses textos com `TextoSimples`, que já trata negrito e
itálico e passa a tratar `` `código` `` (vira `<code>`, nunca HTML injetado).

`buscar_indicadores_macro()` é o corpo de `_get_macro_dados` sem o
decorador: SGS 432 (janela 15), 13522 (120), 4389 (15); Yahoo
`USDBRL=X`, `^BVSP`, `^GSPC` com `history(period="5d")`, último `Close`
arredondado a 2; reserva PTAX `ultimo_valor_sgs(1, janela_dias=10)`
arredondada a 4 quando o câmbio do Yahoo falha. A view fica com
`_get_macro_dados = user_cache_data(ttl=900)(...)` chamando a função do
core.

## API

### `GET /api/investimentos/macro`

Não lê a carteira. Cache de 900 s no processo.

```json
{
  "titulo": "🌐 Cenário Macroeconômico",
  "subtitulo": "Dados atualizados a cada 15 minutos",
  "kpis": [
    {"id": "selic", "titulo": "SELIC", "valor": 15.0, "formato": "percentual",
     "detalhe": "Meta SELIC a.a.", "tom": "negativo"}
  ],
  "fontes": "Fontes: BCB/SGS ...",
  "avisos": []
}
```

Formatos dos KPIs: `selic`, `ipca_12m`, `cdi` → `percentual`; `usdbrl` →
`cambio` (novo: "R$ " + 4 casas); `ibovespa`, `sp500` → `milhares` (novo:
valor / 1000 com 1 casa e "k"). `valor: null` quando o indicador falhou.
`avisos` fica vazio: o "indisponível" já está no card, igual ao Streamlit.

### `GET /api/investimentos/dependencias`

Lê a carteira (503 se falhar, como as rotas da 4a).

```json
{
  "fatores": [
    {"fator": "Brasil / Risco Fiscal", "exposicao": 71.5, "faixa": "Alta", "tom": "negativo"}
  ],
  "soma": 250.4,
  "explicacao": "**Cada fator tem escala própria, de 0 a 100.** ...",
  "alerta": "⚠️ Sensibilidade alta a **...**: 72 de 100 — ...",
  "leitura": [{"fator": "...", "exposicao": 71.5, "faixa": "Alta", "tom": "negativo"}],
  "legenda_faixas": [{"rotulo": "70–100 alta", "tom": "negativo"}],
  "como_calcula": "Como é calculado: ...",
  "vazio": null,
  "ativos": {
    "fator_padrao": "Brasil / Risco Fiscal",
    "por_fator": {
      "Brasil / Risco Fiscal": {
        "total": 71.5,
        "explicacao": "**Como ler os números:** ...",
        "linhas": [
          {"ticker": "AAAA3", "ativo": "AAAA3", "rotulo": "AAAA3", "classe": "Ações BR",
           "peso": 30.0, "sensibilidade": 90.0, "contribuicao": 27.0, "tom": "negativo"}
        ]
      }
    },
    "nota": "Sensibilidades são coeficientes fixos ...",
    "ajuda": {"peso": "...", "sensibilidade": "...", "contribuicao": "..."}
  },
  "avisos": []
}
```

- `fatores` na ordem de `FATORES` (a ordem do gráfico); `leitura` é a mesma
  lista em ordem decrescente de exposição (a coluna "Leitura por fator").
- Sem `por_classe`: `fatores = []`, `leitura = []`, `soma = 0`,
  `explicacao`, `alerta` e `como_calcula` nulos, `vazio = SEM_ALOCACAO`.
- `ativos = null` quando nenhuma posição tem peso > 0 (o Streamlit esconde a
  seção). `fator_padrao` é o fator de maior exposição (o primeiro, no
  empate, como o `max` do Python); sem `deps`, o primeiro de `FATORES`.
- `total` de cada fator é a soma das contribuições de **todas** as
  posições (não só das 12), como no Streamlit; `linhas` são as 12 maiores.
- A API manda os seis fatores prontos: o front só troca qual mostra. Nenhuma
  conta no front.
- `avisos` não repete os avisos da carteira: a 4a os mostra no cabeçalho,
  pela rota `/base`. Aqui sobe só o que for desta rota (hoje, lista vazia).

## Front

Dentro de `web/src/telas/investimentos/`:

- `tipos.ts`: `MacroInvest`, `DependenciasInvest`, `FatorDep`,
  `LinhaAtivoMacro`; `FormatoKpi` ganha `"cambio"` e `"milhares"`.
- `api.ts`: `buscarMacro()`, `buscarDependencias()`.
- `valorKpi.ts`: trata os dois formatos novos com `lib/format.ts`
  (funções novas `cambio` e `milhares` lá, pt-BR) e aceita um texto para o
  valor nulo (`"indisponível"` no macro; `"—"` continua o padrão da 4a).
- `Macro.tsx`: duas `CarregaDados`, uma por rota, para os indicadores lentos
  não segurarem as dependências.
  - Seção "🌐 Cenário Macroeconômico": grade de seis `KpiCard` (mesma grade
    por largura da 4a) e a nota de fontes como `detalhe técnico` recolhido.
  - Seção "📐 Dependências Macro do Portfólio": a explicação em caixa
    informativa, o alerta (se houver), as barras deitadas de 0 a 100 com a
    cor do tom e o rótulo "{v}/100 · {faixa}", a coluna "Leitura por fator"
    com a legenda das faixas, e a nota "Como é calculado".
  - Seção "🧭 Ativos expostos aos fatores macro": seletor "Fator macro"
    (começa em `fator_padrao`), a explicação do fator, gráfico de barras
    deitadas (12, cor do tom, rótulo "{v} p.p.") e a tabela Ativo, Ticker,
    Classe, Peso na carteira, Sensib. classe, Contribuição (p.p.), com as
    ajudas no cabeçalho (atributo `title`), e a nota.
- `Dashboard.tsx` mostra `<Macro />` depois da Distribuição; a nota do fim
  da aba vem da API como antes.
- Barras com cor por item: um componente do kit, `GraficoBarrasFaixa`
  (Recharts `Bar` com `Cell` por item, eixo numérico fixo opcional, rótulo
  de texto pronto por item). O `GraficoBarras` atual pinta por série, não por
  item, e formata como moeda.

## Testes e conferência

- `tests/test_investimentos_macro.py` (core): valores fixos sobre carteira
  sintética; equivalência com o código antigo (cópia literal das funções
  antigas dentro do teste, comparando saída a saída em casos com cada
  classe, classe desconhecida, peso zero, renda fixa com nome igual ao
  ticker, Tesouro, rótulo longo); soma das contribuições = exposição do
  fator; `buscar_indicadores_macro` com SGS e Yahoo falsos (todos falham →
  todos `None`; Yahoo sem câmbio → PTAX com 4 casas).
- `tests/test_investimentos_payload.py`: as duas rotas novas (forma,
  `None` vira `valor: null`, cache de 900 s chama a fonte uma vez, carteira
  com erro → 503 em dependências, macro não depende da carteira, sem
  `por_classe` → `vazio`, `ativos` nulo sem peso, `fator_padrao`, totais).
- `tests/test_investimentos_analise_ui.py`: os testes que inspecionam o
  texto da view passam a olhar as constantes do core e que a view as usa.
- AppTest da view continua passando (a tela Streamlit não muda).
- Vitest: `Macro.test.tsx` (indicador nulo mostra "indisponível", troca de
  fator troca linhas e explicação sem conta no front, alerta só quando
  vem, vazio), `valorKpi` com os formatos novos, `GraficoBarrasFaixa`.
- `docs/app4_web_conferencia.md`: seção nova com o que conferir contra o
  Streamlit (os seis indicadores, as seis barras, o fator padrão, a tabela
  do fator escolhido e o total).
- Dados de teste só sintéticos (repositório público).
- As três abas de Configurações não mudam: o menu oficial ainda é o
  Streamlit. O PR diz isso.

## Layout

Mudanças de forma, não de número nem de texto, registradas no PR:

- Indicadores macro em `KpiCard` (os mesmos cards da 4a), números em pt-BR
  ("130,5k", "R$ 5,4321"); o Streamlit usava formato americano ("130.5k").
- "Leitura por fator" ao lado do gráfico em tela larga, embaixo em tela
  estreita.
- Tabela dos ativos com cabeçalho fixo e ajuda no `title` do cabeçalho.
