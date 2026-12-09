from __future__ import annotations

from pathlib import Path

from ..dominio.erros import EvidenciaInexistente, EvidenciaSemAcesso, UriInvalida
from ..dominio.modelos import BUCKET_PADRAO
from ..dominio.portas import EvidenciaStore, MetadadosObjeto


class LocalEvidenciaStore(EvidenciaStore):
    def __init__(self, raiz: Path, bucket: str = BUCKET_PADRAO):
        self._raiz = Path(raiz).resolve()
        self._prefixo = f"gs://{bucket}/"

    def _caminho(self, gcs_uri: str) -> Path:
        if not isinstance(gcs_uri, str) or not gcs_uri.startswith(self._prefixo):
            raise UriInvalida("URI fora do bucket configurado")
        caminho = (self._raiz / gcs_uri.removeprefix(self._prefixo)).resolve()
        if not caminho.is_relative_to(self._raiz):  # bloqueia ../ e links para fora
            raise UriInvalida("URI tenta sair da raiz do bucket")
        return caminho

    def metadados(self, gcs_uri: str) -> MetadadosObjeto:
        caminho = self._caminho(gcs_uri)
        try:
            return MetadadosObjeto(tamanho=caminho.stat().st_size)
        except FileNotFoundError as e:
            raise EvidenciaInexistente(gcs_uri) from e
        except PermissionError as e:
            raise EvidenciaSemAcesso(gcs_uri) from e

    def ler(self, gcs_uri: str) -> bytes:
        caminho = self._caminho(gcs_uri)
        try:
            return caminho.read_bytes()
        except FileNotFoundError as e:
            raise EvidenciaInexistente(gcs_uri) from e
        except PermissionError as e:
            raise EvidenciaSemAcesso(gcs_uri) from e


class GcsEvidenciaStore(EvidenciaStore):
    def __init__(self, bucket: str = BUCKET_PADRAO, cliente=None):
        if cliente is None:  # import tardio: testes e demo não exigem a lib
            from google.cloud import storage
            cliente = storage.Client()
        self._bucket_nome = bucket
        self._bucket = cliente.bucket(bucket)

    def _nome_objeto(self, gcs_uri: str) -> str:
        prefixo = f"gs://{self._bucket_nome}/"
        if not isinstance(gcs_uri, str) or not gcs_uri.startswith(prefixo):
            raise UriInvalida("URI fora do bucket configurado")
        return gcs_uri.removeprefix(prefixo)

    def _blob(self, gcs_uri: str):
        from google.api_core import exceptions as gexc
        try:
            blob = self._bucket.get_blob(self._nome_objeto(gcs_uri))
        except gexc.Forbidden as e:
            raise EvidenciaSemAcesso(gcs_uri) from e
        if blob is None:
            raise EvidenciaInexistente(gcs_uri)
        return blob

    def metadados(self, gcs_uri: str) -> MetadadosObjeto:
        blob = self._blob(gcs_uri)
        return MetadadosObjeto(tamanho=blob.size, crc32c=blob.crc32c, generation=str(blob.generation))

    def ler(self, gcs_uri: str) -> bytes:
        from google.api_core import exceptions as gexc
        blob = self._blob(gcs_uri)
        try:
            return blob.download_as_bytes()
        except gexc.Forbidden as e:
            raise EvidenciaSemAcesso(gcs_uri) from e
        except gexc.NotFound as e:
            raise EvidenciaInexistente(gcs_uri) from e
