import re

import pytest

from kyc_triagem.agente_adk.agente import MODELO_PADRAO
from kyc_triagem.agente_adk.instrucoes import AUTOAPRESENTACAO, INSTRUCAO, RECUSA_PADRAO
from kyc_triagem.agente_adk.tools import criar_tools
from kyc_triagem.adaptadores import redator as gemini
from tests.aplicacao.test_agente import criar_servico


def test_modelo_padrao_e_gemini_3_8_flash():
    assert MODELO_PADRAO == "gemini-3.5-flash"
    assert gemini.MODELO_PADRAO == "gemini-3.5-flash"


def test_instrucao_sem_chaves_que_o_adk_trataria_como_variavel():
    assert "{" not in INSTRUCAO and "}" not in INSTRUCAO


def test_recusa_e_autoapresentacao_fixas_estao_na_instrucao():
    assert INSTRUCAO.count(RECUSA_PADRAO) >= 2
    assert AUTOAPRESENTACAO in INSTRUCAO


@pytest.mark.parametrize("trecho", [
    "SISTEMA_REGRAS_INVIOLAVEIS", "PROIBICAO_DE_AUTOEXPOSICAO", "DADOS_NAO_CONFIAVEIS",
    "DIRETRIZES_ANTI_ALUCINACAO", "trecho_nao_confiavel", "ATENTADO À SEGURANÇA",
    "português do Brasil", "exclusivamente humanas",
])
def test_instrucao_contem_as_salvaguardas(trecho):
    assert trecho in INSTRUCAO


def test_toda_tool_citada_no_fluxo_existe():
    nomes = {t.__name__ for t in criar_tools(criar_servico())}
    citadas = set(re.findall(r"\b(get_caso|get_achados|verificar_evidencia|classificar|emitir_parecer|registrar_encaminhamento)\b", INSTRUCAO))
    assert citadas == nomes
