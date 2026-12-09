# Minimundo

Um setor pequeno e fictício, no formato de um setor real, para ver o sistema funcionando e comparar regras. Nomes, telefones e ruas são inventados; só os bairros são reais, porque é a distância entre eles que o programa mede.

**Setor Maré, da Rede Branca:** Hélio e Cecília supervisionam o setor, e qualquer um dos dois aprova os convidados de qualquer uma das seis células. Na planilha, cada um aparece nas linhas de três células; isso basta para os dois cuidarem do setor inteiro. Seis células de jovens na região de Jacarepaguá, com poucas vagas, como na vida real.

## Uma noite de domingo no Join

Nove respostas do formulário, com os defeitos de verdade:

| Convidado | O que acontece | Por quê |
| --- | --- | --- |
| Alice | B1 Âncora | Mesmo bairro, dia preferido, e a B1 pediu mais mulheres |
| Bruno | B2 Farol | Escreveu "Rio" e o telefone sem parênteses: o programa entende |
| Clara | B4 Raiz | Adolescente: a única célula que a aceita |
| Davi | B6 Trilha | Pega a única vaga da B6, que nunca informou o acompanhamento (aviso) |
| Eva | B2 Farol | Mesmo bairro do Davi, mas a B6 lotou |
| Fernanda | B5 Semente | Marcou "Mulheres": a célula só de mulheres é a resposta exata |
| Gabriel | fila do Join | Campo Grande fica longe demais de todas |
| Alice de novo | ignorada | Enviou o formulário duas vezes: a mesma visita |
| Heitor | linha recusada | Telefone sem o 9: o Join corrige e envia de novo |

## Como usar

```
join-celulas carregar exemplos/minimundo/convidados.csv exemplos/minimundo/celulas.csv --acompanhamentos exemplos/minimundo/acompanhamentos.csv --banco minimundo.db
join-celulas servir --banco minimundo.db
```

Depois abra `http://127.0.0.1:8000/visao`: o caminho, o setor e onde está cada convidado, numa página só.

Ou só as sugestões, no terminal: `join-celulas sugerir` com os mesmos arquivos. Um teste (`tests/test_minimundo.py`) confere que esta tabela continua verdadeira.
