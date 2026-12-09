from __future__ import annotations

import statistics
from collections import Counter
from dataclasses import dataclass

from .servico import Triagem
from ..dominio.politica import FONTES_REQUERIDAS


@dataclass(frozen=True)
class Metricas:
    total: int
    por_nivel: dict[str, int]
    pendencias_por_fonte: dict[str, int]
    taxa_pendencia_por_fonte: dict[str, float]
    divergencias_integridade: dict[str, int]
    pareceres_sem_evidencia: int
    rejeicoes_do_redator: int
    revisoes_humanas: int
    latencia_ms_mediana: float
    latencia_ms_max: float


def _fato_sem_evidencia(t: Triagem) -> bool:
    itens = t.parecer.fundamentos + t.parecer.ressalvas + t.parecer.revisoes_humanas
    return any(i.origem == "ACHADO" and not (i.evidencia_id and i.gcs_uri) for i in itens)


def coletar_metricas(triagens: list[Triagem]) -> Metricas:
    n = len(triagens)
    pend: Counter = Counter()
    diverg: Counter = Counter()
    for t in triagens:
        for o in t.avaliacao.resultado.pendencias:
            pend[o.tipo_fonte or "?"] += 1
        for v in t.avaliacao.verificacoes.values():
            if v.estado.value != "OK":
                diverg[v.estado.value] += 1
    lat = [t.duracao_ms for t in triagens] or [0.0]
    return Metricas(
        total=n,
        por_nivel=dict(Counter(t.avaliacao.resultado.nivel.value for t in triagens)),
        pendencias_por_fonte={f: pend.get(f, 0) for f in FONTES_REQUERIDAS},
        taxa_pendencia_por_fonte={f: (pend.get(f, 0) / n if n else 0.0) for f in FONTES_REQUERIDAS},
        divergencias_integridade=dict(diverg),
        pareceres_sem_evidencia=sum(_fato_sem_evidencia(t) for t in triagens),
        rejeicoes_do_redator=sum(bool(t.final.rejeicoes) for t in triagens),
        revisoes_humanas=sum(t.avaliacao.resultado.requer_revisao_humana for t in triagens),
        latencia_ms_mediana=statistics.median(lat),
        latencia_ms_max=max(lat),
    )


def formatar(m: Metricas) -> str:
    fontes = " · ".join(f"{f} {m.pendencias_por_fonte[f]} ({m.taxa_pendencia_por_fonte[f]:.0%})"
                        for f in FONTES_REQUERIDAS)
    niveis = " · ".join(f"{k} {v}" for k, v in sorted(m.por_nivel.items()))
    diverg = " · ".join(f"{k} {v}" for k, v in sorted(m.divergencias_integridade.items())) or "nenhuma"
    alerta = "" if m.pareceres_sem_evidencia == 0 else "  <<< VIOLAÇÃO: deve ser 0"
    return "\n".join([
        f"MÉTRICAS ({m.total} triagens)",
        f"  por nível: {niveis}",
        f"  pendências por fonte: {fontes}",
        f"  divergências de integridade: {diverg}",
        f"  pareceres com fato sem evidência: {m.pareceres_sem_evidencia}{alerta}",
        f"  rejeições do redator (fallback): {m.rejeicoes_do_redator} · casos com revisão humana: {m.revisoes_humanas}",
        f"  latência por triagem: mediana {m.latencia_ms_mediana:.1f} ms · máx {m.latencia_ms_max:.1f} ms",
    ])
