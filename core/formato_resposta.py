"""Formato das respostas dos chats: curtas, com tabela no lugar de texto longo.

Ponto único da regra: todo prompt de chat a importa. Ela limita a RESPOSTA, nunca
o contexto entregue ao modelo nem as regras de dado (não inventar, nomear o que
falta, citar data e fonte).
"""

from __future__ import annotations

REGRA_FORMATO_RESPOSTA = (
    "FORMATO DA RESPOSTA (curta, em markdown, palavras simples):\n"
    "1. Comece pela conclusão, em 1 ou 2 frases que respondem à pergunta.\n"
    "2. Se houver números a comparar, mostre UMA tabela markdown enxuta: até 5 "
    "colunas, uma medida por coluna, sempre com a unidade no valor (%, R$, x). A "
    "tela desenha o gráfico de barras a partir dessa tabela; não descreva a tabela "
    "em texto.\n"
    "3. Depois, no máximo 3 tópicos de uma frase com o que mais pesa (riscos ou "
    "contrapontos).\n"
    "4. Dado que falta: uma linha só, dizendo qual é e de quem. Não crie coluna nem "
    "repita \"não divulgado\" célula a célula.\n"
    "5. Datas e fontes: uma linha curta no fim (\"Fontes: ...\"), em português. Se "
    "as datas diferem entre os ativos, diga quais. Não escreva nomes internos de "
    "campo, tabela ou código de origem (ex.: dy_12m).\n"
    "6. Explique em poucas palavras o termo técnico inevitável. Só passe de umas 200 "
    "palavras se o usuário pedir detalhe.\n"
    "Encurtar não afrouxa as demais regras: número continua vindo do contexto, dado "
    "ausente continua declarado e ressalva que muda a conclusão continua na resposta."
)
