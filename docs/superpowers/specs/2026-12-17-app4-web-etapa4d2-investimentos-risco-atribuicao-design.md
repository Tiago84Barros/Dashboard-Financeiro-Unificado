# App4 web — Etapa 4d2: Risco da carteira e Atribuição contra a meta

A 4d levou a aba 📈 Histórico de Investimentos para a web, mas deixou de fora os
dois blocos que o Streamlit mostra logo abaixo dela: **Risco da carteira**
(`views/investimentos_risco.py`) e **Atribuição contra a meta**
(`views/investimentos_atribuicao.py`). A web mostra no lugar a nota
"Risco da carteira e Atribuição contra a meta ainda estão no Streamlit.".
Esta etapa leva os dois blocos e apaga a nota.

## O que os blocos mostram hoje (Streamlit, a referência)

### Risco da carteira (`render_risco_carteira`)

Dados: `core.carteira_risco.get_risco_carteira()` (cache por usuário, 6 h).

1. Título "#### Risco da carteira".
2. Indisponível: aviso `tela.investimentos.risco_indisponivel`
   "Série diária da carteira indisponível: {motivo}." e a info
   "Esta análise não está disponível no momento.". Para aqui.
3. Detalhe `investimentos.risco.serie_cobertura` (período, pregões, cobertura).
4. Se `pct_fora > 0`: aviso `tela.investimentos.risco_cobertura_parcial`.
5. Legenda "Os números medem só o desempenho dos investimentos: …".
6. Faixa de alerta com `alerta.texto`, cor pelo `alerta.nivel`.
7. Sem `var_1m`: aviso `tela.investimentos.risco_var_amostra_curta`.
8. Detalhes `investimentos.risco.amostras` e `investimentos.risco.formulas`.
9. Seis cards (`cartoes`): título, valor, legenda, cor.
10. Expander "📖 Como ler estes números, com os valores da sua carteira" com
    as sete explicações (`explicacoes`).
11. Gráfico: linha "TWR acumulado" `(indice − 1)` e área "Queda desde o pico"
    `−drawdown`, eixo em %.
12. Um aviso `tela.investimentos.risco_ativo_fora_da_serie` por ativo excluído
    (com `entidade`).
13. Notas `investimentos.risco.o_que_entra` (5 fixas + saltos, se houver).

### Atribuição contra a meta (`render_atribuicao_carteira`)

Dados: `core.carteira_atribuicao.get_atribuicao_carteira()`.

1. Título "#### Atribuição contra a meta".
2. Indisponível: aviso `tela.investimentos.atribuicao_indisponivel` e a info.
3. Detalhe `investimentos.atribuicao.metodologia`.
4. Legenda "Efeitos por mês fechado contra a meta de alocação da política: …".
5. Três itens: Alocação, Seleção, Interação, cada um com a explicação.
6. Com resumo: faixa `resumo_atribuicao(atr)` + " Carteira x contra y da meta.";
   aviso `tela.investimentos.atribuicao_meses_nao_contiguos` se não contíguo;
   barras empilhadas por mês completo (três efeitos em p.p.) com o losango
   "Excesso sobre a meta"; tabela "Acumulado por classe".
   Sem resumo: aviso `tela.investimentos.atribuicao_sem_mes_completo` e a info.
7. "Mês a mês": mês incompleto → aviso `tela.investimentos.atribuicao_mes_incompleto`
   e a linha "- **mm/aaaa** — sem dados suficientes, fora do acumulado.";
   mês completo → expander "{mm/aaaa} · excesso {p.p.} (carteira x, meta y)"
   com a tabela por classe (Peso real, Meta, Retorno, Referência, Medido,
   três efeitos, Total) e as notas `investimentos.atribuicao.nota_mensal`.
8. Sete notas fixas `investimentos.atribuicao.cobertura_limitacoes`.

## Desenho

### Núcleo: dois módulos de texto em `core/`

As views hoje montam os textos. Os textos vão para o núcleo, e a view e a API
passam a chamar as mesmas funções (regra dos gêmeos). Nada de Streamlit nem
Plotly no núcleo.

**`core/investimentos_risco_tela.py`** (texto e dados do bloco de risco):

- `pct(v, casas=1, sinal=False)`, `num(v, casas=2)`, `leitura_sharpe(s)`,
  `leitura_beta(b)` — movidos da view, mesmo comportamento.
- `explicacoes(risco, escapar=True) -> list[tuple[str, str]]` — o texto atual.
  Com `escapar=True` todo "R$" sai como "R\\$" (o `st.markdown` exige); com
  `escapar=False` sai "R$" literal (a web).
- `cartoes_dados(risco) -> list[dict]` — os seis cards como
  `{id, titulo, valor, detalhe, tom}`. `valor` e `detalhe` são as strings de
  hoje. `tom` troca a cor CSS da view: primary → `positivo`, danger →
  `negativo`, warning → `alerta`, texto → `texto`.
- `tom_alerta(nivel)` — `atual_excede` → `negativo`, `excedido` → `alerta`,
  `dentro` → `positivo`, outro → `info`.
- Textos: `LEGENDA`, `DETALHE_FORMULAS`, `TEXTO_INDISPONIVEL`,
  `aviso_indisponivel(risco)`, `detalhe_serie_cobertura(risco)`,
  `aviso_cobertura_parcial(risco) -> str | None`,
  `aviso_var(risco) -> str | None`, `detalhe_amostras(risco)`,
  `avisos_excluidos(risco) -> list[tuple[str, str]]` (texto, ticker),
  `notas_o_que_entra(risco) -> list[str]`.
- `serie_grafico(serie) -> list[dict]` — `{data: "AAAA-MM-DD", twr, queda}` em
  fração (`indice − 1` e `−drawdown`).
- `montar_risco_tela(risco) -> dict` — junta tudo para a API (formato abaixo).

**`core/investimentos_atribuicao_tela.py`** (texto e dados da atribuição):

- `NOME_EFEITO`, `EXPLICA_EFEITO` — movidos da view.
- `pct(v, casas=2, sinal=False)`, `pp(v)` — os da view ("—" para ausente).
- `linhas_classe(efeitos, extra=None) -> list[dict]` — a tabela de hoje, com as
  mesmas chaves ("Classe", extras, "Alocação", "Seleção", "Interação", "Total").
- Textos: `TEXTO_INDISPONIVEL`, `aviso_indisponivel(atr)`,
  `detalhe_metodologia(atr)`, `legenda(atr)`, `itens_efeito() -> list[tuple[str, str]]`,
  `faixa_resumo(atr) -> str | None`, `AVISO_NAO_CONTIGUO`, `AVISO_SEM_MES`,
  `aviso_mes_incompleto(m)`, `TEXTO_MES_INCOMPLETO`, `titulo_mes(m)`,
  `extra_mes(m)`, `notas_mes(m) -> list[str]`, `notas_limitacoes(atr) -> list[str]`.
- `grafico_meses(meses) -> list[dict]` — por mês completo
  `{mes: "mm/aaaa", alocacao, selecao, interacao, excesso}` em fração.
- `montar_atribuicao_tela(atr) -> dict` — junta tudo para a API.

As views ficam só com `st.*`, Plotly e `aviso_lacuna`/`detalhe_tecnico`, com
os mesmos `codigo=` e a mesma ordem. `views.investimentos_risco` continua
expondo `cartoes`, `explicacoes`, `_leitura_sharpe` e `_leitura_beta` (o teste
existente as usa): `cartoes` monta o HTML a partir de `cartoes_dados`.

### API

- `GET /api/investimentos/risco` → `montar_risco()`.
- `GET /api/investimentos/atribuicao` → `montar_atribuicao()`.
- Leitura por `ler_fonte`: se o leitor levantar erro, o bloco sai indisponível
  com o aviso da fonte, nunca 500.
- `montar_historico()` perde `nota_pendente` (e `NOTA_PENDENTE` some).

Formato do risco:

```
{disponivel: true, cartoes: [6 × {id, titulo, valor, detalhe, tom}],
 legenda, alerta: {texto, tom}, explicacoes: [{titulo, texto}],
 serie: [{data, twr, queda}], avisos: [str], detalhes: [str]}
{disponivel: false, texto: TEXTO_INDISPONIVEL, avisos: [str]}
```

Formato da atribuição:

```
{disponivel: true, legenda, efeitos: [{nome, texto}], resumo: str | null,
 info: str | null, grafico: [{mes, alocacao, selecao, interacao, excesso}],
 acumulado: [linhas de string], meses: [
   {rotulo, completo: true, titulo, linhas: [...], notas: [str]} |
   {rotulo, completo: false, texto}],
 avisos: [str], detalhes: [str]}
{disponivel: false, texto: TEXTO_INDISPONIVEL, avisos: [str]}
```

As linhas de tabela vêm como strings formatadas pelo núcleo (as mesmas da
tela, com "—" para ausente). As chaves das linhas viram snake_case na API:
`classe`, `peso_real`, `meta`, `retorno`, `referencia`, `medido`, `alocacao`,
`selecao`, `interacao`, `total`.

### Web

- `web/src/telas/investimentos/Risco.tsx` e `Atribuicao.tsx`, cada um com seu
  `CarregaDados`, abaixo do conteúdo da aba Histórico (`Historico.tsx`), na
  mesma ordem do Streamlit. A nota pendente sai.
- Risco: título, `Avisos`, grade de seis `KpiCard`, legenda, faixa de alerta
  (borda esquerda na cor do `tom`), `<details>` "📖 Como ler estes números, com
  os valores da sua carteira" com `TextoSimples`, `GraficoLinha` com a série
  `queda` em área, "Detalhe técnico" com os detalhes.
- Atribuição: título, legenda, itens dos efeitos, faixa do resumo, `Avisos`,
  `GraficoBarras` empilhado com sinal (positivos acima, negativos abaixo,
  como o `barmode="relative"`), excesso na dica, tabela "Acumulado por
  classe", "Mês a mês" em `<details>`, "Detalhe técnico".
- Kit: `Serie.area?: boolean` no `GraficoLinha` (passa a `ComposedChart`);
  `sinal?: boolean` (`stackOffset="sign"`) e `extrasTooltip` no
  `GraficoBarras`. Cada mudança do kit ganha teste.
- Formatação só por `lib/format.ts`: `percentualDeFracao(v, 2)` na série do
  risco e `pontosPercentuais` nas barras.

## Mudanças de layout (permitidas, registradas no PR)

1. Avisos de cada bloco juntos no topo do bloco, e não espalhados entre os
   elementos.
2. Detalhes técnicos de cada bloco juntos num "Detalhe técnico" no fim do bloco.
3. Cards em grade responsiva (3 colunas no desktop), e não duas linhas fixas
   de `st.columns(3)`.
4. O losango "Excesso sobre a meta" vira linha da dica de cada barra.
5. O mês incompleto aparece como linha simples dentro de "Mês a mês", com o
   mesmo texto.

## Fora do escopo

- Mudar qualquer número, regra ou texto do risco ou da atribuição.
- As três abas de Configurações: o menu oficial ainda é o Streamlit.
- Escrita (salvar política, meta): a web segue só leitura.
