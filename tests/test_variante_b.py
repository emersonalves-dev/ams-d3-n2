"""Testes da variante B, da avaliação pareada e do conjunto ampliado (AO1 da D3)."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from ams import avaliacao, baseline, variante_b

RAIZ = Path(__file__).resolve().parents[1]
RESERVA = RAIZ / "data" / "casos" / "casos-de-reserva.csv"


def _registro(**campos: object) -> dict:
    base = {"id_caso": "X", "data": "2026-04-01", "tipo_maquina": "TORNO",
            "idade_meses": 40, "temperatura_c": 60.0, "vibracao_mm_s": 3.0,
            "horas_desde_manutencao": 100.0, "acao_correta": "seguir_operando",
            "falhou_depois": 0}
    base.update(campos)
    return base


def test_faixa_de_limiar_vira_inspecao_na_b_e_parada_na_a() -> None:
    caso = _registro(vibracao_mm_s=7.2)
    assert baseline.decidir(caso, baseline.EstadoDaFrota()) == "parar_para_manutencao"
    assert variante_b.decidir(caso, variante_b.EstadoPorMaquina()) == \
        "inspecionar_antes_de_operar"


@pytest.mark.parametrize("vibracao", [7.5, 8.4])
def test_vibracao_a_partir_de_7_5_para_direto_na_b(vibracao: float) -> None:
    caso = _registro(vibracao_mm_s=vibracao)
    assert variante_b.decidir(caso, variante_b.EstadoPorMaquina()) == "parar_para_manutencao"


def test_uma_falha_da_mesma_maquina_basta_na_b() -> None:
    estado = variante_b.EstadoPorMaquina()
    estado.registrar_desfecho(_registro(falhou_depois=1))
    mesma = _registro(data="2026-04-02")
    outra_da_familia = _registro(data="2026-04-02", idade_meses=12)
    assert variante_b.decidir(mesma, estado) == "inspecionar_antes_de_operar"
    assert variante_b.decidir(outra_da_familia, estado) == "seguir_operando"


def test_memoria_da_maquina_esquece_depois_da_janela() -> None:
    estado = variante_b.EstadoPorMaquina()
    estado.registrar_desfecho(_registro(data="2026-04-01", falhou_depois=1))
    estado.registrar_desfecho(_registro(data="2026-04-10", idade_meses=12))
    assert estado.falhas_recentes_da_maquina(("TORNO", 40)) == 0


def test_a_reproduz_a_linha_de_base_da_d2_na_reserva() -> None:
    casos = avaliacao.carregar_casos_ampliados(RESERVA)
    m = avaliacao.metricas(casos, avaliacao.rodar(avaliacao.VARIANTES[0], casos))
    assert (m["acertos"], m["falhas_liberadas"], m["paradas_desnecessarias"]) == (25, 2, 2)


def test_conjunto_ampliado_tem_60_casos_e_contem_a_reserva() -> None:
    casos = avaliacao.carregar_casos_ampliados()
    assert len(casos) >= 60
    with RESERVA.open(encoding="utf-8-sig", newline="") as arq:
        ids_reserva = {r["id_caso"] for r in csv.DictReader(arq)}
    assert ids_reserva <= {c["id_caso"] for c in casos}


def test_horas_vazia_vira_none_e_nao_zero() -> None:
    casos = avaliacao.carregar_casos_ampliados()
    faltantes = [c for c in casos if c["horas_desde_manutencao"] is None]
    assert faltantes, "o conjunto ampliado declara faltantes em horas_desde_manutencao"
    assert all(c["horas_desde_manutencao"] != 0.0 for c in faltantes)


def test_acertos_csv_bate_com_a_avaliacao() -> None:
    casos = avaliacao.carregar_casos_ampliados()
    with (RAIZ / "acertos.csv").open(encoding="utf-8", newline="") as arq:
        linhas = list(csv.DictReader(arq))
    assert len(linhas) == len(casos)
    for variante in avaliacao.VARIANTES:
        esperado = avaliacao.acertos(casos, avaliacao.rodar(variante, casos))
        assert [int(linha[variante.nome]) for linha in linhas] == esperado
        assert {linha[variante.nome] for linha in linhas} <= {"0", "1"}


def test_rotulo_desconhecido_e_recusado(tmp_path: Path) -> None:
    arquivo = tmp_path / "casos.csv"
    campos = list(_registro())
    with arquivo.open("w", encoding="utf-8", newline="") as arq:
        escritor = csv.DictWriter(arq, fieldnames=campos)
        escritor.writeheader()
        escritor.writerow(_registro(acao_correta="talvez"))
    with pytest.raises(ValueError, match="rótulo desconhecido"):
        avaliacao.carregar_casos_ampliados(arquivo)


def test_latencia_devolve_uma_medida_por_invocacao() -> None:
    casos = avaliacao.carregar_casos_ampliados(RESERVA)
    tempos = avaliacao.medir_latencia(avaliacao.VARIANTES[1], casos, rodadas=3)
    assert len(tempos) == 3 * len(casos)
    assert all(t >= 0 for t in tempos)
