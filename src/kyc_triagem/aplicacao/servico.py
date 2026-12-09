from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter

from ..dominio.portas import EvidenciaStore
from .integridade import VerificacaoEvidencia, estados_para_o_motor, verificar_achados
from ..dominio.modelos import BUCKET_PADRAO, Achado, Oportunidade, Resultado
from ..dominio.parecer import ParecerEstruturado, ParecerFinal, finalizar_parecer, montar_parecer
from ..adaptadores.sec_mock import SecMock
from ..dominio.politica import classificar
from ..dominio.portas import Redator
from ..dominio.portas import DadosRepo
from .registro import Encaminhamento, RegistroEncaminhamentos, motivo_do_encaminhamento


def agora_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class Avaliacao:
    oportunidade: Oportunidade
    achados: tuple[Achado, ...]
    verificacoes: dict[str, VerificacaoEvidencia]
    resultado: Resultado


@dataclass(frozen=True)
class Triagem:
    avaliacao: Avaliacao
    parecer: ParecerEstruturado
    final: ParecerFinal
    encaminhamento: Encaminhamento
    duracao_ms: float


class ServicoTriagem:
    def __init__(
        self, repo: DadosRepo, store: EvidenciaStore, manifesto: dict[str, dict],
        registro: RegistroEncaminhamentos, redator: Redator, fallback: Redator,
        agora: Callable[[], str] = agora_utc, bucket: str = BUCKET_PADRAO, sec: SecMock | None = None,
    ):
        self.repo, self.store, self.manifesto, self.registro = repo, store, manifesto, registro
        self.redator, self.fallback, self.agora, self.bucket = redator, fallback, agora, bucket
        self.sec = sec

    def avaliar(self, caso_id: str) -> Avaliacao:
        oportunidade = self.repo.get_oportunidade(caso_id)
        achados = self.repo.get_achados(caso_id)
        verificacoes = verificar_achados(caso_id, achados, self.store, self.manifesto, self.bucket)
        estados = estados_para_o_motor(verificacoes)
        permissibilidade = self.sec.consultar(oportunidade.cnpj) if self.sec else None
        return Avaliacao(oportunidade, achados, verificacoes, classificar(oportunidade, achados, estados, permissibilidade))

    def emitir_parecer(self, caso_id: str) -> tuple[Avaliacao, ParecerEstruturado, ParecerFinal]:
        av = self.avaliar(caso_id)
        estruturado = montar_parecer(av.oportunidade, av.resultado, av.achados, self.agora())
        return av, estruturado, finalizar_parecer(estruturado, self.redator, self.fallback)

    def registrar_encaminhamento(self, caso_id: str) -> Encaminhamento:
        r = self.avaliar(caso_id)
        return self._registrar(r.oportunidade, r.resultado)

    def triar(self, caso_id: str) -> Triagem:
        inicio = perf_counter()
        av, estruturado, final = self.emitir_parecer(caso_id)
        enc = self._registrar(av.oportunidade, av.resultado)
        return Triagem(av, estruturado, final, enc, (perf_counter() - inicio) * 1000)

    def _registrar(self, op: Oportunidade, r: Resultado) -> Encaminhamento:
        nomes = {"GERENTE": op.gerente, "SOCIO": op.socio, "COMITE": "Comitê de Aceitação"}
        return self.registro.registrar(Encaminhamento(
            caso_id=r.caso_id, nivel=r.nivel.value, destinatario=r.destinatario.value,
            destinatario_nome=nomes[r.destinatario.value], motivo=motivo_do_encaminhamento(r),
            bloqueio_inicio=r.bloqueio_inicio, requer_revisao_humana=r.requer_revisao_humana,
            instante=self.agora(),
        ))
