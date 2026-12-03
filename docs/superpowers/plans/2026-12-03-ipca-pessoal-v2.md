# IPCA Pessoal v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implementar uma cesta manual de subitens com cálculo Laspeyres puro e interface v2 isolada da v1.

**Architecture:** O núcleo v2 fica em `core/ipca_pessoal_v2/`; catálogo e série são artefatos locais, snapshot é canônico e imutável, e a view apenas apresenta e coleta dados. A persistência remota é um adaptador com SQL parametrizado e migration aditiva não executada.

**Tech Stack:** Python 3.11, Decimal/Fraction, gzip/json/sha256, SQLAlchemy, Streamlit, pytest e ruff.

**Spec:** `docs/superpowers/specs/2026-12-03-ipca-pessoal-v2-design.md`

## Global Constraints

- Preservar sem alteração `core/ipca_pessoal.py` e gerar baseline de regressão sintético antes da integração.
- Motor não chama rede; dados ausentes não podem virar zero.
- Toda persistência é privada por proprietário, parametrizada e sem registrar conteúdo financeiro.
- Sem migração executada, publicação, push, credenciais ou despesas privadas.
- Fixture de catálogo oficial só pode conter dado público SIDRA verificável; se a rede estiver indisponível, ausência é explícita.
- A sétima aba deve atualizar Mapa do App, Documentação e Grau de Confiança.

## Review Focus

- Um `"-"` do SIDRA deve significar zero, enquanto `".."` e `"X"` devem permanecer ausentes.
- Uma folha sem variação relevante deve produzir intervalo/cobertura, nunca média com zero implícito.
- Reenviar snapshot canonicamente igual deve produzir um único hash e nenhuma escrita duplicada.
- Pesos pessoais devem continuar somando um após normalização e mudanças de ordem.
- A view não pode criar uma cesta com pesos padrão ou mostrar valor numérico sem catálogo/série suficiente.

### Task 1: Baseline v1 e núcleo v2

**Files:**
- Create: `core/ipca_pessoal_v2/__init__.py`, `catalogo.py`, `snapshot.py`, `motor.py`
- Create: `scripts/coletar_catalogo_sidra.py`
- Create: `tests/test_ipca_pessoal_v2_catalogo.py`, `tests/test_ipca_pessoal_v2_snapshot.py`, `tests/test_ipca_pessoal_v2_motor.py`, `tests/test_ipca_pessoal_regressao.py`

**Interfaces:**
- Produces `CatalogoIpca`, `SnapshotPessoal`, `calcular_laspeyres` e serializadores canônicos para a view.

- [ ] Escrever os testes falhos de catálogo, snapshot, recorrência, acumulado por item, incerteza e regressão v1.
- [ ] Executar os testes v2 e confirmar falha por módulos ausentes.
- [ ] Implementar os módulos puros e o coletor, com fixture somente se o dado público for verificável no ambiente.
- [ ] Executar `pytest tests/test_ipca_pessoal_v2_catalogo.py tests/test_ipca_pessoal_v2_snapshot.py tests/test_ipca_pessoal_v2_motor.py tests/test_ipca_pessoal_regressao.py -q`.

### Task 2: Identidade, persistência segura e migration proposta

**Files:**
- Create: `core/ipca_pessoal_v2/repositorio.py`, `tests/test_ipca_pessoal_v2_identidade.py`, `tests/test_ipca_pessoal_v2_repositorio.py`
- Create: `supabase_unificado/schema/090_ipca_pessoal_v2_snapshots.sql`

**Interfaces:**
- Consumes os objetos de Task 1; produz repositório idempotente e relatório de identidade.

- [ ] Escrever testes falhos de idempotência, teto, ownership, serialização e pré-registro de identidade.
- [ ] Executar testes e confirmar as falhas esperadas.
- [ ] Implementar adaptadores sem executar a migration; documentar backup e rollback no SQL.
- [ ] Executar `pytest tests/test_ipca_pessoal_v2_identidade.py tests/test_ipca_pessoal_v2_repositorio.py -q`.

### Task 3: Interface, integração e informes de Configurações

**Files:**
- Create: `views/controle_ipca_pessoal_v2.py`, `tests/test_controle_ipca_pessoal_v2_view.py`
- Modify: `views/controle_financeiro.py`, `docs/mapa_app/areas/controle_financeiro.json`, `views/documentacao.py`, `core/confianca_secao.py`
- Regenerate: `docs/mapa_app/mapa.json`

**Interfaces:**
- Consumes o núcleo v2; adiciona a aba `🧺 IPCA Pessoal v2` sem alterar a aba v1.

- [ ] Escrever teste falho da view e das sete abas, sem usar Streamlit real ou dados privados.
- [ ] Executar teste e confirmar falha pela aba ausente.
- [ ] Implementar a view com seleção de folhas, formulário confirmado e estados vazio/parcial/erro; atualizar os três informes.
- [ ] Executar `python scripts/montar_mapa_app.py` e `pytest tests/test_controle_ipca_pessoal_v2_view.py tests/test_configuracoes_sincronizadas.py -q`.

### Task 4: Verificação integrada

**Files:**
- Modify only if a verificação encontrar um defeito demonstrado.

- [ ] Executar testes v2 e regressão v1 completos.
- [ ] Executar `ruff check .`, `python scripts/run_quality_checks.py`, `python -m pytest` e inicialização Streamlit local com dados sintéticos.
- [ ] Validar a sétima aba em navegador local, quando o ambiente disponibilizar a habilidade oficial.
