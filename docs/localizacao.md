# Localização: qual fonte transforma endereço em coordenadas

Medido em 9 de dezembro de 2026 com `scripts/medir_localizacao.py`. Só foram usados endereços públicos (logradouros), nunca dados de pessoas.

## Por que medir

No primeiro teste, para o mesmo CEP da Avenida das Américas (Barra da Tijuca), a BrasilAPI devolveu um ponto no Centro, a cerca de 20 km. Uma fonte que erra sem avisar é pior do que uma que não responde, porque a célula sugerida pareceria certa.

## Método

1. **Amostra:** CEPs de ruas inteiras do Rio de Janeiro e de Niterói, buscados no ViaCEP ("Rua Professor", "Rua Jornalista", "Rua Engenheiro"...), sem faixa de numeração e um por bairro. Uma rua curta inteira tem um só ponto plausível.
2. **Referência:** a rua no OpenStreetMap, pelo Nominatim. Só valeu quando o bairro devolvido conferia com o do CEP, para evitar ruas de mesmo nome em outro bairro.
3. **Medida:** distância em linha reta entre o ponto de cada fonte e a referência, e o tempo de resposta.

## Resultado (30 CEPs, 30 bairros)

| Fonte | Respondeu | Erro mediano | 90% até | Acima de 3 km | Tempo mediano |
| --- | --- | --- | --- | --- | --- |
| BrasilAPI (CEP) | 30/30 | 14,70 km | 31,00 km | 29 | 2,25 s |
| AwesomeAPI (CEP) | 30/30 | 0,02 km | 0,12 km | 0 | 0,07 s |
| Nominatim (CEP) | 3/30 | 0,05 km | 0,37 km | 0 | 0,62 s |
| Só o bairro (Nominatim) | 30/30 | 0,75 km | 2,02 km | 1 | 0,71 s |

## Leitura

- **BrasilAPI:** para 29 dos 30 CEPs, devolveu o centro da cidade. Fica de fora.
- **AwesomeAPI:** a melhor para CEP. A concordância de 20 m com a referência sugere que ela também parte do OpenStreetMap, então não é uma confirmação independente. Mas, para uma rua curta inteira, o ponto da rua é a resposta certa. Em avenidas longas divididas por faixa de número, ela devolve um ponto da avenida, não o trecho: no CEP 22640-100 (Av. das Américas, até o número 1600), o ponto ficou a cerca de 7 km do trecho de número baixo.
- **Nominatim por CEP:** quase não conhece CEPs brasileiros (3 de 30).
- **Só o bairro:** erra 750 m na mediana, o que basta para escolher entre células. O maior erro, 7,25 km, foi na Barra da Tijuca, um bairro muito extenso.

## Decisão

Ordem usada em `localizacao.py`:

1. **CEP na AwesomeAPI**, recusado se a cidade devolvida não for a informada (CEP digitado errado).
2. **Rua sem número**, com bairro e cidade, no Nominatim, aceita só se o bairro conferir.
3. **Só o bairro**, no Nominatim.
4. Sem resultado: o convidado vai para a fila manual.

O resultado guarda a precisão (`cep`, `rua` ou `bairro`), para a tela mostrar quando a distância é aproximada.

## Regras de uso e privacidade

- Saem do computador só o CEP, o nome da rua sem número, o bairro e a cidade. Um teste garante que número e complemento não saem.
- O Nominatim pede no máximo um pedido por segundo e a identificação do programa no `User-Agent`. O programa respeita as duas coisas e guarda tudo num cache local (`%APPDATA%\join-celulas\localizacao.db`), então a mesma rua não é perguntada de novo.
- "Não achei" fica no cache por 30 dias. Fonte fora do ar não entra no cache: o programa tenta a próxima fonte e repete a que falhou na vez seguinte.
- Os dados do OpenStreetMap têm licença ODbL; a tela que mostrar mapa ou coordenadas precisa dar o crédito "© colaboradores do OpenStreetMap".

## Armadilha encontrada

O Nominatim responde com erro 400 quando a busca livre (`q=`) vem junto com campos estruturados (`country=`). O erro aparecia como "não achei", e nenhum bairro era localizado. Os testes com fonte falsa não pegavam isso; um teste agora impede essa mistura.
