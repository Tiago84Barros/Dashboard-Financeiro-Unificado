---
name: laboratorio-hipoteses
description: Conduz o laboratório de hipóteses do app4 (B3, FII, EUA, carteira). Monta a equipe (levantador, teórico, estatístico, experimentador, cético e o Codex como segundo cientista), registra a hipótese antes de medir, mede no armazém local, tenta derrubar o resultado e anota tudo no registro de hipóteses. Mede também o LIMITE do dado (resolução, barra do acaso, teto e chão). Use quando pedirem para "testar uma hipótese", "rodar o laboratório", "saber até onde o dado deixa ir" ou "/laboratorio-hipoteses".
---

# Laboratório de hipóteses

Protocolo completo: `docs/laboratorio_hipoteses.md`. Ferramentas de limite:
`core/laboratorio_limites.py`. Registro: no cofre,
`ProjetoIA/04_App_Dashboard_Financeiro_Unificado/laboratorio_registro_hipoteses.md`.

O laboratório responde duas perguntas, nesta ordem:

1. **Até onde este dado deixa ir?** Resolução, barra do acaso, teto do oráculo
   e chão do sorteio.
2. **Esta hipótese passa?** Só faz sentido se a resposta 1 deixa espaço.

"Não passou" abaixo da resolução quer dizer "não dá para saber". Dizer isso
é um resultado, não um fracasso.

## Equipe

| Papel | Quem | Faz |
|---|---|---|
| Levantador | `lab-levantador` | O que já foi testado; inventário e amostra efetiva |
| Teórico | `lab-teorico` + Codex | Hipóteses com mecanismo e regra fixada antes |
| Estatístico | `lab-estatistico` | Limites antes e depois; conta variantes |
| Experimentador | `lab-experimentador` | Mede o registrado, no motor de produção |
| Cético | `lab-cetico` + Codex | Tenta derrubar, executando contraprovas |
| Líder | a sessão principal | Orquestra, decide o veredito, anota o registro |

## Ciclo

1. **Levantamento.** `lab-levantador` com a pergunta do usuário. Saída: o que
   já foi testado (com variantes gastas), dado por ano, onde o dado acaba.
2. **Limites antes de propor.** `lab-estatistico` calcula a resolução e o
   teto/chão do universo com o dado do levantamento.
3. **Propostas às cegas.** `lab-teorico` e o Codex recebem o mesmo
   levantamento e os mesmos limites, **sem a proposta do outro**. Juntar e
   remover duplicatas. Descartar o que está abaixo da resolução, com o motivo.
4. **Pré-registro.** Escrever a regra na metodologia do motor (`docs/`) e
   **commitar antes de medir**. O commit é a prova de que a regra não mudou
   depois.
5. **Revisão do registro.** `lab-estatistico` e o Codex leem o registro
   commitado e apontam furos (look-ahead, referência errada, variante não
   contada). Furo real: corrigir e commitar de novo, ainda antes de medir.
6. **Medição.** `lab-experimentador`, no armazém local. Resultado em
   `local_staging/laboratorio/` (fora do git).
7. **Contraprova.** `lab-cetico` e o Codex recebem o registro e o arquivo de
   medição, **sem a conclusão do experimentador**.
8. **Veredito.** O líder junta: PASSA, NÃO PASSA ou NÃO TESTÁVEL COM ESTE
   DADO, mais o quadro de limites.
9. **Registro.** Uma linha no registro de hipóteses, sempre, inclusive para o
   que não passou. As variantes medidas entram na contagem do dado.

Etapas 1–3 e 7 podem rodar subagentes em paralelo. A 4 e a 6 são em
sequência: não se mede sem registro commitado.

## Como chamar o Codex

O Codex é o segundo cientista (OpenAI, local). Ele lê o repositório e não
grava nada.

```bash
CODEX="$(command -v codex || ls "$LOCALAPPDATA"/OpenAI/Codex/bin/*/codex.exe 2>/dev/null | head -1)"
"$CODEX" exec -s read-only --ephemeral --color never \
  -C "$(pwd)" -o "<scratchpad>/codex_<etapa>.md" "<pedido>" < /dev/null
```

- O `< /dev/null` é obrigatório quando o comando roda em segundo plano: sem
  ele, o Codex fica parado em "Reading additional input from stdin..." e
  nunca responde.

- Passe **o material** (caminho do levantamento, do registro, do arquivo de
  medição), não a sua conclusão. Um revisor que recebe a hipótese pronta
  tende a confirmá-la.
- Nunca passe senha, URL do banco, chave nem dado pessoal no pedido.
- Peça a saída num formato fixo (lista numerada, uma afirmação por item,
  cada uma com o arquivo e a linha ou o número que a sustenta).
- Discordância entre Claude e Codex não se resolve por voto: vira contraprova
  executada.

## Regras que não mudam

- Não buscar em API externa o que já está no armazém. Nunca imprimir senha
  nem URL.
- Testes só com dados sintéticos. Dado real nunca entra no PR.
- A tela só muda depois que o usuário decidir. Quando mudar, o mesmo PR
  atualiza as três abas de Configurações.
- PR só com CI verde e revisão do Codex fechada no último commit. Merge só
  quando o usuário pedir.
- Crítica honesta: sem amostra, dizer isso em vez de forçar um número.
