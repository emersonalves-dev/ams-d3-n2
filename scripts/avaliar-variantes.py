"""Avalia as variantes A e B sobre os MESMOS casos e grava o acertos.csv (AO1, item 1).

Saídas (na raiz do repositório):
    acertos.csv                    — variante_a,variante_b com 0/1, uma linha por caso,
                                     na ordem cronológica do conjunto (formato dos labs 05/06)
    resultados/decisoes-ao1.csv    — o detalhe: caso, rótulo, decisão e acerto de cada variante

Como rodar (na raiz, com o ambiente ativo):
    python scripts/avaliar-variantes.py
    python scripts/avaliar-variantes.py --casos data/casos/casos-ampliados.csv
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from ams.avaliacao import (
    CAMINHO_CASOS_AMPLIADOS,
    VARIANTES,
    acertos,
    carregar_casos_ampliados,
    metricas,
    rodar,
)

for _canal in (sys.stdout, sys.stderr):
    if hasattr(_canal, "reconfigure"):
        _canal.reconfigure(encoding="utf-8", errors="replace")

RAIZ = Path(__file__).resolve().parents[1]


def main() -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--casos", type=Path, default=CAMINHO_CASOS_AMPLIADOS)
    args = analisador.parse_args()

    casos = carregar_casos_ampliados(args.casos)
    if len(casos) < 60:
        print(f"❌ {len(casos)} casos — a AO1 pede >= 60")
        return 1

    decisoes = {v.nome: rodar(v, casos) for v in VARIANTES}
    acertos_por_variante = {nome: acertos(casos, d) for nome, d in decisoes.items()}

    with (RAIZ / "acertos.csv").open("w", encoding="utf-8", newline="") as arq:
        escritor = csv.writer(arq, lineterminator="\n")
        escritor.writerow([v.nome for v in VARIANTES])
        for linha in zip(*(acertos_por_variante[v.nome] for v in VARIANTES), strict=True):
            escritor.writerow(linha)

    (RAIZ / "resultados").mkdir(exist_ok=True)
    with (RAIZ / "resultados" / "decisoes-ao1.csv").open("w", encoding="utf-8", newline="") as arq:
        escritor = csv.writer(arq, lineterminator="\n")
        escritor.writerow(["id_caso", "data", "acao_correta", "falhou_depois",
                           "decisao_a", "decisao_b", "acerto_a", "acerto_b"])
        for i, caso in enumerate(casos):
            escritor.writerow([caso["id_caso"], caso["data"], caso["acao_correta"],
                               caso["falhou_depois"],
                               decisoes["variante_a"][i], decisoes["variante_b"][i],
                               acertos_por_variante["variante_a"][i],
                               acertos_por_variante["variante_b"][i]])

    print(f"Conjunto: {args.casos.name} — {len(casos)} casos")
    for v in VARIANTES:
        m = metricas(casos, decisoes[v.nome])
        print(f"  {v.nome}: acerto {m['acertos']}/{m['n']} = {m['acerto']:.4f} | "
              f"falhas liberadas {m['falhas_liberadas']} de {m['falharam']} | "
              f"paradas desnecessárias {m['paradas_desnecessarias']} de "
              f"{m['paradas_recomendadas']}")
    a, b = acertos_por_variante["variante_a"], acertos_por_variante["variante_b"]
    so_a = sum(1 for x, y in zip(a, b, strict=True) if x == 1 and y == 0)
    so_b = sum(1 for x, y in zip(a, b, strict=True) if x == 0 and y == 1)
    print(f"  pares discordantes: só A acerta = {so_a} | só B acerta = {so_b}")
    print("✅ gravados: acertos.csv e resultados/decisoes-ao1.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
