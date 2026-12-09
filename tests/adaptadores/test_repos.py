import pytest

from tests.helpers import repo_e_store
from kyc_triagem.dominio.erros import CasoInvalido, CasoNaoEncontrado
from kyc_triagem.adaptadores.dados import BigQueryDadosRepo
from kyc_triagem.adaptadores.dados import SQLiteDadosRepo
from kyc_triagem.dominio.validacao import validar_caso_id

MALICIOSOS = [
    "CL-001' OR '1'='1", "CL-001; DROP TABLE achados;--", "CL-001 OR 1=1", "CL-001\n", "CL-001 ",
    "cl-001", "CL-1", "CL-0001", "", "CL-００１", "../CL-002", "CL-001' UNION SELECT * FROM achados--", None, 1,
]


@pytest.mark.parametrize("caso_id", ["CL-001", "CL-999"])
def test_caso_id_valido(caso_id):
    assert validar_caso_id(caso_id) == caso_id


@pytest.mark.parametrize("caso_id", MALICIOSOS)
def test_caso_id_malicioso_e_rejeitado_antes_da_consulta(caso_id):
    with pytest.raises(CasoInvalido):
        validar_caso_id(caso_id)
    repo, _ = repo_e_store()
    with pytest.raises(CasoInvalido):
        repo.get_achados(caso_id)
    with pytest.raises(CasoInvalido):
        repo.get_oportunidade(caso_id)


def test_caso_inexistente():
    repo, _ = repo_e_store()
    with pytest.raises(CasoNaoEncontrado):
        repo.get_oportunidade("CL-999")
    with pytest.raises(CasoNaoEncontrado):
        repo.get_achados("CL-999")


def test_achados_so_do_caso_pedido():
    repo, _ = repo_e_store()
    for caso, quantos in (("CL-001", 4), ("CL-003", 2), ("CL-005", 4), ("CL-011", 5)):
        achados = repo.get_achados(caso)
        assert len(achados) == quantos and {a.caso_id for a in achados} == {caso}


def test_parametrizacao_vale_mesmo_sem_a_validacao():
    repo, _ = repo_e_store()
    assert repo._buscar_achados("CL-001' OR '1'='1") == []
    assert repo._buscar_oportunidade("CL-001' OR '1'='1") is None
    assert repo._buscar_achados("x'; DROP TABLE achados;--") == []
    assert len(repo.get_achados("CL-001")) == 4


def test_valores_vazios_viram_texto_vazio(tmp_path):
    oportunidades = [
        "caso_id,cnpj,razao_social,setor,situacao,beneficiario_final_identificado,servicos,linha_de_servico,valor_estimado,gerente,socio",
        "CL-001,ID-SINTETICO-001,X,s,ATIVA,true,s,l,1,g,s",
    ]
    achados = [
        "caso_id,achado_id,tipo_fonte,status_consulta,nivel_achado,consultado_em,trecho,evidencia_id,gcs_uri",
        "CL-001,A-1,SANCOES,INDISPONIVEL,PENDENTE,,sem resposta,,",
    ]
    (tmp_path / "oportunidades.csv").write_text("\n".join(oportunidades) + "\n", encoding="utf-8")
    (tmp_path / "achados.csv").write_text("\n".join(achados) + "\n", encoding="utf-8")
    (san,) = SQLiteDadosRepo.de_csv(tmp_path).get_achados("CL-001")
    assert (san.gcs_uri, san.evidencia_id, san.consultado_em) == ("", "", "")


class _FakeConfig:
    def __init__(self, query_parameters, maximum_bytes_billed):
        self.query_parameters, self.maximum_bytes_billed = query_parameters, maximum_bytes_billed


class _FakeParam:
    def __init__(self, nome, tipo, valor):
        self.nome, self.tipo, self.valor = nome, tipo, valor


class _FakeBQ:
    QueryJobConfig = _FakeConfig
    ScalarQueryParameter = _FakeParam


class _FakeCliente:
    def __init__(self):
        self.chamadas = []

    def query(self, sql, job_config):
        self.chamadas.append((sql, job_config))
        return self

    def result(self):
        return []


def test_bigquery_usa_parametro_nomeado_e_nunca_concatena():
    cliente = _FakeCliente()
    repo = BigQueryDadosRepo("meu-projeto", cliente=cliente, _bq=_FakeBQ)
    repo._buscar_oportunidade("CL-001")
    repo._buscar_achados("CL-001")
    for sql, cfg in cliente.chamadas:
        assert "WHERE caso_id = @caso_id" in sql and "CL-001" not in sql
        (p,) = cfg.query_parameters
        assert (p.nome, p.tipo, p.valor) == ("caso_id", "STRING", "CL-001")
        assert cfg.maximum_bytes_billed > 0
    assert "v_achados_caso" in cliente.chamadas[1][0]


def test_bigquery_rejeita_projeto_ou_dataset_malicioso():
    for projeto, dataset in [("p`; DROP", "kyc_demo"), ("p", "d.x"), ("", "d")]:
        with pytest.raises(ValueError):
            BigQueryDadosRepo(projeto, dataset, cliente=_FakeCliente(), _bq=_FakeBQ)
