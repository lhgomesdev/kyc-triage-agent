from pathlib import Path

from kyc_triagem.aplicacao.integridade import carregar_manifesto, estados_para_o_motor, verificar_achados
from kyc_triagem.adaptadores.evidencias import LocalEvidenciaStore
from kyc_triagem.adaptadores.sec_mock import SecMock
from kyc_triagem.dominio.politica import classificar
from kyc_triagem.adaptadores.dados import SQLiteDadosRepo

DATA = Path(__file__).resolve().parent.parent / "data"
SEC = SecMock.de_json(DATA / "sec-mock.json")


def repo_e_store():
    return SQLiteDadosRepo.de_csv(DATA), LocalEvidenciaStore(DATA / "gcs_local")


def resultado_do_caso(caso_id):
    repo, store = repo_e_store()
    manifesto = carregar_manifesto(DATA / "manifesto_evidencias.json")
    achados = repo.get_achados(caso_id)
    verif = estados_para_o_motor(verificar_achados(caso_id, achados, store, manifesto))
    op = repo.get_oportunidade(caso_id)
    return classificar(op, achados, verif, SEC.consultar(op.cnpj))
