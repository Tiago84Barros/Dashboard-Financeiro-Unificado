# AGENTS.md

## Objetivo do projeto

Aplicação Streamlit unificada para controle financeiro, investimentos, carteira, proventos, análise de empresas, indicadores econômicos e inteligência artificial aplicada.

## Regras permanentes

- Ler as Skills relevantes em `.agents/skills/` antes de modificar módulos financeiros.
- Preservar a navegação, autenticação, tema e arquitetura existentes; preferir alterações localizadas.
- Não apagar funcionalidades nem substituir arquivos completos sem necessidade e validação.
- Separar interface, serviços/regras, repositórios, cálculos e ETL; não duplicar conexão ou consulta.
- Implementar cálculos financeiros deterministicamente em Python, documentar fórmulas e testar regressões.
- Nunca inventar números, preços, saldos, classificações ou fontes. Dados ausentes permanecem ausentes.
- Informar origem, período, unidade, atualização, premissas e limitações dos dados.
- Separar fatos, inferências, simulações e recomendações. Não apresentar retorno futuro como garantia.
- Não executar movimentações, ordens, transferências ou alterações financeiras automáticas.
- Exigir confirmação humana para ações irreversíveis, migrações, compras, vendas e rebalanceamentos.
- Não colocar credenciais no código, documentação, logs ou capturas.
- Minimizar dados enviados a serviços externos e nunca enviar o conjunto financeiro completo sem necessidade.
- Trabalhar inicialmente com integrações e bancos remotos em modo somente leitura e menor privilégio.
- Usar consultas parametrizadas e filtrar dados pelo proprietário autorizado.
- Não executar migração destrutiva; criar backup verificável, plano de reversão e teste em dados descartáveis.
- Usar dados sintéticos em testes, exemplos, prompts, logs e validação visual.
  - Exceção registrada pelo dono do repositório em 23/11/2026: o teste de vazamento da IA (`scripts/testar_vazamento_ia_b3.py`, §21 de `docs/guia_metodologia_carteira_b3.md`) envia a uma LLM externa dossiês reais de companhias abertas, porque a pergunta é justamente se a IA reconhece empresas de verdade. Vale só para dado público da CVM, anonimizado (sem nome, ticker nem data), sem dado de usuário, carteira ou pessoa física, e só com a flag explícita `--dados-reais-publicos`. Testes automatizados continuam sintéticos.
- Executar testes, lint/checks configurados, varredura de segredos e inicialização do Streamlit antes de concluir.
- Registrar comandos executados, resultados, falhas, verificações não realizadas e riscos pendentes.
- Publicar cada atualização do aplicativo no Streamlit Cloud pelo fluxo de PR para a `main`. Após a integração, verificar o recebimento da atualização pelo Streamlit Cloud e informar o que foi possível confirmar no ambiente online.
- Mudou a estrutura do app (tela, aba, subaba, restrição de admin ou fonte de dado de uma tela): no mesmo PR, atualizar em Configurações as abas 🎯 Grau de Confiança (`core/confianca_secao.py`), 🗺️ Mapa do App (`docs/mapa_app/areas/` + `scripts/montar_mapa_app.py`) e 📚 Documentação (`core/documentacao_conteudo.py`; o desenho fica em `views/documentacao.py`). Detalhes em `CLAUDE.md`; guarda em `tests/test_configuracoes_sincronizadas.py`.

## Roteamento de Skills

| Tipo de tarefa | Skill obrigatória |
|---|---|
| Diagnóstico pessoal, metas e recomendações | `personal-financial-analyst` |
| Fórmulas, indicadores, projeções e retornos | `financial-calculations` |
| Gastos, recorrências, duplicidades e anomalias | `expense-intelligence` |
| Carteira, benchmarks, risco e rebalanceamento | `investment-portfolio-analysis` |
| Banco, credenciais, migração, logs, LLM e privacidade | `financial-data-security` |
| Páginas, componentes, cache e estado Streamlit | `streamlit-financial-app` |
| Testes, regressão, lint e critérios de aceite | `financial-app-quality` |
| Validação funcional e visual no navegador | `streamlit-browser-validation` e a Skill oficial `browser:control-in-app-browser` |
| Tratar a fila de lacunas (`local_staging/lacunas/abertas.json`) | `.claude/skills/corrigir-lacuna/SKILL.md` |

Leia todas as Skills envolvidas quando uma mudança cruza domínios.

## Log de lacunas

O app registra o que admite não saber: limitação de motor, aviso de tela, bloco `<lacunas>` da LLM e exceção de rota. Os pontos de registro são `core/lacunas` e `design/lacunas.py::aviso_lacuna`.

- **Onde fica o log:**
  - na máquina local, em `local_staging/lacunas/eventos.jsonl`;
  - na Streamlit Cloud, na tabela `app_lacunas`.
- **Fila:** `python scripts/lacunas_sincronizar.py` funde os dois registros em `local_staging/lacunas/abertas.json`, ordenado por prioridade.
- **Como corrigir:** siga `.claude/skills/corrigir-lacuna/SKILL.md` à risca.
  - 1 lacuna e no máximo 1 PR por execução; com 3 PRs `lacuna/` abertos, não faça nada.
  - Nunca faça merge nem push na `main`.
  - Nunca relaxe portão ou filtro, e nunca substitua a ausência de dado por valor padrão.
- **Como registrar a decisão:** `python scripts/lacunas_sincronizar.py marcar <impressao> --status legitima|incerta|em_pr [--pr-url URL] --nota "..."`.
- **Guarda no CI:** um aviso de lacuna não pode ser removido sem uma seção `## Aviso removido` no corpo do PR. Quem barra é `tests/test_lacunas_guarda.py`.

## Estrutura e execução

- Entrada: `app.py`
- Interface: `views/` e `design/`
- Domínio e infraestrutura: `core/`
- Importação: `etl/` e `data_pipeline/`
- Banco e migrações: `supabase_unificado/`, sempre com backup e reversão
- Testes: `tests/`

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
python -m pytest
python scripts/run_quality_checks.py
```

## Definição de concluído

O aplicativo inicia, testes relevantes passam, a interface alterada é validada com dados sintéticos, nenhuma credencial é detectada, cálculos mantêm evidência e unidades, integrações continuam no menor privilégio e toda pendência é documentada.
