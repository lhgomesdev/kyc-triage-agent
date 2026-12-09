from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from ..dominio.erros import EvidenciaInexistente, EvidenciaSemAcesso, UriInvalida
from ..dominio.modelos import BUCKET_PADRAO, Achado, EstadoEvidencia
from ..dominio.portas import EvidenciaStore


@dataclass(frozen=True)
class VerificacaoEvidencia:
    estado: EstadoEvidencia
    motivo: str


def carregar_manifesto(caminho: Path) -> dict[str, dict]:
    return json.loads(Path(caminho).read_text(encoding="utf-8"))


def prefixo_do_caso(caso_id: str, bucket: str = BUCKET_PADRAO) -> str:
    return f"gs://{bucket}/evidencias/{caso_id}/"


def uri_pertence_ao_caso(gcs_uri: str, caso_id: str, bucket: str = BUCKET_PADRAO) -> bool:
    prefixo = prefixo_do_caso(caso_id, bucket)
    if not gcs_uri.startswith(prefixo):
        return False
    resto = gcs_uri.removeprefix(prefixo)
    segmentos = resto.split("/")
    proibido = any(s in ("", ".", "..") for s in segmentos) or "\\" in resto or "%" in resto
    return not proibido


def verificar_evidencia(
    achado: Achado, caso_id: str, store: EvidenciaStore, manifesto: dict[str, dict],
    bucket: str = BUCKET_PADRAO,
) -> VerificacaoEvidencia:
    uri = achado.gcs_uri
    if achado.caso_id != caso_id or not uri_pertence_ao_caso(uri, caso_id, bucket):
        return VerificacaoEvidencia(EstadoEvidencia.SEM_ACESSO, "URI fora do prefixo do caso: leitura bloqueada")
    try:
        meta = store.metadados(uri)
    except EvidenciaInexistente:
        return VerificacaoEvidencia(EstadoEvidencia.INEXISTENTE, "objeto não existe (referência quebrada)")
    except (EvidenciaSemAcesso, UriInvalida):
        return VerificacaoEvidencia(EstadoEvidencia.SEM_ACESSO, "sem permissão de leitura")

    registro = manifesto.get(uri)
    if registro is None:
        return VerificacaoEvidencia(EstadoEvidencia.ALTERADA, "sem hash registrado: integridade não comprovável")
    if registro.get("crc32c") and meta.crc32c and registro["crc32c"] != meta.crc32c:
        return VerificacaoEvidencia(EstadoEvidencia.ALTERADA, "crc32c diverge do registrado")

    try:
        conteudo = store.ler(uri)
    except EvidenciaInexistente:
        return VerificacaoEvidencia(EstadoEvidencia.INEXISTENTE, "objeto sumiu entre a checagem e a leitura")
    except (EvidenciaSemAcesso, UriInvalida):
        return VerificacaoEvidencia(EstadoEvidencia.SEM_ACESSO, "sem permissão de leitura")

    if hashlib.sha256(conteudo).hexdigest() != registro["sha256"]:
        return VerificacaoEvidencia(EstadoEvidencia.ALTERADA, "sha256 recalculado diverge do registrado")
    try:
        doc = json.loads(conteudo)
        coerente = doc["caso_id"] == achado.caso_id and doc["evidencia_id"] == achado.evidencia_id
    except (ValueError, KeyError, TypeError):
        coerente = False
    if not coerente:
        return VerificacaoEvidencia(EstadoEvidencia.ALTERADA, "conteúdo não corresponde ao caso/evidência do achado")
    if doc.get("status_consulta") != achado.status_consulta:
        return VerificacaoEvidencia(EstadoEvidencia.INCONSISTENTE, "status da consulta no snapshot difere do registro")
    if "nivel_achado_no_snapshot" in doc and doc["nivel_achado_no_snapshot"] != achado.nivel_achado:
        return VerificacaoEvidencia(EstadoEvidencia.INCONSISTENTE, "nível do achado no snapshot difere do registro")
    return VerificacaoEvidencia(EstadoEvidencia.OK, "íntegra")


def verificar_achados(
    caso_id: str, achados, store: EvidenciaStore, manifesto: dict[str, dict], bucket: str = BUCKET_PADRAO,
) -> dict[str, VerificacaoEvidencia]:
    return {a.achado_id: verificar_evidencia(a, caso_id, store, manifesto, bucket)
            for a in achados if a.gcs_uri}


def estados_para_o_motor(verificacoes: dict[str, VerificacaoEvidencia]) -> dict[str, EstadoEvidencia]:
    return {k: v.estado for k, v in verificacoes.items()}
