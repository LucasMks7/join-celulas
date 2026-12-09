# join-celulas

Direciona os convidados de uma igreja para a célula certa, em minutos.

Depois do culto, a equipe de integração (o "Join") recebe os visitantes e preenche um formulário com os dados de cada um. O programa lê esses dados, sugere as células mais adequadas com o motivo de cada sugestão, a equipe aprova com um clique e o líder da célula recebe a mensagem pronta para fazer o primeiro contato. Depois, o programa acompanha se o contato aconteceu.

O repositório se chama `join-celulas`; a pasta local, `05-join-celulas`.

## Objetivo

- **Uso real:** encurtar o tempo entre o culto e o primeiro contato do líder, e diminuir o trabalho manual de quem hoje faz o direcionamento.
- **Repertório:** mostrar um sistema que resolve um problema de verdade: regras de negócio testáveis, geolocalização, SQL, interface web e cuidado com dados pessoais (LGPD).

## Como funciona hoje (até onde se sabe)

1. No culto, os convidados são chamados para uma sala e preenchem um formulário na plataforma da igreja.
2. Os dados ficam guardados nessa plataforma. Uma pessoa paga escolhe a célula de cada convidado.
3. Os líderes estão cadastrados em um aplicativo, com nome, celular e e-mail, e recebem os convidados.

A hierarquia: **supervisor** acompanha várias células; cada **célula** tem um **líder** e **auxiliares** (futuros líderes). O supervisor fala com líderes e auxiliares, quase nunca com os membros.

## O que o formulário coleta

| Campo | Tipo | Obrigatório | Uso no direcionamento |
| --- | --- | --- | --- |
| Nome completo | texto | sim | Mensagem ao líder |
| E-mail | e-mail | não | Contato alternativo |
| Telefone com DDD | telefone | sim | Primeiro contato (WhatsApp) |
| Sexo | Feminino, Masculino | sim | Células só de mulheres ou só de homens |
| Endereço, bairro, cidade | texto | sim | Distância até a célula |
| CEP | texto | não | Localização mais precisa |
| Faixa etária | 10 opções, uma só | sim | Público da célula |
| Culto em que veio | 18 opções, uma só | sim | Campus e horário que a pessoa já frequenta |
| Dias de preferência | segunda a sexta, ou sem preferência | sim | Dia da célula |

O endereço pode ser de casa, do trabalho ou perto da sede: a pessoa escolhe onde quer frequentar.

## O que nos diferencia do processo manual

1. **Rapidez.** A sugestão sai assim que o convidado é cadastrado, não quando alguém tem tempo.
2. **Motivo explicado.** Cada sugestão diz por que: "a 1,2 km, quarta-feira, jovens casados, líder com 2 convidados neste mês".
3. **Carga equilibrada.** Leva em conta quantos convidados cada líder recebeu, para ninguém ficar sobrecarregado.
4. **Acompanhamento.** O líder confirma o contato; se não confirmar em 48 horas, o programa avisa o supervisor ou sugere outra célula.
5. **Uma pessoa decide.** O programa sugere e a equipe aprova. O automático só liga quando as sugestões provarem que acertam.

## Decisões

- **Núcleo em Python, sem servidor no começo.** As regras ficam numa biblioteca testada, usada primeiro pela linha de comando.
- **Entrada por CSV.** A plataforma atual quase certamente exporta planilha; a integração direta só entra se ela oferecer API ou webhook (a verificar com a igreja).
- **Banco:** SQLite com SQL escrito à mão. Se o programa for hospedado para várias pessoas usarem, PostgreSQL.
- **Interface:** FastAPI com HTML, CSS e JavaScript, sem framework, como no typelead.
- **Localização:** CEP e bairro viram coordenadas. A fonte será medida na sessão 63 (BrasilAPI, ViaCEP, Nominatim ou tabela própria de bairros). Envia-se só CEP e bairro, nunca nome nem telefone.
- **Aviso ao líder:** link do WhatsApp com a mensagem pronta (`wa.me`), sem API paga. E-mail opcional.
- **IA paga:** nenhuma. As regras são simples, explicáveis e testadas.

## Como a sugestão é escolhida

Primeiro, **filtros**: o que torna uma célula impossível.

- Público da célula compatível com a faixa etária.
- Célula só de mulheres apenas para mulheres; só de homens apenas para homens.
- Célula ativa e com vaga.
- Dia da célula entre os preferidos, se a pessoa tiver preferência.

Depois, **pontos**: entre as possíveis, qual é melhor.

- Menor distância até o endereço informado.
- Mesmo campus do culto que a pessoa frequenta.
- Líder com menos convidados recebidos nos últimos 30 dias.

Se nenhuma célula passar nos filtros, o convidado vai para a fila de "direcionar à mão", com o filtro que eliminou cada candidata. Os pesos começam escolhidos à mão e ficam num lugar só, para ajustar com o uso.

## Dados principais

| Tabela | O que guarda |
| --- | --- |
| `pessoas` | Supervisores, líderes e auxiliares: nome, celular, e-mail |
| `celulas` | Nome, líder, supervisor, campus, dia, horário, endereço, coordenadas, público, só mulheres/homens, vagas, ativa |
| `convidados` | Os dados do formulário, já validados, com a data de cadastro |
| `sugestoes` | As células sugeridas para cada convidado, com pontos e motivo |
| `direcionamentos` | A célula escolhida, quem aprovou, quando o líder foi avisado e quando confirmou o contato |

## Riscos

| Risco | O que fazer |
| --- | --- |
| A plataforma atual não exportar os dados | Perguntar à igreja; em último caso, o Join cadastra direto no nosso formulário |
| A igreja não ter a lista de células com endereço, dia e público | Montar a planilha de células junto com a liderança antes do piloto |
| Endereço digitado errado ou incompleto | Usar CEP, depois bairro e cidade; sem localização, vai para a fila manual |
| Dados pessoais vazarem | Nada real no repositório; acesso por papel; só o necessário para cada líder; apagar o que não for mais usado |
| Sugestão ruim afastar o convidado | Revisão humana até medir a taxa de acerto |
| O projeto crescer antes de ser usado | Primeiro a linha de comando com um CSV; a tela só depois de a sugestão fazer sentido para a equipe |

## Cuidados (LGPD)

- O repositório nunca leva dados reais. Testes e exemplos usam pessoas e endereços fictícios.
- Dado religioso é dado pessoal sensível (LGPD, art. 5º, II). Usar só para a finalidade informada no formulário: encaminhar para a célula.
- O líder vê só os próprios convidados; o supervisor, os das suas células.
- Recomendar à igreja um aviso de consentimento no formulário.
- Antes de usar com dados reais: autorização da liderança da igreja e um responsável pelos dados.

## Pronto quando

- Com a planilha real de células e 20 convidados de teste, a equipe concorda com a primeira sugestão em pelo menos 8 de cada 10.
- Do cadastro do convidado à mensagem pronta para o líder, menos de 1 minuto de trabalho humano.
- O painel mostra quanto tempo cada convidado esperou pelo primeiro contato.

## Perguntas para a igreja

1. A plataforma do formulário exporta os convidados (CSV, planilha) ou tem API?
2. Existe uma lista das células com endereço, dia, horário, público e líder? Em que formato?
3. Como a pessoa que direciona decide hoje? Que critérios usa além do endereço?
4. Como o líder é avisado hoje e como se sabe que ele fez o contato?
5. Quantos convidados chegam por semana e quantas células existem?
6. Quem na igreja pode autorizar o uso dos dados e ser o responsável por eles?

## Depois da v1.0

Direcionamento automático com regra de confiança, cadastro do convidado pelo celular na própria sala, integração com a plataforma da igreja e mapa das células.
