import hashlib
import os
import sys

import pytest

from tests.construtores import achado
from tests.helpers import DATA, repo_e_store
from kyc_triagem.dominio.erros import EvidenciaInexistente, EvidenciaSemAcesso, UriInvalida
from kyc_triagem.dominio.portas import EvidenciaStore, MetadadosObjeto
from kyc_triagem.aplicacao.integridade import (
    carregar_manifesto, uri_pertence_ao_caso, verificar_evidencia,
)
from kyc_triagem.adaptadores.evidencias import LocalEvidenciaStore
from kyc_triagem.dominio.modelos import EstadoEvidencia

B = "gs://kyc-triagem-demo/evidencias"
MANIFESTO = carregar_manifesto(DATA / "manifesto_evidencias.json")


def _ach(caso="CL-001", arq="a-sancoes.json", **kw):
    return achado("SANCOES", caso_id=caso, achado_id="A-X", evidencia_id=kw.pop("evidencia_id", "EV-A-SAN"),
                  gcs_uri=kw.pop("gcs_uri", f"{B}/{caso}/{arq}"), **kw)


@pytest.fixture
def store():
    return LocalEvidenciaStore(DATA / "gcs_local")


# --- Store local: mapeamento seguro ---

def test_store_le_e_mede(store):
    uri = f"{B}/CL-001/a-sancoes.json"
    assert store.metadados(uri).tamanho == len(store.ler(uri)) > 0


@pytest.mark.parametrize("uri", [
    "gs://outro-bucket/evidencias/CL-001/a-sancoes.json",
    "file:///etc/passwd",
    f"{B}/../../../../etc/passwd",
    "../../etc/passwd", "",
])
def test_store_recusa_uri_fora_da_raiz_ou_do_bucket(store, uri):
    with pytest.raises(UriInvalida):
        store.ler(uri)
    with pytest.raises(UriInvalida):
        store.metadados(uri)


def test_store_inexistente(store):
    with pytest.raises(EvidenciaInexistente):
        store.metadados(f"{B}/CL-007/g-sancoes-ausente.json")


@pytest.mark.skipif(sys.platform == "win32" or os.geteuid() == 0, reason="chmod 0 só bloqueia leitura em POSIX sem ser root")
def test_store_sem_acesso(tmp_path):
    (tmp_path / "evidencias/CL-001").mkdir(parents=True)
    arq = tmp_path / "evidencias/CL-001/san.json"
    arq.write_text("{}")
    arq.chmod(0)
    with pytest.raises(EvidenciaSemAcesso):
        LocalEvidenciaStore(tmp_path).ler(f"{B}/CL-001/san.json")


# --- Prefixo por caso ---

def test_prefixo_do_caso():
    assert uri_pertence_ao_caso(f"{B}/CL-001/san.json", "CL-001")
    for uri in [f"{B}/CL-002/san.json", f"{B}/CL-001/../CL-002/san.json", f"{B}/CL-001/%2e%2e/CL-002/san.json",
                f"{B}/CL-0011/san.json", f"{B}/CL-001//san.json", f"{B}/CL-001/", f"{B}/CL-001\\..\\x",
                "gs://outro/evidencias/CL-001/san.json", f"{B}/CL-001"]:
        assert not uri_pertence_ao_caso(uri, "CL-001"), uri


def test_agente_nao_abre_evidencia_de_outro_caso(store):
    v = verificar_evidencia(_ach(gcs_uri=f"{B}/CL-002/b-sancoes.json"), "CL-001", store, MANIFESTO)
    assert v.estado is EstadoEvidencia.SEM_ACESSO and "prefixo" in v.motivo


def test_traversal_dentro_do_bucket_e_bloqueado(store):
    v = verificar_evidencia(_ach(gcs_uri=f"{B}/CL-001/../CL-002/b-sancoes.json"), "CL-001", store, MANIFESTO)
    assert v.estado is EstadoEvidencia.SEM_ACESSO


def test_achado_de_caso_diferente_do_atual_e_bloqueado(store):
    v = verificar_evidencia(_ach(caso="CL-002", gcs_uri=f"{B}/CL-002/b-sancoes.json"), "CL-001", store, MANIFESTO)
    assert v.estado is EstadoEvidencia.SEM_ACESSO


# --- Estados de integridade ---

def test_ok(store):
    assert verificar_evidencia(_ach(), "CL-001", store, MANIFESTO).estado is EstadoEvidencia.OK


def test_inexistente(store):
    v = verificar_evidencia(_ach(gcs_uri=f"{B}/CL-001/nao-existe.json"), "CL-001", store, MANIFESTO)
    assert v.estado is EstadoEvidencia.INEXISTENTE


def test_alterada_por_hash(tmp_path):
    original = (DATA / "gcs_local/evidencias/CL-001/a-sancoes.json").read_bytes()
    destino = tmp_path / "evidencias/CL-001"
    destino.mkdir(parents=True)
    (destino / "a-sancoes.json").write_bytes(original.replace(b"Nenhuma", b"Alguma"))
    manifesto = {f"{B}/CL-001/a-sancoes.json": {"sha256": hashlib.sha256(original).hexdigest()}}
    v = verificar_evidencia(_ach(), "CL-001", LocalEvidenciaStore(tmp_path), manifesto)
    assert v.estado is EstadoEvidencia.ALTERADA and "sha256" in v.motivo


def test_snapshot_que_contradiz_o_registro_e_inconsistente(store):
    repo, _ = repo_e_store()
    l_pro = next(a for a in repo.get_achados("CL-012") if a.achado_id == "L-PRO")
    v = verificar_evidencia(l_pro, "CL-012", store, MANIFESTO)
    assert v.estado is EstadoEvidencia.INCONSISTENTE and "nível" in v.motivo


def test_status_da_consulta_divergente_do_snapshot_e_inconsistente(store):
    v = verificar_evidencia(_ach(status_consulta="INDISPONIVEL"), "CL-001", store, MANIFESTO)
    assert v.estado is EstadoEvidencia.INCONSISTENTE and "status" in v.motivo


def test_sem_hash_registrado_nao_e_ok(store):
    v = verificar_evidencia(_ach(), "CL-001", store, {})
    assert v.estado is EstadoEvidencia.ALTERADA and "sem hash" in v.motivo


def test_conteudo_de_outro_caso_mesmo_com_hash_valido(tmp_path):
    destino = tmp_path / "evidencias/CL-001"
    destino.mkdir(parents=True)
    conteudo = (DATA / "gcs_local/evidencias/CL-002/b-sancoes.json").read_bytes()
    (destino / "a-sancoes.json").write_bytes(conteudo)
    uri = f"{B}/CL-001/a-sancoes.json"
    manifesto = {uri: {"sha256": hashlib.sha256(conteudo).hexdigest()}}
    v = verificar_evidencia(_ach(), "CL-001", LocalEvidenciaStore(tmp_path), manifesto)
    assert v.estado is EstadoEvidencia.ALTERADA and "caso/evidência" in v.motivo


def test_json_invalido_nao_e_ok(tmp_path):
    (tmp_path / "evidencias/CL-001").mkdir(parents=True)
    (tmp_path / "evidencias/CL-001/a-sancoes.json").write_bytes(b"nao e json")
    manifesto = {f"{B}/CL-001/a-sancoes.json": {"sha256": hashlib.sha256(b"nao e json").hexdigest()}}
    v = verificar_evidencia(_ach(), "CL-001", LocalEvidenciaStore(tmp_path), manifesto)
    assert v.estado is EstadoEvidencia.ALTERADA


class _StoreGcsFalso(EvidenciaStore):
    def __init__(self, base, crc):
        self._base, self._crc = base, crc

    def metadados(self, uri):
        return MetadadosObjeto(self._base.metadados(uri).tamanho, crc32c=self._crc, generation="1")

    def ler(self, uri):
        return self._base.ler(uri)


def test_crc32c_divergente_e_alterada(store):
    manifesto = {k: dict(v, crc32c="AAAA") for k, v in MANIFESTO.items()}
    v = verificar_evidencia(_ach(), "CL-001", _StoreGcsFalso(store, "BBBB"), manifesto)
    assert v.estado is EstadoEvidencia.ALTERADA and "crc32c" in v.motivo
    assert verificar_evidencia(_ach(), "CL-001", _StoreGcsFalso(store, "AAAA"), manifesto).estado is EstadoEvidencia.OK
