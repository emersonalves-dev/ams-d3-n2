"""Variante B do AMS — a segunda política comparada na AO1 da D3.

O que muda em relação à linha de base (variante A, `ams.baseline`)
-----------------------------------------------------------------
Duas mudanças de COMPORTAMENTO, ambas tiradas do diagnóstico de erro da D2
(`analise-AMS.md`, "o agente erra onde falta informação"), e nenhuma de
parâmetro cosmético:

1. **Passo de verificação antes de parar.** Na A, uma única leitura acima de
   7,0 mm/s manda parar. Na B, a faixa (7,0; 7,5) é tratada como leitura
   marginal: a decisão vira "inspecionar antes de operar" (o técnico confirma
   a leitura) e só a partir de 7,5 mm/s a parada é direta. Endereça os
   atípicos de limiar C11 e C22.
2. **Memória por máquina, além da memória por família.** A A só guarda falhas
   por família (`tipo_maquina`) e exige 2 na janela. A B guarda também por
   MÁQUINA — identificada pelo par observável (tipo, idade em meses), já que
   o registro não traz o código do ativo — e basta 1 falha recente da mesma
   máquina para inspecionar. Endereça a falha intermitente repetida (C08).
   A regra da família continua (é ela que pega C18/C19).

O que NÃO muda: o limiar de temperatura, a janela de 7 dias, a ordem
cronológica e a forma de registrar o desfecho — para que a diferença medida
seja atribuível às duas mudanças acima.

⚠️ Limitação declarada: (tipo, idade) é um proxy de identidade. Duas máquinas
do mesmo tipo e mesma idade colidem; uma máquina que vira o mês muda de
identidade. Em PRD, o campo certo é o código do equipamento (no SAP PM,
EQUNR na ordem).
"""

from __future__ import annotations

from datetime import date as _date

from ams.baseline import (
    FALHAS_PARA_INSPECAO,
    JANELA_DIAS,
    LIMITE_TEMPERATURA,
    LIMITE_VIBRACAO,
    EstadoDaFrota,
)

LIMITE_VIBRACAO_PARADA_DIRETA = 7.5   # mm/s — a partir daqui, para sem verificação
FALHAS_DA_MAQUINA_PARA_INSPECAO = 1   # uma falha recente da MESMA máquina basta


def identidade_da_maquina(registro: dict) -> tuple[str, int]:
    """Proxy observável da máquina: (família, idade em meses)."""
    return (str(registro["tipo_maquina"]), int(registro["idade_meses"]))


class EstadoPorMaquina(EstadoDaFrota):
    """Estado da A (falhas por família) + falhas por máquina, na mesma janela."""

    def __init__(self, janela_dias: int = JANELA_DIAS) -> None:
        super().__init__(janela_dias)
        self._falhas_maquina: list[tuple[tuple[str, int], _date]] = []

    def falhas_recentes_da_maquina(self, maquina: tuple[str, int]) -> int:
        if self._ultima_data is None:
            return 0
        limite = self._ultima_data.toordinal() - self._janela
        return sum(1 for vista, dia in self._falhas_maquina
                   if vista == maquina and dia.toordinal() >= limite)

    def registrar_desfecho(self, registro: dict) -> None:
        super().registrar_desfecho(registro)
        if int(registro.get("falhou_depois", 0)) == 1:
            self._falhas_maquina.append(
                (identidade_da_maquina(registro), _date.fromisoformat(registro["data"])))


def decidir(registro: dict, estado: EstadoPorMaquina) -> str:
    """Uma rodada da variante B. A primeira regra que casar decide."""
    vibracao = float(registro["vibracao_mm_s"])
    temperatura = float(registro["temperatura_c"])
    if vibracao >= LIMITE_VIBRACAO_PARADA_DIRETA or temperatura > LIMITE_TEMPERATURA:
        return "parar_para_manutencao"
    if vibracao > LIMITE_VIBRACAO:
        return "inspecionar_antes_de_operar"          # passo de verificação
    if estado.falhas_recentes_da_maquina(identidade_da_maquina(registro)) \
            >= FALHAS_DA_MAQUINA_PARA_INSPECAO:
        return "inspecionar_antes_de_operar"          # memória por máquina
    if estado.falhas_recentes(registro["tipo_maquina"]) >= FALHAS_PARA_INSPECAO:
        return "inspecionar_antes_de_operar"          # memória por família (igual à A)
    return "seguir_operando"
