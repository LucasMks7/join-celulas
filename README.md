# join-celulas

[![Testes](https://github.com/LucasMks7/join-celulas/actions/workflows/testes.yml/badge.svg)](https://github.com/LucasMks7/join-celulas/actions/workflows/testes.yml)

Direciona os convidados de uma igreja para a célula certa, em minutos.

Depois do culto, a equipe de integração recebe os visitantes e anota os dados de cada um. Hoje, alguém lê esses cadastros e escolhe à mão a célula de cada pessoa. Este programa sugere as células mais adequadas, explica o motivo, deixa a equipe aprovar com um clique e avisa o líder com a mensagem pronta.

> **Em construção.** Até aqui: a validação dos dados do convidado. O plano completo está em [PLANO.md](PLANO.md).

## Como a sugestão vai funcionar

1. **Filtra** as células impossíveis: público diferente da faixa etária, célula só de mulheres para um homem, dia que a pessoa não pode, sem vaga.
2. **Pontua** as que sobram: distância até o endereço que a pessoa escolheu, mesmo campus do culto que ela frequenta e quantos convidados o líder já recebeu.
3. **Explica**: "a 1,2 km, quarta-feira, jovens casados, líder com 2 convidados neste mês".
4. **Uma pessoa aprova.** O programa não decide sozinho até provar que acerta.

## O que já funciona

- `join_celulas.validacao.convidado_do_formulario` transforma os campos do formulário em um `Convidado`:
  - telefone em qualquer formato comum vira `+5521987654321`, pronto para o WhatsApp;
  - CEP vira `00000-000`;
  - cada opção de faixa etária do formulário vira um público;
  - os dias aceitam caixas marcadas ou texto de planilha ("segunda, quarta e sexta");
  - todos os problemas aparecem juntos, com mensagens que a equipe entende.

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
