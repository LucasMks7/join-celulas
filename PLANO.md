# join-celulas

Direciona os convidados de uma igreja para a célula certa, em minutos.

Depois do culto, a equipe de integração (o "Join") recebe os visitantes e preenche um formulário com os dados de cada um. O programa sugere as células mais adequadas, com o motivo de cada sugestão, e envia o convidado aos supervisores do setor da melhor delas. Um deles aprova com um clique, e o líder recebe os dados para fazer o primeiro contato. Depois, o líder registra o caminho do convidado: contato, primeira reunião, frequência, membresia ou desistência.

O repositório se chama `join-celulas`; a pasta local, `05-join-celulas`.

## Objetivo

- **Uso real:** encurtar o tempo entre o culto e o primeiro contato do líder, e diminuir o trabalho manual de quem hoje faz o direcionamento.
- **Repertório:** mostrar um sistema que resolve um problema de verdade: regras de negócio testáveis, geolocalização, SQL, interface web e cuidado com dados pessoais (LGPD).

## Como funciona hoje (até onde se sabe)

1. No culto, os convidados são chamados para uma sala e preenchem um formulário na plataforma da igreja.
2. Os dados ficam guardados nessa plataforma. Uma pessoa paga escolhe a célula de cada convidado.
3. Os líderes estão cadastrados em um aplicativo, com nome, celular e e-mail, e recebem os convidados.

A hierarquia (Lucas, 09/12): **rede → distrito → área → setor → célula**. São umas 6 redes (Branca, Azul, Laranja...), cada uma com muitas células. Os **supervisores** cuidam de um **setor** (no exemplo real, 2 supervisores e 6 células); cada **célula** tem um **líder**. Distrito e área ainda não entram no programa: não mudam quem aprova.

## O que o Lucas quer (questionário de 09/12)

Depois de ver o minimundo, Lucas disse que o sistema estava muito longe do que ele quer e respondeu um questionário. O que mudou o rumo:

- **Em uma frase:** otimizar a alocação de convidados nas células, melhor, mais rápido e com mais precisão do que a pesquisa feita à mão.
- **Quem usa:** líderes e supervisores. O supervisor recebe só os convidados das células do setor dele; aprovado, o líder vê os dados.
- **Papéis:** o líder entra em contato e confirma que entrou; o supervisor aprova o envio para uma célula. **Auxiliares ficam de fora.** Quem fala com o convidado é sempre o líder: o sistema não manda mensagens.
- **O que faltava:** parecer um produto, não uma planilha; os termos certos; visual; **login, cada um vendo só o seu**; menos redundância; confiança no algoritmo de direcionamento.
- **Onde:** no celular, como site ou app. **Entrada automática** pelo formulário, sem ninguém exportar planilha.
- **Depois do envio:** se o líder fez contato, se o convidado foi à primeira reunião, se está frequentando, se virou membro, se desistiu e por quê.
- **Restrições:** gratuito ou quase; quem mantém é o Lucas.

## Como vai funcionar (decidido em 09/12)

1. **O convidado preenche o formulário que a igreja já usa**, e o Join envia a planilha exportada.
2. **O programa sugere** as melhores células, com o motivo.
3. **O convidado vai para o setor da melhor célula.** Não depende de um mapa "região → setor": cai no setor que tem a melhor célula.
4. **Qualquer supervisor do setor aprova** com um clique, escolhe outra célula da lista ou recusa. Na recusa, a próxima sugestão vai para os supervisores do setor dela.
5. **O líder vê o convidado** com o telefone, entra em contato e registra o caminho dele (contato, primeira reunião, frequência, membro, desistência com motivo).
6. **Sem contato em 48 horas**, o supervisor é avisado.
7. **O Join cuida da fila manual**: quem não teve nenhuma célula adequada.

**Acompanhamento mensal (ideia do Lucas):** no começo de cada mês, o líder informa quantos membros ativos a célula tem e, se quiser, de quem ela mais precisa (homens ou mulheres), para cuidar do equilíbrio e do engajamento do grupo. Isso pesa nas sugestões, mas não exclui ninguém.

**Auxiliares fora do sistema** (Lucas, 09/12): eles nem entram nesse processo. Saíram na sessão 72 (migração 3).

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
5. **Quem conhece a célula decide.** O programa sugere e o supervisor da célula aprova. O automático só liga quando as sugestões provarem que acertam.
6. **A célula diz do que precisa.** O acompanhamento mensal do líder entra na conta.

## Decisões

- **Núcleo em Python, sem servidor no começo.** As regras ficam numa biblioteca testada, usada primeiro pela linha de comando. Com supervisores e líderes usando, o programa vira um site hospedado (etapa C).
- **Não depender das respostas da igreja.** Pedido do Lucas (09/12): fazer a melhor versão possível qualquer que seja o cenário. Cada ponto incerto tem um caminho que funciona sozinho, listado em "Cenários cobertos".
- **Banco:** SQLite com SQL escrito à mão. Se o programa for hospedado para várias pessoas usarem, PostgreSQL.
- **Supervisão por setor** (sessão 72, substitui a supervisão por rede da sessão 69): qualquer supervisor do setor aprova o convidado de qualquer célula dele, e só dele. Tabela `supervisores_do_setor` (migração 3); o supervisor citado numa linha da planilha passa a supervisionar o setor da célula. Na migração, cada rede vira um setor com o mesmo nome, para nenhum banco perder a fila; planilha sem a coluna `setor` usa a rede como setor. Célula sem setor não tem quem aprove: o convidado dela vai para o Join.
- **Visão geral** (sessão 72, pedido do Lucas para mostrar à liderança): uma página com o caminho em cinco passos, os números, cada setor com supervisores e células (vagas, aguardando, aprovados) e cada convidado com onde está e por quê. Sem telefones.
- **Nomes reais só no computador do Lucas:** o exemplo real do setor dele fica em `exemplos/local/`, fora do git. O repositório é público e o dado é sensível (convicção religiosa).
- **Interface:** FastAPI com HTML e CSS montados no servidor e formulários comuns, sem framework (sessão 69). Funciona sem JavaScript em qualquer celular; JavaScript só onde fizer falta. As regras ficam em `fluxo.py`, e a tela só as chama.
- **Desenho das telas no Figma** (pedido em 09/12, feito na sessão 70), modelado a partir das regras já testadas: supervisor, líder e rascunho do Join. O CSS de `web.py` segue os mesmos componentes (botões e selos).
- **O formulário da igreja continua** (decidido em 09/12, a pedido do Lucas): ele funciona bem e já está no fluxo do culto. O programa lê a exportação dele como vem; o Join não digita convidados.
- **Supervisores cuidam das células do setor** (regra do Lucas, 09/12): cadastram células novas, encerram as que acabam e cadastram ou trocam o líder. Encerrar não apaga: a célula sai das sugestões e das listas, e o histórico dos convidados que passaram por ela continua. Um supervisor também pode liderar uma célula; a pessoa é a mesma (o telefone), com os dois papéis.
- **Minimundo** (09/12): exemplos fictícios com o formato do setor real (Setor Maré da Rede Branca: 2 supervisores, 6 células), para estudar e comparar regras.
- **Só o líder informa o acompanhamento mensal** (sessão 70) e só ele vê o telefone do convidado.
- **Localização (medida na sessão 63, [docs/localizacao.md](docs/localizacao.md)):** CEP na AwesomeAPI (erro mediano de 20 m), depois rua sem número no Nominatim, depois só o bairro (erro mediano de 750 m). A BrasilAPI ficou de fora: devolveu o centro da cidade para 29 de 30 CEPs. Saem só CEP, rua sem número, bairro e cidade, com cache local.
- **Células só de segunda a sexta.** Não há célula no fim de semana; a planilha recusa sábado e domingo.
- **Contato com o convidado:** sempre o líder, pelo telefone ou WhatsApp dele (Lucas, 09/12). O sistema não manda mensagens; no máximo, um link `wa.me` que abre a conversa.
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
- Acompanhamento mensal (sessão 68): cada membro ativo acima do tamanho ideal (12, ajustável) soma 0,5 km; se a célula pediu o sexo do convidado, tira 1 km; se pediu o oposto, soma 2 km (só penalizar o oposto deixaria empatadas a célula que pediu e a que não pediu nada). Atualização com mais de 45 dias, ou nenhuma, não conta, e o supervisor vê o aviso.

O campus ficou de fora: o próprio formulário diz que o endereço escolhido decide o campus, e a distância já cobre isso.

Se nenhuma célula passar nos filtros, o convidado vai para a fila de "direcionar à mão", com o filtro que eliminou cada candidata. Os pesos começam escolhidos à mão e ficam num lugar só, para ajustar com o uso.

## Dados principais

| Tabela | O que guarda |
| --- | --- |
| `redes` | Nome da rede |
| `setores` | Nome do setor e a rede dele |
| `supervisores_do_setor` | Quem supervisiona cada setor |
| `pessoas` | Supervisores e líderes: nome, celular, e-mail; identificadas pelo telefone |
| `celulas` | Rede, setor, líder, supervisor citado na planilha, campus, dia, horário, endereço, coordenadas, público, só mulheres/homens, vagas, ativa |
| `acompanhamentos` | Um por célula e mês: membros ativos e de quem a célula mais precisa |
| `convidados` | Os dados do formulário, já validados; o mesmo telefone em 30 dias é a mesma visita |
| `sugestoes` | As células sugeridas para cada convidado, com custo e motivo |
| `direcionamentos` | A célula escolhida e a situação: aguardando supervisor → aprovado → líder avisado → contato feito ou sem contato; ou recusado |

## Riscos

| Risco | O que fazer |
| --- | --- |
| A plataforma atual não exportar os dados | Um formulário próprio, simples, com os mesmos campos (só se precisar) |
| A igreja não ter a lista de células com endereço, dia e público | Montar a planilha de células junto com a liderança antes do piloto |
| Endereço digitado errado ou incompleto | CEP, depois rua sem número, depois bairro; CEP de outra cidade é recusado; sem localização, vai para a fila manual |
| Dados pessoais vazarem | Nada real no repositório; acesso por papel; só o necessário para cada líder; apagar o que não for mais usado |
| Sugestão ruim afastar o convidado | Revisão humana até medir a taxa de acerto |
| O projeto crescer antes de ser usado | Primeiro a linha de comando com um CSV; a tela só depois de a sugestão fazer sentido para a equipe |

## Cuidados (LGPD)

- O repositório nunca leva dados reais. Testes e exemplos usam pessoas e endereços fictícios.
- Dado religioso é dado pessoal sensível (LGPD, art. 5º, II). Usar só para a finalidade informada no formulário: encaminhar para a célula.
- O líder vê só os convidados da própria célula; o supervisor, os do setor que supervisiona.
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
| Não exporta, ou exporta mal | Um formulário próprio com os mesmos campos, feito só se precisar |
| Tem API ou webhook na plataforma | Um adaptador fino transforma o envio em convidado; o núcleo não muda |
| Não tem lista de células pronta | A planilha modelo e o cadastro pela tela montam a lista uma vez |
| Usa critérios além do endereço | Os pesos ficam num lugar só e mudam sem mexer nas regras |
| Não sabe se o líder fez contato | O líder confirma por um link na própria mensagem |
| Ainda não autorizou dados reais | Tudo roda com dados fictícios; dado real só entra no piloto, com autorização |

## Depois da v1.0

Direcionamento automático com regra de confiança, cadastro do convidado pelo celular na própria sala, integração com a plataforma da igreja e mapa das células.
