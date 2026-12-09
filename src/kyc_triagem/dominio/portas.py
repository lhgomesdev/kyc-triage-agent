from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from .erros import CasoNaoEncontrado
from .modelos import Achado, Oportunidade
from .parecer import ParecerEstruturado
from .validacao import validar_caso_id


class DadosRepo(ABC):
    def get_oportunidade(self, caso_id: str) -> Oportunidade:
        caso_id = validar_caso_id(caso_id)
        oportunidade = self._buscar_oportunidade(caso_id)
        if oportunidade is None:
            raise CasoNaoEncontrado(f"caso {caso_id} não existe em oportunidades")
        return oportunidade

    def get_achados(self, caso_id: str) -> tuple[Achado, ...]:
        caso_id = validar_caso_id(caso_id)
        self.get_oportunidade(caso_id)
        achados = tuple(self._buscar_achados(caso_id))
        for a in achados:
            if a.caso_id != caso_id:
                raise RuntimeError(f"achado {a.achado_id} de outro caso retornado para {caso_id}")
        return achados

    @abstractmethod
    def _buscar_oportunidade(self, caso_id: str) -> Oportunidade | None: ...

    @abstractmethod
    def _buscar_achados(self, caso_id: str) -> list[Achado]: ...


@dataclass(frozen=True)
class MetadadosObjeto:
    tamanho: int
    crc32c: str | None = None
    generation: str | None = None


class EvidenciaStore(ABC):
    @abstractmethod
    def metadados(self, gcs_uri: str) -> MetadadosObjeto: ...

    @abstractmethod
    def ler(self, gcs_uri: str) -> bytes: ...


class Redator(ABC):
    nome: str

    @abstractmethod
    def redigir(self, parecer: ParecerEstruturado) -> str: ...
