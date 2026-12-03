"""Testes das contas da comparação pareada (N2 da D3). Nenhum toca a rede."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from ams import estatistica as est

RAIZ = Path(__file__).resolve().parents[1]


def _acertos_csv() -> tuple[list[int], list[int]]:
    with (RAIZ / "acertos.csv").open(encoding="utf-8") as arq:
        linhas = list(csv.DictReader(arq))
    return [int(r["variante_a"]) for r in linhas], [int(r["variante_b"]) for r in linhas]


def test_tabela_pareada_conta_as_quatro_celulas():
    t = est.tabela_pareada([1, 1, 0, 0, 0], [1, 0, 1, 1, 0])
    assert t == {"n": 5, "ambos": 1, "so_b": 2, "so_a": 1, "nenhum": 1}


def test_tabela_pareada_recusa_tamanhos_diferentes_e_valores_fora_de_0_1():
    with pytest.raises(ValueError, match="MESMOS casos"):
        est.tabela_pareada([1, 0], [1, 0, 1])
    with pytest.raises(ValueError, match="0 \\(errou\\)"):
        est.tabela_pareada([1, 2], [1, 0])


def test_mcnemar_exato_10_contra_0_e_2_elevado_a_menos_9():
    a = [0] * 10 + [1] * 50
    b = [1] * 10 + [1] * 50
    r = est.mcnemar_exato(a, b)
    assert r["discordantes"] == 10
    assert r["p"] == pytest.approx(2 * 0.5**10)
    assert r["diferenca"] == pytest.approx(10 / 60)


def test_mcnemar_sem_discordantes_da_p_1():
    assert est.mcnemar_exato([1, 0, 1], [1, 0, 1])["p"] == 1.0


def test_wilson_bate_valor_de_referencia():
    # Wilson 95% para 43/60 (referência calculada à mão)
    baixo, alto = est.wilson(43, 60)
    assert baixo == pytest.approx(0.5927, abs=1e-3)
    assert alto == pytest.approx(0.8148, abs=1e-3)


def test_newcombe_contem_a_diferenca_e_nao_colapsa_com_celula_zero():
    a, b = _acertos_csv()
    d, baixo, alto = est.ic_newcombe_pareado(a, b)
    assert d == pytest.approx(10 / 60)
    assert baixo < d < alto
    assert baixo > 0  # 10 x 0 discordantes: o intervalo não cruza o zero
    assert alto - baixo > 0.05  # e não é degenerado (o Wald com so_a=0 seria otimista)


def test_newcombe_e_simetrico_ao_trocar_as_variantes():
    a, b = _acertos_csv()
    d1, l1, u1 = est.ic_newcombe_pareado(a, b)
    d2, l2, u2 = est.ic_newcombe_pareado(b, a)
    assert d2 == pytest.approx(-d1)
    assert l2 == pytest.approx(-u1)
    assert u2 == pytest.approx(-l1)


def test_bootstrap_pareado_e_reproduzivel_com_a_semente():
    a, b = _acertos_csv()
    r1 = est.ic_bootstrap_pareado(a, b, reamostragens=2_000, semente=20261107)
    r2 = est.ic_bootstrap_pareado(a, b, reamostragens=2_000, semente=20261107)
    assert (r1["inferior"], r1["superior"]) == (r2["inferior"], r2["superior"])
    assert r1["inferior"] <= r1["diferenca"] <= r1["superior"]


def test_bootstrap_por_conglomerado_aceita_grupos_e_confere_tamanho():
    a, b = [0, 0, 1, 1], [1, 1, 1, 0]
    r = est.ic_bootstrap_pareado(a, b, reamostragens=500, semente=1, grupos=["m1", "m1", "m2", "m3"])
    assert -1 <= r["inferior"] <= r["superior"] <= 1
    with pytest.raises(ValueError, match="um grupo por caso"):
        est.ic_bootstrap_pareado(a, b, reamostragens=500, semente=1, grupos=["m1"])


def test_tamanho_de_amostra_pareado_menor_que_o_independente():
    pareado = est.casos_para_diferenca_pareada(0.05, 0.167)
    independente = est.casos_para_diferenca_independente(0.717, 0.05)
    assert 480 < pareado < 560          # ~521 pela fórmula de Connor
    assert independente > 2 * pareado   # e são POR variante


def test_tamanho_de_amostra_recusa_discordancia_menor_que_delta():
    with pytest.raises(ValueError):
        est.casos_para_diferenca_pareada(0.20, 0.10)


def test_poder_inverte_o_tamanho_de_amostra():
    n = est.casos_para_diferenca_pareada(0.10, 0.20)
    assert est.poder_pareado(n, 0.10, 0.20) == pytest.approx(0.80, abs=0.01)


def test_combinar_repeticoes_maioria_e_desempate_conservador():
    assert est.combinar_repeticoes(["seguir_operando"] * 3 + ["parar_para_manutencao"] * 2) == "seguir_operando"
    empate = ["parar_para_manutencao", "seguir_operando", "seguir_operando",
              "parar_para_manutencao", "inspecionar_antes_de_operar"]
    assert est.combinar_repeticoes(empate) == "parar_para_manutencao"
    with pytest.raises(ValueError):
        est.combinar_repeticoes([])
