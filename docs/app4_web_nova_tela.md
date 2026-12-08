# App4 web: como criar uma tela nova

Receita para migrar uma tela do Streamlit para o app web (React + FastAPI).
O Dashboard Geral é o exemplo pronto: copie o formato dele.

Regra de ouro: a conta financeira mora em Python (`core/`). O TypeScript só
mostra o que a API manda.

## Passos

1. **Conta em `core/`.**
   Se a view faz conta própria, ela sobe para `core/` sem Streamlit. A view e a
   API chamam a mesma função (regra dos "gêmeos": uma conta, um lugar).
   Acrescente um teste de identidade: mesma entrada, mesmos números na tela e
   no JSON. Modelo: `tests/test_api_equivalencia_streamlit.py`.

2. **Montador do JSON em `api/<tela>_payload.py`.**
   Modelo: `api/dashboard_payload.py`.
   - Número vai cru. O formato pt-BR é do front.
   - O tom (positivo, alerta, negativo, info) é decidido em Python.
   - Fonte que falha entra na lista `avisos`, com o nome da fonte.
   - Falha da fonte base lança `TelaIndisponivel` (de `api/comum.py`). A API
     responde 503 com a mensagem em português.

3. **Roteador em `api/telas/<tela>.py`.**
   Use `APIRouter(prefix="/api")` e só rotas GET. Depois acrescente o roteador
   em `api.main.ROTEADORES` (uma linha). Escreva o teste HTTP no modelo de
   `tests/test_api_dashboard_http.py`: o `monkeypatch` troca o montador no
   módulo do roteador, e o teste confere o 200 e o 503.

4. **Tipos e busca no front.**
   Crie os tipos da resposta em `web/src/telas/<tela>/` e uma função de busca
   com `buscarJson<T>("/api/<tela>")` (de `web/src/lib/api.ts`). Os tipos
   espelham o JSON do montador: um campo novo no Python é um campo novo aqui.
   Atenção ao copiar o Dashboard: herdado do piloto, ele ainda usa
   `web/src/types.ts` e `buscarDashboard` em `web/src/lib/api.ts`. Tela nova usa
   a pasta da própria tela.

5. **Tela em `web/src/telas/<tela>/Tela.tsx`.**
   Monte sobre `CarregaDados` (carregando, erro e vazio já vêm prontos) e os
   componentes de `web/src/kit/`:
   - `Abas`, `Tabela`, `Filtros` (filtro guardado na URL);
   - `GraficoBarras`, `GraficoLinha`, `GraficoPizza`, `GraficoDispersao`;
   - `KpiCard`, `SeloFonte`, `Avisos`, `Cartao`, `Secao`.

   `buscar` pode ser uma lambda inline: ela não dispara nova busca quando muda
   de identidade. Se a busca depende de algo (ano, ticker, filtro), passe esse
   algo em `chave` (`<CarregaDados chave={ano} buscar={...}>`): quando a `chave`
   muda, a tela volta a "Carregando" e busca de novo. Sem `chave`, a busca
   roda uma vez ao montar e a cada "Tentar de novo". Armadilha: esquecer a
   `chave` faz o filtro mudar e a tela continuar mostrando o dado antigo.

   Formato pt-BR (moeda, percentual, data) só por `web/src/lib/format.ts`.
   Nenhuma regra financeira em TypeScript: nem total, nem tom, nem limite.

6. **Registro.**
   Em `web/src/telas/registro.ts`, troque `Componente: null` pelo componente da
   tela. O `id` e o rótulo já existem ali: são o espelho de `app.py::_ROTAS`, e
   `tests/test_web_rotas_espelham_app.py` barra qualquer diferença. Não mude
   id, rótulo nem ordem.

7. **Conferência lado a lado.**
   Siga o roteiro de `docs/app4_web_conferencia.md`. Abra o PR em rascunho e
   só tire do rascunho quando o CI passar.

8. **Configurações.**
   Enquanto o Streamlit for o menu oficial, as três abas de Configurações
   (Mapa do App, Documentação, Grau de Confiança) não mudam. Diga isso no PR:
   a tela web é uma segunda vitrine da mesma tela, não uma tela nova do app.

## Checagem antes do PR

```bash
py -3.12 -m pytest tests -q
py -3.12 -m ruff check api scripts/dev_web.py
cd web && npx tsc -b && npm run lint && npm test && npm run build
```

Para ver a tela com dados de demonstração:
`$env:MOCK_MODE = "true"; py -3.12 scripts/dev_web.py` e abra
http://127.0.0.1:5173.
