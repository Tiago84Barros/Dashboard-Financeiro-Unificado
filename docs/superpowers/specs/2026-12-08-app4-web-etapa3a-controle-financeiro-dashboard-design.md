# App4 web, etapa 3a: Controle Financeiro, aba Dashboard (só leitura)

Data: 2026-12-08. Segue `docs/app4_web_nova_tela.md` e o desenho geral
`2026-12-08-app4-web-migracao-design.md`.

## Escopo

- Entra: o casco da tela "💰 Controle Financeiro" com as 7 seções do Streamlit
  (`📊 Dashboard`, `📈 Análises`, `🧾 Tabelas`, `📅 A pagar e receber`,
  `💳 Cartão de Crédito`, `🧮 IPCA Pessoal`, `🧺 IPCA Pessoal v2`), o seletor de
  mês e a aba **Dashboard** completa em leitura.
- As outras seis seções mostram "em breve, use o Streamlit" (3b a 3e e etapa 3g).
- Fica no Streamlit (etapa de escrita, com desenho de segurança próprio): o
  formulário "Salvar lançamento" da barra lateral e o modo "Habilitar edição dos
  lançamentos". A tela web mostra um aviso de que a edição segue no Streamlit.
- Fora: chat financeiro, conciliação, qualquer gravação.

## Regras que saem da view para `core/controle_financeiro_painel.py`

Uma cópia só. A view do Streamlit passa a importar de lá (regra dos gêmeos).

| Função | Regra (igual à de hoje na view) |
|---|---|
| `tom_comprometido(pct)` | `None` → `info`; < 60 → `positivo`; < 80 → `alerta`; senão `negativo` |
| `descricao_saldo(status, investido_mes)` | "Receitas − despesas; aportes não são despesas." + frase de `aportes_excedem_sobra` + "Investido no mês: R$ …" quando > 0 |
| tom do saldo | reaproveita `core.dashboard_geral_calc.tom_saldo` (teste prova que `_cor_saldo_caixa` da view concorda) |
| `pct_da_renda(gasto, receitas)` | `round(gasto / receitas * 100, 1)`; `None` se `receitas <= 0` |
| `ultimos_seis(historico)` | `historico[-6:]` |
| `lancamentos_manuais(transacoes)` | só `source == "manual"` (padrão "manual"); recorte de 30 (`LIMITE_ULTIMOS`) e total |
| `rotulo_tipo(tx)` / `tom_lancamento(tx)` | `tipo_label` ou entrada/saída; income → positivo, investment → info, transfer → neutro, resto → negativo |
| `opcoes_mes(n, hoje)` / `indice_periodo_com_dados(opcoes, historico)` | movidas da view; a view mantém os nomes antigos como apelidos (testes existentes seguem verdes) |

Testes de equivalência: tabela com o comportamento antigo congelado, mais os
testes atuais da view sem mudança.

## API (só GET, 127.0.0.1)

- `GET /api/controle-financeiro/base`: `opcoes_mes` (12), `mes_padrao`
  (mais recente com dados), `secoes` (id, rótulo, `disponivel`), `avisos`.
  Histórico que falha vira aviso e o padrão cai no mês atual.
- `GET /api/controle-financeiro/dashboard?ano=&mes=` (422 se fora da faixa):
  `meta` (fonte e tom: "Dados reais" positivo, "Fallback (mock)" negativo,
  "Modo mock" alerta; aviso de mês sem lançamentos liquidados quando a fonte é
  real), `kpis` (renda, despesas, saldo, comprometido; cada um com valor cru,
  tom e descrição), `categorias` (nome, gasto, pct_renda), `historico_6m`
  (ano, mes, rótulo, receitas, despesas, investimentos), `lancamentos`
  (linhas, total, limite), `avisos`.
- Fonte base: `get_controle`. Falha → `TelaIndisponivel` (503). Fontes
  secundárias: `get_cashflow_mensal_estrito` (nunca o leitor que engole erro).
  Falha vira aviso; os aportes ficam `null` e o status do saldo só vale para
  déficit. Dado ausente é `null`, nunca zero.
- `_ler` existe duas vezes (`dashboard_payload`, `controle_cnpj_payload`):
  mover para `api/comum.py::ler_fonte` e as duas importarem de lá.

## Front

`web/src/telas/controle_financeiro/`: `Tela.tsx` (casco com `Abas`),
`Dashboard.tsx`, `api.ts`, `tipos.ts`. Mês na URL (`?mes=AAAA-MM`, valor
inválido cai no padrão). Usa `KpiCard`, `GraficoBarras` (horizontal se o kit
permitir; senão barras), `GraficoLinha`, `Tabela`, `SeloFonte`, `Avisos`.
Tom `neutro` novo em `Tom` e `--cor-neutro` no CSS. Registro: `Componente`
passa a ser a tela nova.

## Conferência e Configurações

- Seção nova em `docs/app4_web_conferencia.md` (tabela em branco, sem valores reais).
- As três abas de Configurações **não mudam**: o menu oficial segue o Streamlit.
  Mudam na etapa 8. O PR diz isso.
- Repositório público: só dados sintéticos em testes, comentários e capturas.

## Riscos conhecidos

- `get_controle` cai em mock quando não há principal; o selo de fonte mostra.
- O gráfico de 6 meses do Streamlit usa o campo `investimentos` do histórico
  (não `fluxo_inv`); o web usa o mesmo campo.
