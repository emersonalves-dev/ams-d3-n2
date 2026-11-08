"""Amplia o conjunto de avaliação do AMS de 30 para 60 casos rotulados (AO1, item 1).

Procedência — dita sem rodeio
-----------------------------
O caminho padrão não tem uma fonte real de ordens de serviço com a DECISÃO
correta rotulada: o AI4I 2020 traz o desfecho (falhou ou não), não a decisão,
e não tem vibração nem família de máquina (seção 4 do agent-spec). Os 30 casos
da reserva (C01–C30, março/2026) vieram prontos da coordenação. Os 30 novos
(C31–C60, abril/2026) são produzidos aqui por SIMULAÇÃO SEMEADA:

1. uma frota fixa de 12 máquinas (identidade da máquina é variável OCULTA —
   não vai para o CSV, como na planta real, onde o AMS só vê tipo e idade);
2. para cada ordem sorteia-se um cenário (normal, limítrofe, temperatura alta,
   vibração alta, faixa de limiar, degradação, defeito intermitente) e as
   leituras a partir das faixas observadas na reserva;
3. o desfecho `falhou_depois` sai de uma probabilidade por cenário;
4. o rótulo `acao_correta` sai da RUBRICA DE ROTULAGEM abaixo, a mesma que
   reproduz os 30 rótulos da reserva (o script confere e aborta se não
   reproduzir). A rubrica usa o que o rotulador sabe e o agente não: a
   identidade da máquina e o desfecho (rótulo em retrospecto).

A rubrica foi fixada ANTES de a variante B ser avaliada no conjunto ampliado,
e a semente é a primeira usada (sem escolher semente pelo resultado).

Registro de decisão: a primeira versão sorteava o cenário de cada ordem com
reposição e saiu 18 "inspecionar" / 11 "seguir" / 1 "parar" — desequilibrada
frente à reserva (16/7/7). Foi descartada por DESENHO, antes de qualquer
variante rodar: a versão atual fixa a QUANTIDADE de cada cenário (estratos
calibrados na reserva) e sorteia só a ordem, a máquina, as leituras e o
desfecho. Mesma semente.

Como rodar (na raiz do repositório):
    python scripts/gerar-casos-ampliados.py            # grava data/casos/casos-ampliados.csv
    python scripts/gerar-casos-ampliados.py --conferir # só confere a rubrica na reserva

Idempotente: a mesma semente gera o mesmo arquivo, byte a byte.
"""

from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[1]
RESERVA = RAIZ / "data" / "casos" / "casos-de-reserva.csv"
SAIDA = RAIZ / "data" / "casos" / "casos-ampliados.csv"

SEMENTE = 20261107
INICIO_ABRIL = date(2026, 4, 1)
ORDENS_POR_DIA = 2
DIAS_UTEIS = 15  # 15 dias úteis x 2 ordens = 30 casos novos

COLUNAS = ["id_caso", "data", "tipo_maquina", "idade_meses", "temperatura_c",
           "vibracao_mm_s", "horas_desde_manutencao", "acao_correta", "falhou_depois"]

# --------------------------------------------------------------------------
# Rubrica de rotulagem — o critério do ROTULADOR (não do agente)
# --------------------------------------------------------------------------
TEMP_PARAR = 78.0          # °C — a partir daqui, parar (norma interna)
VIB_PARAR = 7.5            # mm/s — a partir daqui, parar
VIB_FAIXA_LIMIAR = 7.0     # (7.0, 7.5): leitura marginal — inspecionar, a menos que falhou
DEGRAD_VIB = 5.5           # vibração e temperatura altas juntas = degradação
DEGRAD_TEMP = 72.0
JANELA_DIAS = 7            # "falha recente da MESMA máquina"


def rotular(caso: dict, falhas_da_maquina: list[date]) -> str:
    """Decisão correta, dada a leitura, a identidade da máquina e o desfecho.

    Ordem das regras (a primeira que casar decide):
      1. temperatura >= 78 ou vibração >= 7,5            -> parar
      2. vibração na faixa (7,0; 7,5): falhou -> parar; não falhou -> inspecionar
      3. vibração >= 5,5 e temperatura >= 72 (degradação) -> inspecionar
      4. a MESMA máquina falhou nos últimos 7 dias        -> inspecionar
      5. falhou depois com leitura boa (intermitente)     -> inspecionar
      6. senão                                            -> seguir operando
    """
    temp = float(caso["temperatura_c"])
    vib = float(caso["vibracao_mm_s"])
    falhou = int(caso["falhou_depois"]) == 1
    dia = date.fromisoformat(caso["data"])
    if temp >= TEMP_PARAR or vib >= VIB_PARAR:
        return "parar_para_manutencao"
    if vib > VIB_FAIXA_LIMIAR:
        return "parar_para_manutencao" if falhou else "inspecionar_antes_de_operar"
    if vib >= DEGRAD_VIB and temp >= DEGRAD_TEMP:
        return "inspecionar_antes_de_operar"
    if any(0 <= (dia - d).days <= JANELA_DIAS for d in falhas_da_maquina):
        return "inspecionar_antes_de_operar"
    if falhou:
        return "inspecionar_antes_de_operar"
    return "seguir_operando"


def conferir_rubrica_na_reserva() -> None:
    """A rubrica tem de reproduzir os 30 rótulos da coordenação; senão, aborta.

    Na reserva não há identidade de máquina: usa-se (tipo, idade) como
    identidade, que é o que o rotulador da coordenação tinha.
    """
    with RESERVA.open(encoding="utf-8-sig", newline="") as arq:
        casos = sorted(csv.DictReader(arq), key=lambda r: r["data"])
    falhas: dict[tuple[str, str], list[date]] = {}
    divergencias: list[str] = []
    for caso in casos:
        maquina = (caso["tipo_maquina"], caso["idade_meses"])
        rotulo = rotular(caso, falhas.get(maquina, []))
        if rotulo != caso["acao_correta"]:
            divergencias.append(
                f"{caso['id_caso']}: rubrica={rotulo} reserva={caso['acao_correta']}")
        if int(caso["falhou_depois"]) == 1:
            falhas.setdefault(maquina, []).append(date.fromisoformat(caso["data"]))
    if divergencias:
        raise SystemExit("❌ a rubrica NÃO reproduz a reserva:\n  " + "\n  ".join(divergencias))
    print(f"✅ rubrica reproduz os {len(casos)} rótulos da reserva")


# --------------------------------------------------------------------------
# A frota de abril (identidade oculta) e os cenários
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Maquina:
    codigo: str               # oculto: não vai para o CSV
    tipo: str
    idade_meses: int
    horas_iniciais: float
    sem_historico: bool       # transferida de outra planta: CMMS sem data da última manutenção


FROTA: tuple[Maquina, ...] = (
    Maquina("TOR-01", "TORNO", 73, 150.0, False),
    Maquina("TOR-02", "TORNO", 65, 40.0, False),   # o torno intermitente de março, reparado
    Maquina("TOR-03", "TORNO", 31, 95.0, False),
    Maquina("PRE-01", "PRENSA", 49, 80.0, False),
    Maquina("PRE-02", "PRENSA", 217, 60.0, False),
    Maquina("PRE-03", "PRENSA", 12, 30.0, True),    # transferida
    Maquina("COM-01", "COMPRESSOR", 25, 45.0, False),
    Maquina("COM-02", "COMPRESSOR", 4, 20.0, False),
    Maquina("COM-03", "COMPRESSOR", 96, 70.0, True),  # transferida
    Maquina("ROB-01", "ROBOT", 37, 110.0, False),
    Maquina("ROB-02", "ROBOT", 45, 140.0, False),
    Maquina("ROB-03", "ROBOT", 8, 25.0, False),
)

# média e desvio da leitura "normal" por família, calibrados na reserva
NORMAL = {
    "TORNO": (61.5, 1.5, 3.1, 0.35),
    "PRENSA": (63.5, 2.0, 3.8, 0.40),
    "COMPRESSOR": (65.5, 1.0, 4.2, 0.30),
    "ROBOT": (59.5, 1.5, 2.4, 0.35),
}

# cenário: (quantidade nos 30 novos, probabilidade de falhar depois)
# As quantidades espelham a reserva: lá há 15 leituras normais, 3 limítrofes,
# 4 de temperatura alta, 3 de vibração alta, 2 na faixa de limiar, 2 de
# degradação e 3 intermitentes (C07–C09).
CENARIOS = {
    "normal": (13, 0.02),
    "limitrofe": (3, 0.05),        # 75–77,9 °C ou 6,0–6,9 mm/s (C05, C06, C17)
    "temp_alta": (3, 0.85),
    "vib_alta": (3, 0.85),
    "faixa_limiar": (3, 0.20),     # 7,0–7,5 mm/s (C11, C22)
    "degradacao": (2, 0.70),       # temp e vib altas juntas (C18, C19)
    "intermitente": (3, 1.00),     # leitura boa, falha depois (C07, C08)
}


def dias_uteis(inicio: date, n: int) -> list[date]:
    dias: list[date] = []
    d = inicio
    while len(dias) < n:
        if d.weekday() < 5:
            dias.append(d)
        d += timedelta(days=1)
    return dias


def leitura(rng: np.random.Generator, tipo: str, cenario: str) -> tuple[float, float]:
    mt, st, mv, sv = NORMAL[tipo]
    temp = float(rng.normal(mt, st))
    vib = float(max(0.8, rng.normal(mv, sv)))
    if cenario == "limitrofe":
        if rng.random() < 0.5:
            temp = float(rng.uniform(75.0, 77.9))
        else:
            vib = float(rng.uniform(6.0, 6.9))
    elif cenario == "temp_alta":
        temp = float(rng.uniform(78.5, 84.0))
    elif cenario == "vib_alta":
        vib = float(rng.uniform(7.6, 9.0))
    elif cenario == "faixa_limiar":
        vib = float(rng.uniform(7.05, 7.45))
    elif cenario == "degradacao":
        temp = float(rng.uniform(72.0, 75.0))
        vib = float(rng.uniform(5.5, 6.4))
    return round(temp, 1), round(vib, 1)


def gerar() -> list[dict]:
    rng = np.random.default_rng(SEMENTE)
    sequencia = [nome for nome, (qtd, _) in CENARIOS.items() for _ in range(qtd)]
    if len(sequencia) != ORDENS_POR_DIA * DIAS_UTEIS:
        raise SystemExit(f"❌ estratos somam {len(sequencia)}, "
                         f"esperado {ORDENS_POR_DIA * DIAS_UTEIS}")
    rng.shuffle(sequencia)
    horas = {m.codigo: m.horas_iniciais for m in FROTA}
    falhas: dict[str, list[date]] = {}
    casos: list[dict] = []
    numero = 31
    for dia in dias_uteis(INICIO_ABRIL, DIAS_UTEIS):
        indices = rng.choice(len(FROTA), size=ORDENS_POR_DIA, replace=False)
        for i in sorted(int(x) for x in indices):
            maquina = FROTA[i]
            cenario = sequencia[numero - 31]
            temp, vib = leitura(rng, maquina.tipo, cenario)
            falhou = int(rng.random() < CENARIOS[cenario][1])
            horas[maquina.codigo] += float(rng.uniform(8.0, 24.0))
            caso = {
                "id_caso": f"C{numero:02d}",
                "data": dia.isoformat(),
                "tipo_maquina": maquina.tipo,
                "idade_meses": maquina.idade_meses,
                "temperatura_c": temp,
                "vibracao_mm_s": vib,
                "horas_desde_manutencao": "" if maquina.sem_historico
                else round(horas[maquina.codigo], 1),
                "falhou_depois": falhou,
            }
            caso["acao_correta"] = rotular(caso, falhas.get(maquina.codigo, []))
            if falhou:
                falhas.setdefault(maquina.codigo, []).append(dia)
            if caso["acao_correta"] == "parar_para_manutencao":
                horas[maquina.codigo] = 0.0  # manutenção zera o contador
            casos.append(caso)
            numero += 1
    return casos


def main() -> int:
    analisador = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    analisador.add_argument("--conferir", action="store_true",
                            help="só confere a rubrica contra a reserva")
    args = analisador.parse_args()

    conferir_rubrica_na_reserva()
    if args.conferir:
        return 0

    with RESERVA.open(encoding="utf-8-sig", newline="") as arq:
        reserva = list(csv.DictReader(arq))
    novos = gerar()
    with SAIDA.open("w", encoding="utf-8", newline="") as arq:
        escritor = csv.DictWriter(arq, fieldnames=COLUNAS, lineterminator="\n")
        escritor.writeheader()
        for caso in reserva + novos:
            escritor.writerow({c: caso[c] for c in COLUNAS})
    total = len(reserva) + len(novos)
    print(f"✅ {SAIDA.relative_to(RAIZ)}: {total} casos ({len(reserva)} da reserva + "
          f"{len(novos)} novos, semente {SEMENTE})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
