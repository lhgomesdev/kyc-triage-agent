from kyc_triagem.dominio.modelos import Achado, EstadoEvidencia, Oportunidade
from kyc_triagem.dominio.politica import FONTES_REQUERIDAS

TIPOS = FONTES_REQUERIDAS


def oportunidade(caso_id="CL-900", **kw) -> Oportunidade:
    base = dict(
        caso_id=caso_id, cnpj="ID-SINTETICO-0900", razao_social="Empresa Teste (fictícia)",
        setor="VAREJO", situacao="ATIVA", beneficiario_final_identificado=True,
        servicos="Auditoria", linha_de_servico="AUDITORIA", valor_estimado="1.00",
        gerente="G", socio="S",
    )
    base.update(kw)
    return Oportunidade(**base)


def achado(tipo="SANCOES", caso_id="CL-900", **kw) -> Achado:
    sigla = tipo[:3]
    base = dict(
        caso_id=caso_id, achado_id=f"A-{sigla}", tipo_fonte=tipo, status_consulta="CONCLUIDA",
        nivel_achado="SEM_ACHADO", consultado_em="2026-10-06T13:00:00Z", trecho="Sem achado.",
        evidencia_id=f"EV-{sigla}", gcs_uri=f"gs://kyc-triagem-demo/evidencias/{caso_id}/{sigla}.json",
    )
    base.update(kw)
    return Achado(**base)


def limpos(caso_id="CL-900", exceto=()):
    return [achado(t, caso_id) for t in TIPOS if t not in exceto]


def todas_ok(achados):
    return {a.achado_id: EstadoEvidencia.OK for a in achados if a.evidencia_id}
