# Laboratório de hipóteses

Protocolo da equipe que testa hipóteses de investimento do app4 (B3, FII,
EUA, carteira). Orquestração: `.claude/skills/laboratorio-hipoteses/SKILL.md`.
Agentes: `.claude/agents/lab-*.md`. Ferramentas: `core/laboratorio_limites.py`.

## Para que serve

O dado do projeto é curto: 7 a 9 safras anuais na B3 e nos FII, 16 nos EUA.
Com isso, a pergunta "esta estratégia bate o mercado?" quase sempre termina
em "não dá para saber". O laboratório faz duas perguntas:

1. **Até onde este dado deixa ir?** Qual o menor efeito visível, quanto a
   sorte rende depois de N tentativas, quanto existe para capturar e onde cai
   uma carteira sorteada.
2. **Esta hipótese passa?** Medida com regra fixada antes, contra a
   referência certa, e atacada por quem não a propôs.

A primeira pergunta tem resposta mesmo quando a segunda não tem. Saber que
o dado não separa um efeito de 5 pp é um resultado: ele diz o que não
adianta tentar e de quanto dado se precisaria.

## As quatro medidas de limite

| Medida | Função | Pergunta |
|---|---|---|
| Resolução | `efeito_minimo_detectavel`, `safras_necessarias` | Menor excesso médio que n safras separam de zero (teste t, 5%, poder 80%) |
| Barra do acaso | `maximo_esperado_do_acaso` | Quanto a melhor de N variantes sem efeito rende só por sorte |
| Teto | `teto_do_oraculo` | Quanto os k melhores de cada safra renderiam com o futuro na mão |
| Chão | `acaso_por_sorteio` | Distribuição de carteiras de k ativos sorteados; percentil da estratégia |

`quadro_de_limites` junta média, intervalo de confiança, resolução e barra
do acaso numa chamada.

Leitura:

- **Evidência** exige média acima da barra do acaso **e** intervalo que não
  cruza zero.
- **Habilidade de seleção** exige a estratégia acima do percentil 95 do
  sorteio no mesmo universo. Ganhar do índice e ficar no miolo do sorteio é
  efeito do universo, não da escolha.
- **Teto** dá a escala: um sinal que captura 5% do teto já é bom. Ele não é
  alvo; ninguém conhece o futuro.
- A barra usa o N bruto de variantes. Variantes do mesmo dado são
  correlacionadas, então o N efetivo é menor e a barra fica do lado
  conservador.

## Ciclo

1. Levantamento (`lab-levantador`): o que já foi testado e com que dado.
2. Limites antes de propor (`lab-estatistico`).
3. Propostas às cegas (`lab-teorico` e Codex, sem ver a do outro).
4. Pré-registro na metodologia do motor, **commitado antes de medir**.
5. Revisão do registro (`lab-estatistico` e Codex).
6. Medição (`lab-experimentador`) no armazém local, no motor de produção.
7. Contraprova (`lab-cetico` e Codex), sem a conclusão de quem mediu.
8. Veredito: PASSA, NÃO PASSA ou NÃO TESTÁVEL COM ESTE DADO.
9. Linha no registro de hipóteses, sempre.

## Regras

- **Variante conta.** Toda variante medida no mesmo dado entra no N da barra
  do acaso, inclusive as de grade "informativa" e as de hipóteses antigas.
- **Regra antes do número.** Mudar parâmetro depois de ver o resultado vira
  hipótese nova, com variante contada.
- **Motor de produção.** Medir com o mesmo código que roda no app. Um
  caminho paralelo esconde defeitos (ver "Procure os gêmeos" no `CLAUDE.md`).
- **Dado real fora do git.** Medições ficam em `local_staging/laboratorio/`
  (no `.gitignore`). Testes só com dados sintéticos.
- **Armazém primeiro.** Nada de API externa para dado que já está no armazém
  local. Senha e URL do banco nunca aparecem em saída.
- **Tela só com decisão do usuário.** Resultado do laboratório não muda o
  app sozinho.

## O Codex como segundo cientista

O Codex (OpenAI) roda local em modo só leitura (`codex exec -s read-only`).
Ele entra em três etapas: propostas às cegas, revisão do registro e
contraprova. Recebe o material, nunca a conclusão de quem o chamou, nem
credenciais. Discordância vira contraprova executada, não voto.

## Registro

O registro de hipóteses fica no cofre (fora do repositório público):
`ProjetoIA/04_App_Dashboard_Financeiro_Unificado/laboratorio_registro_hipoteses.md`.
Cada linha: data, motor e versão, hipótese, commit da regra, variantes,
safras (investidas), resultado, quadro de limites e veredito.
