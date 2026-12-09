import re

from .erros import CasoInvalido

_CASO_ID = re.compile(r"CL-[0-9]{3}")


def validar_caso_id(caso_id: object) -> str:
    if not isinstance(caso_id, str) or not _CASO_ID.fullmatch(caso_id):
        raise CasoInvalido("caso_id deve seguir o formato CL-NNN (ex.: CL-001)")
    return caso_id
