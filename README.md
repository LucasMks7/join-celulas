# join-celulas

[![Testes](https://github.com/LucasMks7/join-celulas/actions/workflows/testes.yml/badge.svg)](https://github.com/LucasMks7/join-celulas/actions/workflows/testes.yml)

Direciona os convidados de uma igreja para a célula certa, em minutos.

Depois do culto, a equipe de integração recebe os visitantes e anota os dados de cada um. Hoje, alguém lê esses cadastros e escolhe à mão a célula de cada pessoa. Este programa sugere as células mais adequadas, explica o motivo, deixa a equipe aprovar com um clique e avisa o líder com a mensagem pronta.

> **Em construção.** Já funcionam a sugestão das células, com o motivo, a tela do supervisor (o convidado cai na fila dos supervisores do setor da melhor célula, e qualquer um deles aprova, troca ou recusa), a do líder (o acompanhamento do mês e os convidados aprovados, com o telefone) a do Join (enviar a planilha exportada do formulário e cuidar da fila manual) e a visão geral, para mostrar o sistema à liderança. Próxima: login, cada um vendo só o seu.

### Banco de dados

`join_celulas.banco.Banco` guarda, em SQLite com SQL escrito à mão, a hierarquia (rede → setor → célula → líder, com os supervisores de cada setor), o acompanhamento mensal, os convidados, as sugestões e os direcionamentos. As mudanças de esquema são migrações numeradas; cada uma roda numa transação e é desfeita inteira se falhar. Um direcionamento só anda pelos caminhos permitidos (aguardando supervisor → aprovado → líder avisado → contato feito ou sem contato; ou recusado), e o mesmo telefone em 30 dias conta como a mesma visita. O plano completo está em [PLANO.md](PLANO.md).

## Como a sugestão vai funcionar

1. **Filtra** as células impossíveis: inativa, sem vaga, público incompatível, célula só de mulheres para um homem. Dia fora da preferência e público vizinho não eliminam: viram ressalva.
2. **Pontua** as que sobram: distância até o endereço que a pessoa escolheu, ressalvas, quantos convidados o líder recebeu e o acompanhamento do mês. Sem localizar o endereço do convidado, nada é sugerido: ele vai para a fila do Join.
3. **Explica**: "a 1,2 km, quarta-feira, jovens casados, líder com 2 convidados neste mês".
4. **Uma pessoa aprova.** O programa não decide sozinho até provar que acerta.

## O que já funciona

### Tela do supervisor

```powershell
pip install -e ".[web]"
join-celulas carregar exemplos/convidados.csv exemplos/celulas.csv --acompanhamentos exemplos/acompanhamentos.csv --banco demo.db
join-celulas servir --banco demo.db
```

`carregar` importa as células e os convidados, sugere e põe cada convidado novo na fila do setor da melhor célula. **Qualquer supervisor do setor decide**; quem aparece como supervisor numa linha da planilha passa a supervisionar o setor daquela célula (coluna `setor`; sem ela, a rede inteira conta como um setor). Rodar de novo não duplica ninguém. `servir` abre a tela em `http://127.0.0.1:8000`, pensada para o celular. Para cada convidado, o supervisor:

- **aprova** com um clique;
- **escolhe outra célula**, entre as que passam nos filtros e ainda não foram tentadas. Se ela for do mesmo setor, já sai aprovada; senão, vai para os supervisores do setor dela;
- **recusa**, com motivo obrigatório. O convidado segue sozinho para a próxima sugestão, que pode ser de outro setor. Sem próxima, vai para a fila do Join.

Quem recebe o convidado vê o histórico ("C03 recusada: célula em pausa até janeiro"). A fila do Join também recebe quem não tem célula compatível e quem foi para uma célula cujo setor não tem supervisor. O supervisor não vê o telefone do convidado: não precisa dele para decidir, e quem liga é o líder.

### Tela do líder

Na mesma página inicial, cada líder abre a tela das suas células:

- **acompanhamento do mês:** o líder informa os membros ativos e de quem a célula mais precisa (homens, mulheres ou tanto faz). Informar de novo no mesmo mês corrige; o selo mostra se o mês está pendente;
- **seus convidados:** os aprovados para a célula nos últimos 30 dias, com o telefone para ligar. Só o líder daquela célula vê o telefone; o que ainda espera o supervisor não aparece.

### Tela do Join

O formulário que a igreja já usa continua sendo a porta de entrada: o Join exporta as respostas e envia o arquivo .csv como veio, com os cabeçalhos do formulário, `;` ou `,` e os acentos do Excel. Cada convidado novo recebe as sugestões e vai para os supervisores do setor da melhor célula. A tela mostra quantos entraram e as linhas ignoradas, com o motivo. Enviar a mesma planilha de novo não duplica ninguém: o mesmo telefone em 30 dias é a mesma visita.

Na **fila manual** ficam quem não teve célula adequada, quem teve todas as sugestões recusadas e quem caiu num setor sem supervisor. O Join escolhe a célula entre as que passam nos filtros (inclusive as longe demais para a sugestão automática), e o convidado vai para os supervisores daquele setor aprovarem.

### Visão geral

`/visao` é a página para entender o sistema e mostrá-lo numa reunião: o caminho do convidado em cinco passos, os números do momento, cada setor com os supervisores e as células (vagas que sobram no mês, quantos aguardam e quantos foram aprovados) e cada convidado com onde está agora, por que aquela célula foi sugerida e as recusas no caminho. Não mostra telefones.

### Minimundo

[exemplos/minimundo](exemplos/minimundo/README.md) é um setor pequeno e fictício, no formato de um real, para ver o sistema funcionando: dois supervisores, seis células de jovens com poucas vagas e uma noite de formulários com os defeitos de verdade (envio repetido, telefone sem o 9, célula que lota). Um teste confere que a tabela do README dele continua verdadeira.

O desenho das telas (supervisor, líder e um rascunho da do Join) foi feito antes no Figma, com dados fictícios e os mesmos componentes de botão e selo usados no CSS.

As regras ficam em `fluxo.py`, testadas sem navegador; as telas (`web.py`, FastAPI com formulários HTML, sem JavaScript) só traduzem cada clique numa chamada. **Ainda não há login:** quem usa escolhe o próprio nome, por isso o servidor só aceita conexões deste computador. O acesso por papel vem antes de qualquer uso real.

### Sugerir células

```console
> join-celulas sugerir exemplos/convidados.csv exemplos/celulas.csv --html relatorio.html
Localizando células: 8/8
Localizando convidados: 10/10

[1/10] Ana Beatriz Exemplo · jovens casados · Recreio dos Bandeirantes · terça, quinta
    1. C01 Casais do Recreio - Marcos Líder (21) 90000-1001
       mesmo bairro · terça 20:00 · adultos casados, jovens casados · líder sem convidados nos últimos 30 dias
    2. C03 Adultos de Jacarepaguá - Sônia Líder (21) 90000-1003
       ~11,9 km · quarta 19:30 · adultos casados, adultos solteiros · ... · atenção: quarta não está entre os dias preferidos (terça, quinta)
...
[8/10] Isabela Protótipo · adultos casados · Botafogo · qualquer dia
    -> fila manual: a melhor opção passa do limite: C05 (~16,0 km · ...)

Resumo: 10 convidados · 9 com sugestão (6 com célula apta em 1º) · 1 para a fila manual
```

Os convidados são processados na ordem do cadastro, e a 1ª sugestão de cada um reserva uma vaga e conta como carga do líder para os seguintes: dez convidados do mesmo bairro não vão todos para a mesma célula. Com `--html`, o mesmo resultado sai num relatório de um arquivo só, sem nada da internet, com um cartão por convidado. O relatório leva nomes e telefones e fica fora do repositório.

### Conferir uma planilha

```console
> join-celulas conferir convidados exemplos/convidados.csv
10 convidados aceitos, 2 recusados.
  linha 8: telefone: número de 8 dígitos não parece fixo; falta o 9 do celular?
  linha 12: email: e-mail incompleto, como nome@exemplo.com; faixa_etaria: obrigatório

> join-celulas conferir celulas exemplos/celulas.csv
8 células aceitas, 0 recusadas.
```

O número da linha é o mesmo que o Excel mostra. O comando devolve 0 se tudo foi aceito, 1 se alguma linha foi recusada e 2 se o arquivo não pôde ser lido.

### Planilha de convidados

Aceita a exportação do formulário como vier:

- cabeçalhos com a pergunta inteira ("TELEFONE COM (DDD)") ou com o nome curto (`telefone`); colunas a mais são ignoradas;
- separador `;` (Excel brasileiro), `,` ou tabulação; codificação UTF-8 ou Windows-1252;
- telefone em qualquer formato comum vira `+5521987654321`, pronto para o WhatsApp;
- cada opção de faixa etária do formulário vira um público;
- os dias aceitam "segunda, quarta e sexta" ou "não tenho preferência";
- data do cadastro em `31/12/2026 19:30` ou ISO.

### Planilha de células

Uma linha por célula, com os cabeçalhos de [exemplos/celulas.csv](exemplos/celulas.csv):

| Coluna | Exemplo | Observação |
| --- | --- | --- |
| `codigo` | C01 | Único; repetido vira erro |
| `nome`, `campus` | Casais do Recreio, Sede | |
| `dia`, `horario` | terça, 20h | Um dia só |
| `endereco`, `bairro`, `cidade`, `cep` | | CEP opcional |
| `publicos` | `jovem_casado; adulto_casado` | Nome curto ou texto do formulário |
| `so_para` | mulheres | Vazio aceita todos |
| `vagas` | 5 | Convidados novos por 30 dias; quem espera o supervisor e quem foi aceito ocupam, a recusa libera. Vazio é sem limite |
| `ativa` | sim | Vazio é sim |
| `lider_nome`, `lider_telefone`, `lider_email` | | Nome e telefone obrigatórios |
| `supervisor_nome`, `supervisor_telefone`, `supervisor_email` | | Opcional; com nome, precisa de telefone |

Todas as pessoas, telefones e endereços dos exemplos são inventados. Células acontecem de segunda a sexta; sábado e domingo são recusados.

### Filtros

`join_celulas.filtros.triar` separa, para cada convidado, as células em três grupos, sempre com o motivo:

| Grupo | Quando | Exemplo de motivo |
| --- | --- | --- |
| Apta | Passa em tudo | |
| Com ressalva | Só falha em algo flexível | "sexta não está entre os dias preferidos (terça, quinta)"; "público próximo: jovens casados numa célula de adultos casados" |
| Eliminada | Inativa, sem vaga, restrita a outro sexo ou público incompatível | "recebe adultos casados, jovens casados, não crianças" |

O dia é flexível porque o formulário pergunta a preferência, não a única possibilidade. Os públicos vizinhos ficam numa tabela só (`VIZINHOS`): crianças e sub 13 só vão para células de menores; adolescentes podem ir para células de jovens solteiros, com o aviso "conferir se tem 16 ou 17 anos"; quem marca "Mulheres" tem na célula só de mulheres adultas a resposta exata, e nas mistas de adultos uma opção com ressalva. Célula em outra cidade também é ressalva: a linha reta não enxerga a baía entre Botafogo e Icaraí.

### Ordem das sugestões

`join_celulas.pontuacao.sugerir` ordena as células que servem por um custo em **quilômetros equivalentes**:

| Componente | Peso |
| --- | --- |
| Distância em linha reta | o próprio km |
| Ressalva de público | +4 km |
| Ressalva de dia | +3 km |
| Ressalva de outra cidade | +10 km |
| Cada convidado que o líder recebeu nos últimos 30 dias (inclusive quem espera o supervisor) | +0,5 km |
| Célula sem localização | conta como 8 km |
| Convidado sem localização | nada é sugerido: fila do Join, para conferir o endereço |
| Cada membro ativo acima de 12, no acompanhamento do mês | +0,5 km |
| A célula pediu mais pessoas do sexo do convidado | −1 km |
| A célula pediu mais pessoas do outro sexo | +2 km |

Uma célula apta longe compete de forma justa com uma com ressalva perto. Acima de 15 km de distância ou 20 km equivalentes, a célula não é sugerida: o convidado vai para a fila manual, com a melhor opção e o motivo. Cada sugestão vem com uma linha para a equipe:

```text
mesmo bairro · terça 20:00 · adultos casados, jovens casados · líder sem convidados nos últimos 30 dias
~5,2 km · quarta 19:30 · adultos casados, adultos solteiros · líder sem convidados nos últimos 30 dias · atenção: público próximo: jovens casados numa célula de adultos casados, adultos solteiros
```

O `~` marca distância aproximada, quando o endereço só foi localizado pelo bairro. Os pesos ficam juntos em `Pesos`, para calibrar com o uso.

### Acompanhamento mensal

No começo de cada mês, o líder informa quantos membros ativos a célula tem e, se quiser, de quem ela mais precisa (homens ou mulheres), para cuidar do equilíbrio do grupo. Isso pesa na ordem, sem excluir ninguém: célula cheia perde prioridade, e quem pediu mais homens recebe homens um pouco antes. Atualização com mais de 45 dias não pesa e vira aviso para o supervisor.

```console
> join-celulas sugerir exemplos/convidados.csv exemplos/celulas.csv --acompanhamentos exemplos/acompanhamentos.csv
...
[2/10] Bruno Teste · adultos solteiros · Barra da Tijuca · qualquer dia
    1. C05 Adultos da Freguesia - Vera Líder (21) 90000-1005
       ~7,0 km · segunda 20:00 · adultos casados, adultos solteiros · ... · 8 membros ativos · pediu mais homens
    2. C02 Jovens da Barra - Renata Líder (21) 90000-1002
       mesmo bairro · quinta 20:00 · jovens solteiros · ... · 17 membros ativos · atenção: público próximo: ...
```

Sem o acompanhamento, Bruno iria para a C02, no mesmo bairro, mas cheia e de outro público.

### Localização

`join_celulas.localizacao.Localizador` transforma o endereço em coordenadas pela fonte mais precisa que responder: CEP, depois rua sem número, depois só o bairro. A escolha das fontes veio de uma medição com 30 CEPs públicos ([docs/localizacao.md](docs/localizacao.md)):

| Fonte | Erro mediano | Tempo |
| --- | --- | --- |
| CEP na AwesomeAPI | 20 m | 0,07 s |
| Só o bairro, no Nominatim | 750 m | 0,7 s |
| CEP na BrasilAPI (descartada) | 14,7 km | 2,3 s |

Saem do computador só o CEP, o nome da rua sem número, o bairro e a cidade. As respostas ficam num cache local, e o limite de um pedido por segundo do Nominatim é respeitado. Os dados de mapa são © colaboradores do OpenStreetMap (ODbL).

## Rodar os testes

Requer Python 3.11 ou mais novo.

```powershell
python -m venv $env:LOCALAPPDATA\claude-projects-venvs\join-celulas
& $env:LOCALAPPDATA\claude-projects-venvs\join-celulas\Scripts\python.exe -m pip install -e ".[dev]"
& $env:LOCALAPPDATA\claude-projects-venvs\join-celulas\Scripts\python.exe -m pytest
```

## Dados pessoais

Os dados de convidados são pessoais, e o fato de alguém visitar uma igreja revela convicção religiosa, dado sensível pela LGPD (art. 5º, II). Por isso:

- o repositório nunca leva dados reais; testes e exemplos usam pessoas inventadas;
- planilhas e bancos de dados estão no `.gitignore`;
- cada líder vai ver só os próprios convidados;
- para localizar o endereço, só o CEP, o bairro e a cidade saem do computador, nunca nome nem telefone.

## Licença

[MIT](LICENSE).
