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
- **Não depender das respostas da igreja.** Pedido do Lucas (09/12): fazer a melhor versão possível qualquer que seja o cenário. Cada ponto incerto tem um caminho que funciona sozinho, listado em "Cenários cobertos".
- **Banco:** SQLite com SQL escrito à mão. Se o programa for hospedado para várias pessoas usarem, PostgreSQL.
- **Interface:** FastAPI com HTML, CSS e JavaScript, sem framework, como no typelead.
- **Localização (medida na sessão 63, [docs/localizacao.md](docs/localizacao.md)):** CEP na AwesomeAPI (erro mediano de 20 m), depois rua sem número no Nominatim, depois só o bairro (erro mediano de 750 m). A BrasilAPI ficou de fora: devolveu o centro da cidade para 29 de 30 CEPs. Saem só CEP, rua sem número, bairro e cidade, com cache local.
- **Células só de segunda a sexta.** Não há célula no fim de semana; a planilha recusa sábado e domingo.
- **Aviso ao líder:** link do WhatsApp com a mensagem pronta (`wa.me`), sem API paga. E-mail opcional.
- **IA paga:** nenhuma. As regras são simples, explicáveis e testadas.

## Como a sugestão é escolhida

Primeiro, **filtros**: o que torna uma célula impossível.

- Público da célula compatível com a faixa etária.
- Célula só de mulheres apenas para mulheres; só de homens apenas para homens.
- Célula ativa e com vaga.
- Dia da célula entre os preferidos, se a pessoa tiver preferência.

Depois, **pontos** (sessão 65): entre as possíveis, qual é melhor, num custo único em km equivalentes.

- Distância em linha reta até o endereço informado.
- Cada ressalva soma uma distância fixa: público vizinho 4 km, dia fora da preferência 3 km, outra cidade 10 km.
- Cada convidado recebido pelo líder nos últimos 30 dias soma 0,5 km.
- Acima de 15 km ou de 20 km equivalentes, a célula não é sugerida.

O campus ficou de fora: o próprio formulário diz que o endereço escolhido decide o campus, e a distância já cobre isso.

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
| A plataforma atual não exportar os dados | O Join cadastra direto no formulário do próprio programa |
| A igreja não ter a lista de células com endereço, dia e público | Montar a planilha de células junto com a liderança antes do piloto |
| Endereço digitado errado ou incompleto | CEP, depois rua sem número, depois bairro; CEP de outra cidade é recusado; sem localização, vai para a fila manual |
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

## Cenários cobertos

O programa não espera respostas da igreja. Para cada dúvida, há um caminho que funciona sozinho:

| Se a igreja... | O programa |
| --- | --- |
| Exporta os convidados em planilha | Lê o CSV como vier: cabeçalhos do formulário, `;` ou `,`, acentos do Excel |
| Não exporta, ou exporta mal | Tem o próprio formulário de cadastro no painel do Join |
| Tem API ou webhook na plataforma | Um adaptador fino transforma o envio em convidado; o núcleo não muda |
| Não tem lista de células pronta | A planilha modelo e o cadastro pela tela montam a lista uma vez |
| Usa critérios além do endereço | Os pesos ficam num lugar só e mudam sem mexer nas regras |
| Não sabe se o líder fez contato | O líder confirma por um link na própria mensagem |
| Ainda não autorizou dados reais | Tudo roda com dados fictícios; dado real só entra no piloto, com autorização |

## Depois da v1.0

Direcionamento automático com regra de confiança, cadastro do convidado pelo celular na própria sala, integração com a plataforma da igreja e mapa das células.
