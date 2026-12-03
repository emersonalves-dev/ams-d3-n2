"""Comparação pareada de duas variantes do AMS — as contas da N2 da D3.

Tudo aqui opera sobre os vetores de acerto do `acertos.csv` (um 0/1 por
caso, uma coluna por variante, mesma ordem de casos). A unidade experimental
é o CASO: repetições da mesma entrada são combinadas numa observação por caso
(`combinar_repeticoes`) ANTES de qualquer função deste módulo.

Peças:
- `tabela_pareada` / `mcnemar_exato`: o teste pareado — só os pares
  discordantes carregam informação sobre a diferença;
- `ic_newcombe_pareado`: intervalo da DIFERENÇA de proporções pareadas
  (Newcombe 1998, método 10), que não degenera quando uma célula é zero;
- `ic_bootstrap_pareado`: o mesmo intervalo por reamostragem de casos — ou de
  GRUPOS de casos (máquinas), quando os casos não são independentes entre si;
- `casos_para_diferenca_pareada` / `casos_para_diferenca_independente` /
  `poder_pareado`: tamanho de amostra e poder (Connor 1987 para o pareado);
- `combinar_repeticoes`: maioria (decisão categórica) com desempate
  conservador, para quando a variante não for determinística (D10).

Só NumPy e SciPy; nenhuma função toca a rede.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from math import sqrt

import numpy as np
from scipy import stats

# Ordem de cautela usada no desempate da maioria: na dúvida, a mais segura.
ORDEM_DE_CAUTELA = ("parar_para_manutencao", "inspecionar_antes_de_operar", "seguir_operando")


def _vetor_binario(valores: Sequence[int]) -> np.ndarray:
    v = np.asarray(valores, dtype=int)
    if v.ndim != 1 or v.size == 0:
        raise ValueError("esperado um vetor 0/1 não vazio")
    if not np.isin(v, (0, 1)).all():
        raise ValueError("acertos precisam ser 0 (errou) ou 1 (acertou)")
    return v


def tabela_pareada(acertos_a: Sequence[int], acertos_b: Sequence[int]) -> dict[str, int]:
    """As quatro células do desenho pareado.

    `ambos`: A e B acertam; `so_b`: B acerta e A erra; `so_a`: A acerta e B
    erra; `nenhum`: os dois erram.
    """
    a, b = _vetor_binario(acertos_a), _vetor_binario(acertos_b)
    if a.size != b.size:
        raise ValueError("as duas variantes precisam ter sido avaliadas nos MESMOS casos")
    return {
        "n": int(a.size),
        "ambos": int(((a == 1) & (b == 1)).sum()),
        "so_b": int(((a == 0) & (b == 1)).sum()),
        "so_a": int(((a == 1) & (b == 0)).sum()),
        "nenhum": int(((a == 0) & (b == 0)).sum()),
    }


def mcnemar_exato(acertos_a: Sequence[int], acertos_b: Sequence[int]) -> dict[str, float]:
    """Teste de McNemar exato (bilateral): binomial dos discordantes com p = 1/2.

    Sob H0 (as duas variantes acertam com a mesma probabilidade), cada par
    discordante tem a mesma chance de cair para A ou para B.
    """
    t = tabela_pareada(acertos_a, acertos_b)
    discordantes = t["so_a"] + t["so_b"]
    if discordantes == 0:
        p = 1.0
    else:
        p = float(stats.binomtest(t["so_b"], discordantes, 0.5, alternative="two-sided").pvalue)
    return {**t, "discordantes": discordantes, "diferenca": (t["so_b"] - t["so_a"]) / t["n"], "p": p}


def wilson(k: int, n: int, nivel: float = 0.95) -> tuple[float, float]:
    """Intervalo de Wilson para uma proporção k/n."""
    if n <= 0 or not 0 <= k <= n:
        raise ValueError("precisa 0 <= k <= n e n > 0")
    z = float(stats.norm.ppf(0.5 + nivel / 2))
    p = k / n
    centro = (p + z * z / (2 * n)) / (1 + z * z / n)
    meia = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centro - meia), min(1.0, centro + meia)


def ic_newcombe_pareado(acertos_a: Sequence[int], acertos_b: Sequence[int],
                        nivel: float = 0.95) -> tuple[float, float, float]:
    """(diferença B − A, limite inferior, limite superior) — Newcombe, método 10.

    Combina os intervalos de Wilson das duas proporções corrigindo pela
    correlação phi entre as variantes (é o pareamento). Ao contrário do Wald,
    não colapsa quando uma célula discordante é zero.
    """
    t = tabela_pareada(acertos_a, acertos_b)
    n = t["n"]
    acertos_de_b = t["ambos"] + t["so_b"]
    acertos_de_a = t["ambos"] + t["so_a"]
    p1, p2 = acertos_de_b / n, acertos_de_a / n
    l1, u1 = wilson(acertos_de_b, n, nivel)
    l2, u2 = wilson(acertos_de_a, n, nivel)
    # phi da tabela 2x2 (linhas = B, colunas = A)
    linha1, linha2 = acertos_de_b, n - acertos_de_b
    coluna1, coluna2 = acertos_de_a, n - acertos_de_a
    produto = linha1 * linha2 * coluna1 * coluna2
    phi = 0.0 if produto == 0 else (t["ambos"] * t["nenhum"] - t["so_b"] * t["so_a"]) / sqrt(produto)
    d = p1 - p2
    delta = sqrt(max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    epsilon = sqrt(max(0.0, (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2))
    return d, max(-1.0, d - delta), min(1.0, d + epsilon)


def ic_bootstrap_pareado(acertos_a: Sequence[int], acertos_b: Sequence[int], *,
                         reamostragens: int = 10_000, semente: int, nivel: float = 0.95,
                         grupos: Sequence[object] | None = None) -> dict[str, object]:
    """Intervalo percentil da diferença B − A por reamostragem PAREADA.

    Reamostra-se o CASO inteiro (o par A/B junto), nunca A e B separadamente.
    Com `grupos` (ex.: a máquina de cada caso), reamostra-se o grupo inteiro —
    bootstrap por conglomerado, para quando casos da mesma máquina não são
    independentes entre si.
    """
    a, b = _vetor_binario(acertos_a), _vetor_binario(acertos_b)
    if a.size != b.size:
        raise ValueError("as duas variantes precisam ter sido avaliadas nos MESMOS casos")
    if reamostragens < 100:
        raise ValueError("reamostragens demais de poucas: use >= 100")
    rng = np.random.default_rng(semente)
    d = (b - a).astype(float)
    if grupos is None:
        indices = rng.integers(0, d.size, size=(reamostragens, d.size))
        distribuicao = d[indices].mean(axis=1)
    else:
        rotulos = np.asarray([str(g) for g in grupos])
        if rotulos.size != d.size:
            raise ValueError("um grupo por caso")
        unicos = np.unique(rotulos)
        soma = np.array([d[rotulos == g].sum() for g in unicos])
        tamanho = np.array([(rotulos == g).sum() for g in unicos])
        escolhidos = rng.integers(0, unicos.size, size=(reamostragens, unicos.size))
        distribuicao = soma[escolhidos].sum(axis=1) / tamanho[escolhidos].sum(axis=1)
    cauda = (1 - nivel) / 2
    baixo, alto = np.quantile(distribuicao, [cauda, 1 - cauda])
    return {"diferenca": float(d.mean()), "inferior": float(baixo), "superior": float(alto),
            "distribuicao": distribuicao, "reamostragens": reamostragens, "semente": semente}


def casos_para_diferenca_pareada(delta: float, discordancia: float, *,
                                 alfa: float = 0.05, poder: float = 0.80) -> int:
    """Casos necessários para o McNemar detectar `delta` (Connor, 1987).

    `discordancia` (psi) é a fração esperada de pares discordantes — quanto
    as variantes discordam, não quanto acertam. Precisa psi >= |delta|.
    """
    if not 0 < abs(delta) <= discordancia <= 1:
        raise ValueError("precisa 0 < |delta| <= discordancia <= 1")
    za, zb = stats.norm.ppf(1 - alfa / 2), stats.norm.ppf(poder)
    n = (za * sqrt(discordancia) + zb * sqrt(discordancia - delta**2)) ** 2 / delta**2
    return int(np.ceil(n))


def casos_para_diferenca_independente(p_base: float, delta: float, *,
                                      alfa: float = 0.05, poder: float = 0.80) -> int:
    """Casos POR VARIANTE se A e B fossem avaliadas em conjuntos diferentes."""
    p1, p2 = p_base, p_base + delta
    if not (0 < p1 < 1 and 0 < p2 < 1):
        raise ValueError("as duas proporções precisam ficar em (0, 1)")
    za, zb = stats.norm.ppf(1 - alfa / 2), stats.norm.ppf(poder)
    media = (p1 + p2) / 2
    n = (za * sqrt(2 * media * (1 - media)) + zb * sqrt(p1 * (1 - p1) + p2 * (1 - p2))) ** 2 / delta**2
    return int(np.ceil(n))


def poder_pareado(n: int, delta: float, discordancia: float, *, alfa: float = 0.05) -> float:
    """Poder aproximado do McNemar com n casos (inversão da fórmula de Connor)."""
    if not 0 < abs(delta) <= discordancia <= 1 or n < 1:
        raise ValueError("precisa n >= 1 e 0 < |delta| <= discordancia <= 1")
    za = stats.norm.ppf(1 - alfa / 2)
    zb = (abs(delta) * sqrt(n) - za * sqrt(discordancia)) / sqrt(discordancia - delta**2)
    return float(stats.norm.cdf(zb))


def combinar_repeticoes(decisoes: Sequence[str]) -> str:
    """Uma decisão por caso a partir de k execuções: maioria, desempate pela cautela.

    Ex.: [parar, seguir, seguir, parar, inspecionar] empata 2 a 2 → parar.
    """
    if not decisoes:
        raise ValueError("nenhuma repetição para combinar")
    contagem = Counter(decisoes)
    maximo = max(contagem.values())
    empatadas = {d for d, c in contagem.items() if c == maximo}
    for decisao in ORDEM_DE_CAUTELA:
        if decisao in empatadas:
            return decisao
    return sorted(empatadas)[0]
