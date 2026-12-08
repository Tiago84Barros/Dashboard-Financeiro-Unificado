# Piloto web — Dashboard Geral

Só roda na sua máquina (`127.0.0.1`). O Streamlit continua sendo a referência.

## Rodar

1. API (na raiz do repositório):
   `py -3.12 -m api.main`
   Para dados de demonstração: `$env:MOCK_MODE = "true"` antes.
2. Front (em `web/`):
   `npm install` (primeira vez) e `npm run dev`
3. Abrir http://127.0.0.1:5173

## Testes

`npm test` (front) e `py -3.12 -m pytest tests/test_api_*.py` (API).

## Medição

Tempos lado a lado com o Streamlit: [`docs/piloto_web_medicao.md`](../docs/piloto_web_medicao.md).
