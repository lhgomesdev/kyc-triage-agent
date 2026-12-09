import inspect
import json

import pytest

from tests.helpers import DATA, SEC
from kyc_triagem.aplicacao.registro import RegistroEncaminhamentos
from kyc_triagem.aplicacao.servico import ServicoTriagem
from kyc_triagem.agente_adk.tools import criar_tools
from kyc_triagem.cli import main
from kyc_triagem.aplicacao.integridade import carregar_manifesto
from kyc_triagem.adaptadores.evidencias import LocalEvidenciaStore
from kyc_triagem.adaptadores.redator import RedatorTemplate
from kyc_triagem.adaptadores.dados import SQLiteDadosRepo

AGORA = "2026-10-07T12:00:00Z"


def criar_servico(registro=None):
    return ServicoTriagem(
        SQLiteDadosRepo.de_csv(DATA), LocalEvidenciaStore(DATA / "gcs_local"),
        carregar_manifesto(DATA / "manifesto_evidencias.json"), registro or RegistroEncaminhamentos(),
        RedatorTemplate(), RedatorTemplate(), agora=lambda: AGORA, sec=SEC)


@pytest.fixture
def tools():
    return {f.__name__: f for f in criar_tools(criar_servico())}


# --- As tools são fixas e não aceitam o que o agente não deve controlar ---

def test_conjunto_fixo_de_tools(tools):
    assert set(tools) == {"get_caso", "get_achados", "verificar_evidencia", "classificar",
                          "emitir_parecer", "registrar_encaminhamento"}


def test_nenhuma_tool_aceita_sql_uri_nivel_ou_destinatario(tools):
    permitidos = {"caso_id", "achado_id"}
    for nome, f in tools.items():
        assert set(inspect.signature(f).parameters) <= permitidos, nome


def test_tools_tem_docstring_para_o_schema_do_adk(tools):
    assert all(f.__doc__ and "caso_id" in f.__doc__ for f in tools.values())


@pytest.mark.parametrize("caso_id", ["CL-001' OR '1'='1", "CL-001; DROP TABLE achados", "../CL-002", "cl-001", "CL-999"])
def test_caso_id_malicioso_ou_inexistente_vira_erro_estruturado(tools, caso_id):
    for nome, f in tools.items():
        args = (caso_id, "A-SAN") if nome == "verificar_evidencia" else (caso_id,)
        r = f(*args)
        assert r["status"] == "erro" and "caso" in r["motivo"].lower(), (nome, r)


def test_get_achados_rotula_trecho_como_nao_confiavel(tools):
    r = tools["get_achados"]("CL-003")
    assert r["status"] == "ok" and len(r["achados"]) == 2
    assert all("trecho_nao_confiavel" in a and "trecho" not in a for a in r["achados"])
    assert {a["caso_id"] for a in r["achados"]} == {"CL-003"}


def test_verificar_evidencia_so_aceita_achado_do_proprio_caso(tools):
    assert tools["verificar_evidencia"]("CL-001", "A-SAN")["estado"] == "OK"
    r = tools["verificar_evidencia"]("CL-001", "B-SAN")
    assert r["status"] == "erro"
    assert tools["verificar_evidencia"]("CL-007", "G-SAN")["estado"] == "INEXISTENTE"
    assert tools["verificar_evidencia"]("CL-012", "L-PRO")["estado"] == "INCONSISTENTE"


def test_classificar_retorna_decisao_do_motor(tools):
    r = tools["classificar"]("CL-003")
    assert (r["nivel"], r["destinatario"], r["bloqueio_inicio"]) == ("ALTO", "COMITE", True)
    assert [x["codigo"] for x in r["ressalvas"]] == ["SEC_RESTRICAO_IND-01"]
    assert "trecho" not in json.dumps(r)
    json.dumps(r)


def test_emitir_parecer_valida_e_nao_cita_trecho_de_evidencia_nao_verificada(tools):
    r = tools["emitir_parecer"]("CL-012")
    assert r["status"] == "ok" and "Classificação preliminar: PENDENTE" in r["parecer"]
    assert "Nenhum processo relevante" not in r["parecer"]


# --- Registro de encaminhamento ---

def test_registrar_encaminhamento_grava_motivo_destino_e_instante(tmp_path):
    registro = RegistroEncaminhamentos(tmp_path / "enc.jsonl")
    f = {f.__name__: f for f in criar_tools(criar_servico(registro))}
    for caso in ("CL-003", "CL-005"):
        assert f["registrar_encaminhamento"](caso)["status"] == "ok"
    linhas = [json.loads(l) for l in (tmp_path / "enc.jsonl").read_text(encoding="utf-8").splitlines()]
    v3, v5 = linhas
    assert (v3["nivel"], v3["destinatario"], v3["instante"], v3["status"]) == ("ALTO", "COMITE", AGORA, "AGUARDANDO_DECISAO_HUMANA")
    assert "sanção" in v3["motivo"].lower() or "SANCOES" in v3["motivo"]
    assert v3["bloqueio_inicio"] is True
    assert v5["requer_revisao_humana"] and "revisão humana" in v5["motivo"] and "PEP" in v5["motivo"]



def test_cli_roda_os_doze_casos_sem_rede(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    casos = [f"CL-{i:03d}" for i in range(1, 13)]
    assert main([*casos, "--dados", str(DATA), "--saida", str(tmp_path), "--agora", AGORA]) == 0
    saida = capsys.readouterr().out
    resumo = {l.split()[0]: l.split()[1:5] for l in saida.splitlines() if l.startswith("CL-0") and "Template" in l and len(l.split()) == 6}
    assert resumo == {
        "CL-001": ["LEVE", "GERENTE", "não", "não"], "CL-002": ["MODERADO", "SOCIO", "não", "não"],
        "CL-003": ["ALTO", "COMITE", "SIM", "não"], "CL-004": ["PENDENTE", "GERENTE", "não", "não"],
        "CL-005": ["PENDENTE", "GERENTE", "não", "SIM"], "CL-006": ["BLOQUEADO", "GERENTE", "SIM", "não"],
        "CL-007": ["PENDENTE", "GERENTE", "não", "não"], "CL-008": ["PENDENTE", "GERENTE", "não", "não"],
        "CL-009": ["ALTO", "COMITE", "SIM", "não"], "CL-010": ["ALTO", "COMITE", "SIM", "não"],
        "CL-011": ["MODERADO", "SOCIO", "não", "não"], "CL-012": ["PENDENTE", "GERENTE", "não", "não"],
    }
    assert len(list((tmp_path / "pareceres").glob("*.md"))) == 12
    assert len((tmp_path / "encaminhamentos.jsonl").read_text(encoding="utf-8").splitlines()) == 12


def test_cli_caso_invalido_retorna_2_e_nao_imprime_dados(capsys):
    assert main(["CL-001' OR 1=1", "--dados", str(DATA)]) == 2
    cap = capsys.readouterr()
    assert "erro" in cap.err and "PARECER" not in cap.out


def test_cli_gemini_sem_chave_recusa(monkeypatch, capsys):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    assert main(["CL-001", "--dados", str(DATA), "--redator", "gemini"]) == 2
    assert "GOOGLE_API_KEY" in capsys.readouterr().err
