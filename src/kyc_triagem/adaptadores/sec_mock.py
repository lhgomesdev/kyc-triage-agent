from __future__ import annotations

import json
from pathlib import Path

from ..dominio.modelos import Permissibilidade


class SecMock:
    def __init__(self, registros: dict[str, dict]):
        self._registros = registros

    @classmethod
    def de_json(cls, caminho: Path) -> "SecMock":
        return cls(json.loads(Path(caminho).read_text(encoding="utf-8")))

    def consultar(self, identificador: str) -> Permissibilidade:
        r = self._registros.get(identificador)
        if r is None:
            return Permissibilidade("NAO_CONSULTADA")
        return Permissibilidade(str(r.get("status", "")), tuple(x["codigo"] for x in r.get("restricoes", [])))
