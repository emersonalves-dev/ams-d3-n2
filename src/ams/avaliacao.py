"""Avaliação pareada das variantes do AMS sobre o mesmo conjunto (AO1 da D3).

Peças:
- `carregar_casos_ampliados`: lê o CSV no formato da D2, aceitando
  `horas_desde_manutencao` vazio (vira None — nenhuma variante usa o campo,
  e o faltante é tratado explicitamente, não convertido em zero);
- `rodar`: executa uma variante em ordem cronológica — decide, depois o
  ambiente revela o desfecho, que alimenta o estado do caso seguinte;
- `metricas`: a primária e as duas secundárias do agent-spec (seção 4);
- `medir_latencia`: tempo de cada invocação de `decidir`, em microssegundos.
"""

from __future__ import annotations

import csv
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ams import baseline, variante_b

RAIZ_DO_PACOTE = Path(__file__).resolve().parent.parent.parent
CAMINHO_CASOS_AMPLIADOS = RAIZ_DO_PACOTE / "data" / "casos" / "casos-ampliados.csv"

PARAR = "parar_para_manutencao"
SEGUIR = "seguir_operando"


@dataclass(frozen=True)
class Variante:
    nome: str
    decidir: Callable[[dict, baseline.EstadoDaFrota], str]
    novo_estado: Callable[[], baseline.EstadoDaFrota]


VARIANTES: tuple[Variante, ...] = (
    Variante("variante_a", baseline.decidir, baseline.EstadoDaFrota),
    Variante("variante_b", variante_b.decidir, variante_b.EstadoPorMaquina),
)


def carregar_casos_ampliados(caminho: str | Path = CAMINHO_CASOS_AMPLIADOS) -> list[dict]:
    """CSV de casos rotulados, ordenado por data (ordenação estável: dentro do
    dia, vale a ordem do arquivo — a mesma do `baseline.carregar_casos`)."""
    with Path(caminho).open(encoding="utf-8-sig", newline="") as arquivo:
        casos = list(csv.DictReader(arquivo))
    if not casos:
        raise ValueError(f"conjunto vazio: {caminho}")
    casos.sort(key=lambda r: r["data"])
    for r in casos:
        r["idade_meses"] = int(r["idade_meses"])
        r["temperatura_c"] = float(r["temperatura_c"])
        r["vibracao_mm_s"] = float(r["vibracao_mm_s"])
        horas = r["horas_desde_manutencao"].strip()
        r["horas_desde_manutencao"] = float(horas) if horas else None
        r["falhou_depois"] = int(r["falhou_depois"])
        if r["acao_correta"] not in (PARAR, SEGUIR, "inspecionar_antes_de_operar"):
            raise ValueError(f"{r['id_caso']}: rótulo desconhecido {r['acao_correta']!r}")
    ids = [r["id_caso"] for r in casos]
    if len(set(ids)) != len(ids):
        raise ValueError("id_caso duplicado no conjunto")
    return casos


def rodar(variante: Variante, casos: list[dict]) -> list[str]:
    """Decisões da variante, caso a caso, na ordem dada."""
    estado = variante.novo_estado()
    decisoes: list[str] = []
    for caso in casos:
        decisoes.append(variante.decidir(caso, estado))
        estado.registrar_desfecho(caso)
    return decisoes


def acertos(casos: list[dict], decisoes: list[str]) -> list[int]:
    return [int(d == c["acao_correta"]) for c, d in zip(casos, decisoes, strict=True)]


def metricas(casos: list[dict], decisoes: list[str]) -> dict[str, float | int]:
    """Primária (acerto) e as duas secundárias do agent-spec."""
    n = len(casos)
    certos = sum(acertos(casos, decisoes))
    falharam = [i for i, c in enumerate(casos) if c["falhou_depois"] == 1]
    liberadas = sum(1 for i in falharam if decisoes[i] == SEGUIR)
    paradas = [i for i, d in enumerate(decisoes) if d == PARAR]
    desnecessarias = sum(1 for i in paradas if casos[i]["acao_correta"] != PARAR)
    return {
        "n": n,
        "acertos": certos,
        "acerto": certos / n,
        "falharam": len(falharam),
        "falhas_liberadas": liberadas,
        "paradas_recomendadas": len(paradas),
        "paradas_desnecessarias": desnecessarias,
    }


def medir_latencia(variante: Variante, casos: list[dict], rodadas: int) -> list[float]:
    """Microssegundos por invocação de `decidir`, `rodadas` passadas completas.

    Cada passada recria o estado e percorre os casos em ordem (como em
    produção); o relógio envolve só a chamada de `decidir`.
    """
    if rodadas < 1:
        raise ValueError("rodadas precisa ser >= 1")
    tempos: list[float] = []
    for _ in range(rodadas):
        estado = variante.novo_estado()
        for caso in casos:
            inicio = time.perf_counter_ns()
            variante.decidir(caso, estado)
            tempos.append((time.perf_counter_ns() - inicio) / 1_000)
            estado.registrar_desfecho(caso)
    return tempos
