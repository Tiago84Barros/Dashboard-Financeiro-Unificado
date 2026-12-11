# App4 web 4e4 — Ações, FIIs e Alertas: plano

Spec: `docs/superpowers/specs/2026-12-11-app4-web-investimentos-acoes-fiis-alertas-design.md`.

## Restrições globais

- API só GET em 127.0.0.1; nada de escrita; nada de `registrar_lacuna`,
  `aviso_lacuna`, `detalhe_tecnico` na API.
- Fundamentus e yfinance permitidos só nestas três rotas.
- Front sem lógica financeira; sem `dangerouslySetInnerHTML`.
- Dado sintético nos testes (AAAA3, BBBB4, CCCC11, ZZZZ34).
- Configurações não mudam (Streamlit é o menu oficial).

## Tarefas

1. **Golden antes da extração** — `tests/test_fundamentos_cards_golden.py` grava
   `tests/fixtures/fundamentos_cards_golden.json`: HTML de `_stock_card_html` e
   `_fii_card_html` em casos que cobrem cada chip e cada tom, e o HTML da lista
   de alertas montada com `_f_alert_html` na ordem vermelho → azul.
2. **Núcleo** — `core/investimentos_fundamentos_tela.py` com filtros, cards
   como dado e consolidação dos alertas; testes em
   `tests/test_investimentos_fundamentos_tela.py`.
3. **Religar o Streamlit** — os cards viram desenho do dado; as três subabas
   usam os filtros e os carregadores únicos; golden verde.
4. **API** — `montar_analise_acoes`, `montar_analise_fiis`,
   `montar_analise_alertas` em `api/investimentos_payload.py`, cache com TTL,
   rotas em `api/telas/investimentos.py`; testes de payload e HTTP com dublês.
5. **Web** — tipos, `api.ts`, `CardFundamentos`, três telas, roteamento em
   `Analise.tsx`; vitest, tsc, oxlint, build.
6. **PR** — corpo com as mudanças de layout, os gêmeos corrigidos e a seção
   `## Aviso removido` quando couber; CI, Codex, merge.
