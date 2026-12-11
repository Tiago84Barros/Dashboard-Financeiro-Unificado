# Etapa 4e3b-2 — painel de venda do Tesouro (plano)

Desenho: `docs/superpowers/specs/2026-12-11-app4-web-etapa4e3b2-tesouro-painel-venda-design.md`.

## Restrições globais

- Dado sintético só (TPRE2028, TIPCA2029, TSELIC2027, valores redondos): o
  repositório é público.
- API só GET, sem escrita, sem LLM, sem raspagem; lacunas viram
  `avisos`/`detalhes`, nunca `registrar_lacuna`.
- Nenhuma regra financeira no front: textos e números chegam prontos.
- Configurações não muda nesta etapa.

## Tarefa 1 — golden do painel atual

- `tests/test_tesouro_painel_golden.py` + `tests/fixtures/tesouro_painel_golden.json`.
- Troca `st`, `aviso_lacuna`, `detalhe_tecnico`, `_secao_titulo_orig`,
  `_serie_marcacao`, `get_engine`, `curva_disponivel`, `titulos_ofertados` e
  `titulos_do_painel`; fixa `datetime.date.today()`.
- Casos: extrato com curva do dia; Movimentação com lote sem taxa,
  divergência e curva velha; sem curva; sem títulos.
- Grava com o código antigo (`GRAVAR_GOLDEN=1`), confere que reproduz.

## Tarefa 2 — núcleo e religação

- `core/investimentos_tesouro_painel_tela.py` com `PainelVenda`,
  `preparar_painel`, as funções puras e `painel_para_payload`.
- `design/tesouro_painel.py` monta HTML e figuras a partir do núcleo.
- `views/investimentos.py::_painel_tesouro_venda` usa `preparar_painel`.
- Falhas de leitura: aviso de leitura parcial e de lotes ilegíveis.
- Testes: golden idêntico, `tests/test_tesouro_venda.py` e
  `tests/test_tesouro_lotes_movimentacao.py` verdes, testes novos do núcleo.

## Tarefa 3 — API

- `api/investimentos_payload.py::montar_analise_tesouro` usa
  `preparar_painel` + `painel_para_payload`; sai `nota_painel`, entra `painel`.
- `NOTA_PAINEL` sai do núcleo da 4e3b-1.
- Testes em `tests/test_api_investimentos_tesouro.py`.

## Tarefa 4 — web

- `web/src/telas/investimentos/PainelVendaTesouro.tsx` (+ teste), tipos em
  `tipos.ts`, `AnaliseTesouro.tsx` chama o painel.
- vitest, tsc, oxlint e build verdes.

## Tarefa 5 — PR

- Corpo lista as mudanças de layout e diz por que Configurações não muda.
- CI verde → pronto para revisão → Codex sem achado → merge.
