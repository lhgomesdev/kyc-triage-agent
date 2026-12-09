from tests.aplicacao.test_agente import criar_servico
from kyc_triagem.aplicacao.operacao import coletar_metricas, formatar


def _lote():
    s = criar_servico()
    return [s.triar(f"CL-{i:03d}") for i in range(1, 13)]


def test_metricas_do_lote_sintetico():
    m = coletar_metricas(_lote())
    assert m.total == 12
    assert m.por_nivel == {"LEVE": 1, "MODERADO": 2, "ALTO": 3, "PENDENTE": 5, "BLOQUEADO": 1}
    assert m.pendencias_por_fonte == {"CADASTRO": 0, "SANCOES": 2, "PEP": 4, "PROCESSOS": 4}
    assert m.divergencias_integridade == {"INEXISTENTE": 1, "INCONSISTENTE": 1}
    assert m.pareceres_sem_evidencia == 0
    assert m.rejeicoes_do_redator == 0 and m.revisoes_humanas == 1
    assert 0 < m.latencia_ms_mediana <= m.latencia_ms_max


def test_formatacao_sinaliza_violacao_do_invariante():
    m = coletar_metricas(_lote())
    assert "VIOLAÇÃO" not in formatar(m)
    assert "VIOLAÇÃO" in formatar(type(m)(**{**m.__dict__, "pareceres_sem_evidencia": 1}))


def test_metricas_de_lote_vazio_nao_quebram():
    m = coletar_metricas([])
    assert m.total == 0 and m.latencia_ms_max == 0.0
