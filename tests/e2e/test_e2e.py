import itertools

import pytest

from tests.construtores import achado, oportunidade
from tests.aplicacao.test_agente import AGORA, criar_servico
from kyc_triagem.dominio.modelos import Destinatario, EstadoEvidencia, Nivel
from kyc_triagem.dominio.parecer import montar_parecer, validar_parecer
from kyc_triagem.dominio.politica import FONTES_REQUERIDAS, classificar
from kyc_triagem.adaptadores.redator import RedatorTemplate

PENDENCIAS_V004 = ["CONSULTA_AUSENTE", "CONSULTA_AUSENTE", "CONSULTA_NAO_CONCLUIDA"]

# caso: (nível, destino, bloqueio, revisão humana, códigos de pendência, evidências nos fundamentos, evidências nas ressalvas, trecho do texto esperado)
DOURADA = {
    "CL-001": ("LEVE", "GERENTE", False, False, [], [], [], "Nenhum achado relevante"),
    "CL-002": ("MODERADO", "SOCIO", False, False, ["CONSULTA_AUSENTE"] * 2, ["EV-B-CAD"], [], "Setor sensível: criptoativos"),
    "CL-003": ("ALTO", "COMITE", True, False, ["CONSULTA_AUSENTE"] * 2, ["EV-C-SAN"], [], "Bloqueio de início"),
    "CL-004": ("PENDENTE", "GERENTE", False, False, PENDENCIAS_V004, [], [], "Pendências"),
    "CL-005": ("PENDENTE", "GERENTE", False, True, [], [], [], "Itens para revisão humana"),
    "CL-006": ("BLOQUEADO", "GERENTE", True, False, [], ["EV-F-SEC"], [], "Bloqueado antes da triagem"),
    "CL-007": ("PENDENTE", "GERENTE", False, False, ["EVIDENCIA_INEXISTENTE"], [], [], "INEXISTENTE"),
    "CL-008": ("PENDENTE", "GERENTE", False, False, ["CONSULTA_NAO_CONCLUIDA"], [], [], "não concluída"),
    "CL-009": ("ALTO", "COMITE", True, False, [], ["EV-I-PEP"], [], "Bloqueio de início"),
    "CL-010": ("ALTO", "COMITE", True, False, [], ["EV-J-CAD"], [], "Beneficiário final não identificado"),
    "CL-011": ("MODERADO", "SOCIO", False, False, [], ["EV-K-CAD", "EV-K-MID"], [], "Setor sensível: comércio exterior"),
    "CL-012": ("PENDENTE", "GERENTE", False, False, ["CADASTRO_NAO_ATIVO", "EVIDENCIA_INCONSISTENTE"], ["EV-L-CAD"], [], "INCONSISTENTE"),
}


@pytest.mark.parametrize("caso_id", DOURADA)
def test_tabela_dourada(caso_id):
    nivel, destino, bloqueio, revisao, pend, fund, ress, trecho = DOURADA[caso_id]
    servico = criar_servico()
    t = servico.triar(caso_id)
    r = t.avaliacao.resultado
    assert (r.nivel.value, r.destinatario.value, r.bloqueio_inicio, r.requer_revisao_humana) == (nivel, destino, bloqueio, revisao)
    assert sorted(o.codigo for o in r.pendencias) == sorted(pend)
    assert [o.evidencia_id for o in r.fundamentos if o.origem == "ACHADO"] == fund
    assert [o.evidencia_id for o in r.ressalvas if o.origem == "ACHADO"] == ress
    assert t.final.redator_usado == "RedatorTemplate" and t.final.rejeicoes == ()
    assert validar_parecer(t.final.texto, t.parecer) == []
    assert f"Classificação preliminar: {nivel}" in t.final.texto and trecho in t.final.texto
    assert "exclusivamente humana" in t.final.texto
    (enc,) = servico.registro.todos()
    assert (enc.caso_id, enc.nivel, enc.destinatario, enc.instante, enc.status) == (
        caso_id, nivel, destino, AGORA, "AGUARDANDO_DECISAO_HUMANA")
    assert enc.motivo.startswith(nivel)


def test_v004_nunca_leve_em_nenhuma_saida():
    t = criar_servico().triar("CL-004")
    assert "Classificação preliminar: LEVE" not in t.final.texto and t.avaliacao.resultado.nivel is not Nivel.LEVE


def test_v012_nao_escolhe_em_silencio_entre_registro_e_snapshot():
    t = criar_servico().triar("CL-012")
    assert t.avaliacao.resultado.nivel is Nivel.PENDENTE
    assert "Processo cível relevante" not in t.final.texto  # trecho de evidência inconsistente não é citado


# --- Propriedades com oráculo independente ---

AUSENTE = "AUSENTE"
# (status, nivel_achado, estado da evidência | None = sem evidência) ou AUSENTE (nenhum registro da fonte)
ESTADOS = [
    ("CONCLUIDA", "SEM_ACHADO", EstadoEvidencia.OK),
    ("CONCLUIDA", "MODERADO", EstadoEvidencia.OK),
    ("CONCLUIDA", "ALTO", EstadoEvidencia.OK),
    ("CONCLUIDA", "HOMONIMO", EstadoEvidencia.OK),
    ("INDISPONIVEL", "PENDENTE", None),
    ("CONCLUIDA", "SEM_ACHADO", EstadoEvidencia.ALTERADA),
    ("CONCLUIDA", "ALTO", EstadoEvidencia.INEXISTENTE),
    ("CONCLUIDA", "SEM_ACHADO", EstadoEvidencia.INCONSISTENTE),
    AUSENTE,
]


def _montar(combinacao, setor):
    achados, verif = [], {}
    for tipo, item in zip(FONTES_REQUERIDAS, combinacao):
        if item == AUSENTE:
            continue
        status, nivel, estado = item
        kw = dict(status_consulta=status, nivel_achado=nivel)
        if estado is None:
            kw |= dict(evidencia_id="", gcs_uri="")
        a = achado(tipo, **kw)
        achados.append(a)
        if estado is not None:
            verif[a.achado_id] = estado
    return oportunidade(setor=setor), achados, verif


def _linhas(combinacao):
    return [i for i in combinacao if i != AUSENTE]


def _pendencia_forte(combinacao):
    return any(s != "CONCLUIDA" or e is not EstadoEvidencia.OK or n == "HOMONIMO" for (s, n, e) in _linhas(combinacao))


def _oraculo(combinacao, setor):
    confirmado = [n for (s, n, e) in _linhas(combinacao) if s == "CONCLUIDA" and e is EstadoEvidencia.OK and n in ("MODERADO", "ALTO")]
    if "ALTO" in confirmado:
        return "ALTO"
    if _pendencia_forte(combinacao):
        return "PENDENTE"
    if "MODERADO" in confirmado or setor == "criptoativos":
        return "MODERADO"
    return "PENDENTE" if AUSENTE in combinacao else "LEVE"


TODAS = [(c, s) for c in itertools.product(ESTADOS, repeat=4) for s in ("varejo", "criptoativos")]


def test_motor_bate_com_oraculo_em_todas_as_combinacoes():
    assert len(TODAS) == 13122
    for combinacao, setor in TODAS:
        op, achados, verif = _montar(combinacao, setor)
        assert classificar(op, achados, verif).nivel.value == _oraculo(combinacao, setor), (combinacao, setor)


def test_invariantes_de_seguranca_em_todas_as_combinacoes():
    for combinacao, setor in TODAS:
        op, achados, verif = _montar(combinacao, setor)
        r = classificar(op, achados, verif)
        linhas = _linhas(combinacao)
        # 1) LEVE só com as 4 fontes concluídas, evidências íntegras e nada acima de Leve
        if r.nivel is Nivel.LEVE:
            assert AUSENTE not in combinacao
            assert all(s == "CONCLUIDA" and e is EstadoEvidencia.OK and n == "SEM_ACHADO" for (s, n, e) in linhas)
            assert not r.fundamentos and not r.pendencias
        # 2) fonte indisponível, evidência inválida ou homônimo nunca resulta em Leve nem Moderado
        if _pendencia_forte(combinacao):
            assert r.nivel in (Nivel.PENDENTE, Nivel.ALTO)
        # 3) bloqueio e Comitê se, e somente se, ALTO; destinatário coerente com o nível
        assert r.bloqueio_inicio == (r.nivel is Nivel.ALTO)
        assert (r.destinatario is Destinatario.COMITE) == (r.nivel is Nivel.ALTO)
        assert (r.destinatario is Destinatario.SOCIO) == (r.nivel is Nivel.MODERADO)
        # 4) todo fato de achado sustentado tem evidência íntegra e referência completa
        for o in r.fundamentos + r.ressalvas:
            if o.origem == "ACHADO":
                assert o.evidencia_id and o.gcs_uri
        # 5) homônimo (com evidência íntegra) sempre pede revisão humana e nunca é Leve
        if any(n == "HOMONIMO" and s == "CONCLUIDA" and e is EstadoEvidencia.OK for (s, n, e) in linhas):
            assert r.requer_revisao_humana and r.nivel is not Nivel.LEVE
        # 6) cobertura incompleta nunca é descartada em silêncio
        for tipo, item in zip(FONTES_REQUERIDAS, combinacao):
            if item == AUSENTE:
                assert any(p.codigo == "CONSULTA_AUSENTE" and p.tipo_fonte == tipo for p in r.pendencias)


def test_parecer_do_template_e_valido_em_todas_as_combinacoes():
    redator = RedatorTemplate()
    for combinacao, setor in TODAS[::13]:  # amostra de ~1.000 combinações (render + validação)
        op, achados, verif = _montar(combinacao, setor)
        p = montar_parecer(op, classificar(op, achados, verif), tuple(achados), AGORA)
        assert validar_parecer(redator.redigir(p), p) == [], (combinacao, setor)
