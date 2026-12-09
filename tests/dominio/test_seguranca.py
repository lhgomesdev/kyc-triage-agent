import re
import subprocess
from pathlib import Path

import pytest

from kyc_triagem.dominio.portas import EvidenciaStore
from kyc_triagem.dominio.portas import DadosRepo

RAIZ = Path(__file__).resolve().parents[2]
SRC = RAIZ / "src" / "kyc_triagem"


def _fonte(*partes):
    """Lê arquivos de src/. `dados.py#sqlite` e `dados.py#bigquery` pegam só a metade de cada implementação."""
    textos = []
    for p in partes:
        arquivo, _, parte = p.partition("#")
        texto = (SRC / arquivo).read_text(encoding="utf-8")
        if parte:
            antes, marcador, depois = texto.partition("_BQ_SQL_OPORTUNIDADE =")
            texto = antes if parte == "sqlite" else marcador + depois
        textos.append(texto)
    return "\n".join(textos)



def test_interfaces_so_tem_operacoes_de_leitura():
    publicas = lambda cls: {n for n in vars(cls) if not n.startswith("_")}
    assert publicas(EvidenciaStore) == {"metadados", "ler"}
    assert publicas(DadosRepo) == {"get_oportunidade", "get_achados"}


@pytest.mark.parametrize("arquivo", ["adaptadores/dados.py#bigquery", "adaptadores/dados.py#sqlite"])
def test_consultas_do_agente_sao_somente_select(arquivo):
    codigo = _fonte(arquivo)
    consultas = re.findall(r'_SQL_\w+ = """?(.+?)"""?\n', codigo, flags=re.S) or re.findall(r'_SQL_\w+ = "(.+?)"\n', codigo)
    assert consultas
    assert all(c.strip().upper().startswith("SELECT") for c in consultas)


def test_codigo_do_agente_nao_tem_operacoes_de_escrita_nem_listagem():
    proibidos = [r"\bINSERT\b", r"\bUPDATE\b", r"\bDELETE\b", r"\bDROP\b", r"\bALTER\b", r"\bMERGE\b",
                 r"upload_from", r"\.delete\(", r"list_blobs", r"\.list_objects", r"insert_rows", r"\.write_bytes\("]
    codigo = _fonte("adaptadores/dados.py#bigquery", "adaptadores/evidencias.py", "agente_adk/tools.py")
    codigo = re.sub(r'""".*?"""', "", codigo, flags=re.S)
    codigo = re.sub(r"#.*", "", codigo)
    for padrao in proibidos:
        assert not re.search(padrao, codigo), padrao


def test_sqlite_so_usa_parametros_nomeados():
    codigo = _fonte("adaptadores/dados.py#sqlite")
    assert ":caso_id" in codigo and "caso_id = '" not in codigo and 'caso_id = "' not in codigo


def test_sql_do_bigquery_nao_concatena_caso_id():
    codigo = _fonte("adaptadores/dados.py#bigquery")
    consultas = re.findall(r'_SQL_\w+ = """(.+?)"""', codigo, flags=re.S)
    assert len(consultas) == 2
    assert all("WHERE caso_id = @caso_id" in c for c in consultas)
    assert "WHERE caso_id = @caso_id" in (RAIZ / "sql/bigquery/03_consulta_exemplo.sql").read_text(encoding="utf-8").replace("o.caso_id", "caso_id")
    assert not re.search(r"f['\"].*caso_id", codigo)


def test_scripts_sql_de_leitura_nao_alteram_dados():
    for nome in ("03_consulta_exemplo.sql", "04_view_v_achados_caso.sql"):
        sql = re.sub(r"--.*", "", (RAIZ / "sql/bigquery" / nome).read_text(encoding="utf-8")).upper()
        assert not re.search(r"\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE)\b", sql), nome



_IGNORADOS = {".git", ".venv", "__pycache__", ".pytest_cache", "saida", ".env", "CLAUDE.md", "roteiro.md"}


def _arquivos_versionados():
    try:
        saida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
        return [RAIZ / f for f in saida.splitlines() if (RAIZ / f).is_file()]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [a for a in RAIZ.rglob("*") if a.is_file() and not (set(a.relative_to(RAIZ).parts) & _IGNORADOS)
                and not a.suffix == ".pdf" and ".egg-info" not in str(a)]


def test_nenhum_segredo_versionado():
    padroes = [r"AIza[0-9A-Za-z_\-]{30,}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r'"private_key"\s*:',
               r"GOOGLE_API_KEY[ \t]*=[ \t]*\S+", r"ya29\.[0-9A-Za-z_\-]+"]
    for arq in _arquivos_versionados():
        if arq.suffix in {".pyc", ".pdf"}:
            continue
        texto = arq.read_text(encoding="utf-8", errors="ignore")
        for padrao in padroes:
            achou = re.search(padrao, texto)
            assert not achou or arq.name == "test_seguranca.py", (arq.name, padrao)


def test_env_real_nao_e_versionado():
    nomes = {a.name for a in _arquivos_versionados()}
    assert ".env" not in nomes and ".env.example" in nomes
    assert re.search(r"^GOOGLE_API_KEY=$", (RAIZ / ".env.example").read_text(encoding="utf-8"), flags=re.M)


def test_dados_sao_sinteticos_e_sem_documentos_reais():
    import csv
    import json
    with (RAIZ / "data/oportunidades.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            assert r["cnpj"].startswith("ID-SINTETICO-") and r["razao_social"].split()[1] == "Teste"
    cpf, cnpj = r"\d{3}\.\d{3}\.\d{3}-\d{2}", r"\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}"
    for arq in (RAIZ / "data").rglob("*"):
        if arq.is_file():
            texto = arq.read_text(encoding="utf-8")
            assert not re.search(cpf, texto) and not re.search(cnpj, texto), arq
            if arq.suffix == ".json" and "gcs_local" in str(arq):
                assert "SINTETICO" in json.loads(texto)["aviso"], arq
