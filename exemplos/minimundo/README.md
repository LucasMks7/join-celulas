# Minimundo

Um pedaço pequeno e completo de igreja, para estudar, ver nas telas e comparar mudanças de regra. **Tudo é fictício**: nomes, telefones e ruas. Só os bairros são reais, porque a distância entre eles é o que o programa mede.

O formato veio de um caso real: uma rede com dois supervisores e seis células de jovens na mesma região. Para comparar, há uma segunda rede, de adultos.

## Quem é quem

| Rede | Supervisores | Células |
| --- | --- | --- |
| Rede Branca | Hélio (B1, B2, B3), Cecília (B4, B5, B6) | 6 células de jovens em Freguesia, Pechincha, Taquara e Anil |
| Rede Verde | Otávio (V1), Joana (V2, V3) | 3 células de adultos em Tanque, Praça Seca e Curicica |

Qualquer supervisor da rede aprova os convidados de qualquer célula dela: na Rede Branca, Hélio e Cecília veem a mesma fila.

**Otávio é supervisor e líder ao mesmo tempo:** supervisiona a Rede Verde e lidera a V1. Ele aparece nas duas listas da página inicial.

## O que cada convidado mostra

| Convidado | O que acontece | Por quê |
| --- | --- | --- |
| Alice | B1 Âncora | Mesmo bairro, dia preferido, e a B1 pediu mais mulheres |
| Bernardo | B2 Farol | Mesmo bairro, quarta, e a B2 pediu mais homens |
| Clara | B4 Raiz | A única que aceita adolescentes; a B3 vem depois, com "conferir se tem 16 ou 17 anos" |
| Davi | B6 Trilha | Mesmo bairro; o acompanhamento da B6 é de outubro e vira aviso |
| Elisa | V1 Oliveira | Outra rede: vai para a fila da Rede Verde, que Otávio e Joana veem |
| Fernando | V2 Videira | Adultos com filhos, mesmo bairro |
| Gabriela | V3 Figueira | Melhor idade; a V3 nunca informou o acompanhamento |
| Heitor | fila do Join | Santa Cruz fica a ~30 km da célula mais perto |
| Íris | fila do Join | Criança: nenhuma célula atende esse público |

A B5 Semente é só de mulheres: Bernardo e Davi nunca a recebem.

## Como usar

Sugestões no terminal, ou num relatório HTML:

```
join-celulas sugerir exemplos/minimundo/convidados.csv exemplos/minimundo/celulas.csv --acompanhamentos exemplos/minimundo/acompanhamentos.csv --html relatorio-minimundo.html
```

As telas, num banco à parte para não misturar com outros testes:

```
join-celulas carregar exemplos/minimundo/convidados.csv exemplos/minimundo/celulas.csv --acompanhamentos exemplos/minimundo/acompanhamentos.csv --banco minimundo.db
join-celulas servir --banco minimundo.db
```

Para comparar uma regra, mude um peso em `pontuacao.py` (ou uma linha destas planilhas), rode o `sugerir` de novo e compare as duas saídas.
