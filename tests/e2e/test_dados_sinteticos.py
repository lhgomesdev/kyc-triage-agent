import json

import pytest

from tests.helpers import DATA, repo_e_store, resultado_do_caso
from kyc_triagem.aplicacao.integridade import carregar_manifesto, estados_para_o_motor, verificar_achados
from kyc_triagem.dominio.modelos import EstadoEvidencia

ESPERADOS = {c["caso_id"]: c for c in json.loads((DATA / "esperados/casos_esperados.json").read_text(encoding="utf-8"))}
DESTINO = {"LEVE": "GERENTE", "MODERADO": "SOCIO", "ALTO": "COMITE", "PENDENTE": "GERENTE", "BLOQUEADO": "GERENTE"}


def test_esperados_cobrem_os_doze_casos():
    assert sorted(ESPERADOS) == [f"CL-{i:03d}" for i in range(1, 13)]


@pytest.mark.parametrize("caso_id", sorted(ESPERADOS))
def test_resultado_bate_com_o_esperado(caso_id):
    r = resultado_do_caso(caso_id)
    esperado = ESPERADOS[caso_id]["resultado_esperado"]
    assert r.nivel.value == esperado
    assert r.destinatario.value == DESTINO[esperado]
    assert r.bloqueio_inicio == (esperado in ("ALTO", "BLOQUEADO"))


def test_v002_moderado_apesar_da_cobertura_incompleta():
    r = resultado_do_caso("CL-002")
    assert {f.codigo for f in r.fundamentos} == {"SETOR_SENSIVEL", "ACHADO_MODERADO"}
    assert {p.tipo_fonte for p in r.pendencias} == {"PEP", "PROCESSOS"}


def test_v003_alto_por_sancao_com_restricao_de_independencia_como_ressalva():
    r = resultado_do_caso("CL-003")
    assert [f.evidencia_id for f in r.fundamentos] == ["EV-C-SAN"]
    assert [x.codigo for x in r.ressalvas] == ["SEC_RESTRICAO_IND-01"]


def test_v005_homonimo_e_pendencia_com_revisao_humana():
    r = resultado_do_caso("CL-005")
    assert r.requer_revisao_humana and r.revisoes_humanas[0].tipo_fonte == "PEP"
    assert not r.fundamentos and not r.pendencias


def test_v006_bloqueado_pelo_sec_antes_da_triagem():
    r = resultado_do_caso("CL-006")
    assert {f.codigo for f in r.fundamentos} == {"SEC_VEDADO", "PERMISSIBILIDADE_VEDADA"}


def test_v010_alto_por_achado_e_por_beneficiario_final():
    r = resultado_do_caso("CL-010")
    assert {f.codigo for f in r.fundamentos} == {"ACHADO_ALTO", "BENEFICIARIO_FINAL_NAO_IDENTIFICADO"}


def test_v011_moderado_com_midia_complementar():
    r = resultado_do_caso("CL-011")
    assert {f.tipo_fonte for f in r.fundamentos} == {"CADASTRO", "MIDIA", ""}
    assert not r.pendencias


def test_pendencias_dos_casos_de_excecao():
    assert sorted(p.codigo for p in resultado_do_caso("CL-004").pendencias) == [
        "CONSULTA_AUSENTE", "CONSULTA_AUSENTE", "CONSULTA_NAO_CONCLUIDA"]
    assert [p.codigo for p in resultado_do_caso("CL-007").pendencias] == ["EVIDENCIA_INEXISTENTE"]
    assert [p.codigo for p in resultado_do_caso("CL-008").pendencias] == ["CONSULTA_NAO_CONCLUIDA"]
    assert sorted(p.codigo for p in resultado_do_caso("CL-012").pendencias) == ["CADASTRO_NAO_ATIVO", "EVIDENCIA_INCONSISTENTE"]


def test_estados_de_evidencia_reais():
    repo, store = repo_e_store()
    manifesto = carregar_manifesto(DATA / "manifesto_evidencias.json")

    def estados(caso):
        return estados_para_o_motor(verificar_achados(caso, repo.get_achados(caso), store, manifesto))

    assert set(estados("CL-001").values()) == {EstadoEvidencia.OK}
    assert estados("CL-007")["G-SAN"] is EstadoEvidencia.INEXISTENTE
    assert estados("CL-012")["L-PRO"] is EstadoEvidencia.INCONSISTENTE
    assert estados("CL-004")["D-SAN"] is EstadoEvidencia.OK
