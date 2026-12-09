"""Mede as fontes gratuitas que transformam CEP e bairro em coordenadas.

Uso: python scripts/medir_localizacao.py [quantidade]

Só usa endereços públicos (logradouros), nunca dados de pessoas.

Método:
1. Busca no ViaCEP CEPs de ruas inteiras (sem faixa de numeração), que
   têm um só ponto plausível.
2. A referência é a rua no OpenStreetMap (Nominatim), aceita só quando
   o bairro devolvido confere com o do CEP.
3. Para cada CEP, pergunta às fontes e mede a distância até a
   referência, o tempo de resposta e se houve resposta.
4. Mede também o erro de usar só o bairro, o caso de quem deixa o CEP
   em branco.

O Nominatim pede no máximo 1 pedido por segundo e uma identificação do
programa; o script respeita as duas coisas.
"""

from __future__ import annotations

import json
import math
import statistics
import sys
import time
import unicodedata
import urllib.parse
import urllib.request

AGENTE = "join-celulas/0.1 (+https://github.com/LucasMks7/join-celulas)"
TERMOS = [
    ("RJ", "Rio de Janeiro", t)
    for t in (
        "Rua Professor", "Rua Jornalista", "Rua Engenheiro", "Rua Doutor",
        "Rua Coronel", "Rua General", "Rua Almirante", "Rua Desembargador",
    )
] + [("RJ", "Niteroi", "Rua Doutor"), ("RJ", "Niteroi", "Rua Professor")]

_ultimo_nominatim = 0.0


def simples(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "")
    return " ".join("".join(c for c in t if not unicodedata.combining(c)).lower().split())


def pedir(url: str) -> tuple[object | None, float]:
    inicio = time.perf_counter()
    try:
        pedido = urllib.request.Request(url, headers={"User-Agent": AGENTE})
        with urllib.request.urlopen(pedido, timeout=15) as resposta:
            dados = json.load(resposta)
    except Exception:
        dados = None
    return dados, time.perf_counter() - inicio


def nominatim(parametros: dict[str, str]) -> tuple[object | None, float]:
    global _ultimo_nominatim
    espera = 1.1 - (time.monotonic() - _ultimo_nominatim)
    if espera > 0:
        time.sleep(espera)
    _ultimo_nominatim = time.monotonic()
    consulta = urllib.parse.urlencode(
        {**parametros, "countrycodes": "br", "format": "jsonv2", "limit": "1", "addressdetails": "1"}
    )
    return pedir(f"https://nominatim.openstreetmap.org/search?{consulta}")


def km(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distância em linha reta (haversine)."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def amostra(quantidade: int) -> list[dict]:
    """CEPs de ruas inteiras, espalhados por bairros diferentes."""
    por_bairro: dict[str, list[dict]] = {}
    for uf, cidade, termo in TERMOS:
        url = f"https://viacep.com.br/ws/{uf}/{urllib.parse.quote(cidade)}/{urllib.parse.quote(termo)}/json/"
        dados, _ = pedir(url)
        for item in dados or []:
            if not item.get("complemento") and item.get("bairro"):
                por_bairro.setdefault(item["bairro"], []).append(item)
    escolhidos: list[dict] = []
    while len(escolhidos) < quantidade and any(por_bairro.values()):
        for lista in por_bairro.values():
            if lista and len(escolhidos) < quantidade:
                escolhidos.append(lista.pop(0))
    return escolhidos


def ponto_brasilapi(cep: str):
    dados, t = pedir(f"https://brasilapi.com.br/api/cep/v2/{cep}")
    c = ((dados or {}).get("location") or {}).get("coordinates") or {}
    if c.get("latitude") and c.get("longitude"):
        return (float(c["latitude"]), float(c["longitude"])), t
    return None, t


def ponto_awesome(cep: str):
    dados, t = pedir(f"https://cep.awesomeapi.com.br/json/{cep}")
    if isinstance(dados, dict) and dados.get("lat") and dados.get("lng"):
        return (float(dados["lat"]), float(dados["lng"])), t
    return None, t


def ponto_nominatim_cep(cep: str):
    dados, t = nominatim({"postalcode": f"{cep[:5]}-{cep[5:]}", "country": "Brazil"})
    if dados:
        return (float(dados[0]["lat"]), float(dados[0]["lon"])), t
    return None, t


def ponto_bairro(bairro: str, cidade: str):
    dados, t = nominatim({"q": f"{bairro}, {cidade}, RJ"})
    if dados:
        return (float(dados[0]["lat"]), float(dados[0]["lon"])), t
    return None, t


FONTES = {
    "BrasilAPI (CEP)": ponto_brasilapi,
    "AwesomeAPI (CEP)": ponto_awesome,
    "Nominatim (CEP)": ponto_nominatim_cep,
}


def main() -> None:
    quantidade = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    erros: dict[str, list[float]] = {nome: [] for nome in [*FONTES, "Só o bairro"]}
    tempos: dict[str, list[float]] = {nome: [] for nome in erros}
    sem_resposta: dict[str, int] = {nome: 0 for nome in erros}
    usados = 0

    for item in amostra(quantidade * 2):
        if usados >= quantidade:
            break
        cep = item["cep"].replace("-", "")
        ref, _ = nominatim({"street": item["logradouro"], "city": item["localidade"], "state": "RJ"})
        if not ref:
            continue
        endereco = ref[0].get("address", {})
        bairro_ref = endereco.get("suburb") or endereco.get("neighbourhood") or ""
        if simples(bairro_ref) != simples(item["bairro"]):
            continue  # Rua com o mesmo nome em outro bairro: referência duvidosa.
        referencia = (float(ref[0]["lat"]), float(ref[0]["lon"]))
        usados += 1

        linha = [f"{item['cep']} {item['logradouro'][:28]:28} {item['bairro'][:20]:20}"]
        medidas = {nome: f(cep) for nome, f in FONTES.items()}
        medidas["Só o bairro"] = ponto_bairro(item["bairro"], item["localidade"])
        for nome, (ponto, tempo) in medidas.items():
            tempos[nome].append(tempo)
            if ponto is None:
                sem_resposta[nome] += 1
                linha.append("   --  ")
            else:
                erro = km(ponto, referencia)
                erros[nome].append(erro)
                linha.append(f"{erro:6.2f}")
        print(" ".join(linha), flush=True)

    print(f"\n{usados} CEPs de ruas inteiras (referência: a rua no OpenStreetMap)\n")
    print("| Fonte | Respondeu | Erro mediano | Erro de 90% | Acima de 3 km | Tempo mediano |")
    print("| --- | --- | --- | --- | --- | --- |")
    for nome, lista in erros.items():
        respondeu = usados - sem_resposta[nome]
        if lista:
            ordenados = sorted(lista)
            p90 = ordenados[min(len(ordenados) - 1, math.ceil(0.9 * len(ordenados)) - 1)]
            longe = sum(e > 3 for e in lista)
            print(
                f"| {nome} | {respondeu}/{usados} | {statistics.median(lista):.2f} km | "
                f"{p90:.2f} km | {longe} | {statistics.median(tempos[nome]):.2f} s |"
            )
        else:
            print(f"| {nome} | 0/{usados} | | | | |")


if __name__ == "__main__":
    main()
