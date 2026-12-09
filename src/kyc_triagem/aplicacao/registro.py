from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from ..dominio.modelos import Resultado

STATUS_INICIAL = "AGUARDANDO_DECISAO_HUMANA"


@dataclass(frozen=True)
class Encaminhamento:
    caso_id: str
    nivel: str
    destinatario: str
    destinatario_nome: str
    motivo: str
    bloqueio_inicio: bool
    requer_revisao_humana: bool
    instante: str
    status: str = STATUS_INICIAL


def motivo_do_encaminhamento(r: Resultado) -> str:
    partes = [f"{r.nivel.value}: " + ("; ".join(o.descricao for o in r.fundamentos)
                                       or "nenhum achado relevante; evidências íntegras")]
    for rotulo, itens in (("ressalvas", r.ressalvas), ("pendências", r.pendencias),
                          ("revisão humana", r.revisoes_humanas)):
        if itens:
            partes.append(f"{rotulo}: " + "; ".join(o.descricao for o in itens))
    return " | ".join(partes)


class RegistroEncaminhamentos:
    def __init__(self, caminho: Path | None = None):
        self._caminho = Path(caminho) if caminho else None
        self._itens: list[Encaminhamento] = []
        if self._caminho:
            self._caminho.parent.mkdir(parents=True, exist_ok=True)

    def registrar(self, e: Encaminhamento) -> Encaminhamento:
        self._itens.append(e)
        if self._caminho:
            with self._caminho.open("a", encoding="utf-8") as f:
                f.write(json.dumps(asdict(e), ensure_ascii=False) + "\n")
        return e

    def todos(self) -> list[Encaminhamento]:
        return list(self._itens)
