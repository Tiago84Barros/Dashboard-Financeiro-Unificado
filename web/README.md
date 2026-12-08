# App4 web

Versão web do app4 (React + FastAPI). Só roda na sua máquina (`127.0.0.1`).
O Streamlit continua sendo a referência e o menu oficial.

O Dashboard Geral é a primeira tela das nove. As outras mostram "em breve"
até serem migradas.

## Rodar

Na primeira vez, rode `npm install` em `web/`. Depois, na raiz do repositório:

`py -3.12 scripts/dev_web.py`

O script sobe a API (porta 8000) e o front (porta 5173). Ctrl+C derruba os
dois. Para dados de demonstração, defina `MOCK_MODE` antes:
`$env:MOCK_MODE = "true"`.

Depois abra http://127.0.0.1:5173.

## Testes

- Front, em `web/`: `npx tsc -b`, `npm run lint`, `npm test` e `npm run build`.
- API e script de dev, na raiz:
  `py -3.12 -m pytest tests/test_api_*.py tests/test_web_rotas_espelham_app.py tests/test_dev_web.py`.

## Tela nova

Receita passo a passo: [`docs/app4_web_nova_tela.md`](../docs/app4_web_nova_tela.md).
Roteiro de conferência com o Streamlit:
[`docs/app4_web_conferencia.md`](../docs/app4_web_conferencia.md).

## Medição

Tempos lado a lado com o Streamlit: [`docs/piloto_web_medicao.md`](../docs/piloto_web_medicao.md).
