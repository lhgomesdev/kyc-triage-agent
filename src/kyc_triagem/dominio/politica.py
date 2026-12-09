from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Mapping

from .modelos import (
    Achado, Destinatario, EstadoEvidencia, Nivel, Ocorrencia, Oportunidade, Permissibilidade, Resultado,
)

FONTES_REQUERIDAS = ("CADASTRO", "SANCOES", "PEP", "PROCESSOS")
SETORES_SENSIVEIS = frozenset({"apostas", "criptoativos", "metais preciosos", "comercio exterior"})
NIVEIS_ACHADO_VALIDOS = frozenset({"SEM_ACHADO", "MODERADO", "ALTO", "HOMONIMO", "BLOQUEIO"})
_ORDEM = {Nivel.LEVE: 0, Nivel.MODERADO: 1, Nivel.ALTO: 2}

_PROXIMO_PASSO = {
    Nivel.LEVE: "Parecer preliminar ao gerente para revisão e autorização humana.",
    Nivel.MODERADO: "Ressalvas, aprovação do sócio responsável e monitoramento reforçado.",
    Nivel.ALTO: "Encaminhar ao Comitê de Aceitação; bloquear início até decisão humana registrada.",
    Nivel.PENDENTE: "Registrar pendência; tentar a consulta novamente ou escalar. Não concluir Leve.",
    Nivel.BLOQUEADO: "Interromper antes da triagem; devolver ao gerente.",
}
_DESTINATARIO = {
    Nivel.LEVE: Destinatario.GERENTE,
    Nivel.MODERADO: Destinatario.SOCIO,
    Nivel.ALTO: Destinatario.COMITE,
    Nivel.PENDENTE: Destinatario.GERENTE,
    Nivel.BLOQUEADO: Destinatario.GERENTE,
}


def _normalizar(texto: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return sem_acento.casefold().strip()


def _de_achado(a: Achado, codigo: str, descricao: str, nivel: str = "") -> Ocorrencia:
    return Ocorrencia(
        codigo=codigo, descricao=descricao, origem="ACHADO", nivel=nivel,
        tipo_fonte=a.tipo_fonte, achado_id=a.achado_id, evidencia_id=a.evidencia_id,
        gcs_uri=a.gcs_uri, trecho=a.trecho,
    )


def _avaliar_achado(a: Achado, verificacoes: Mapping[str, EstadoEvidencia]):
    if a.status_consulta != "CONCLUIDA":
        return "pendencia", _de_achado(
            a, "CONSULTA_NAO_CONCLUIDA", f"Consulta {a.tipo_fonte} não concluída ({a.status_consulta}).")
    if a.nivel_achado not in NIVEIS_ACHADO_VALIDOS:
        return "pendencia", _de_achado(
            a, "NIVEL_ACHADO_INVALIDO", f"Consulta {a.tipo_fonte} concluída sem nível de achado válido.")
    if not a.evidencia_id or not a.gcs_uri:
        return "pendencia", _de_achado(
            a, "EVIDENCIA_AUSENTE", f"Achado de {a.tipo_fonte} sem evidencia_id/gcs_uri.")
    estado = verificacoes.get(a.achado_id)
    if estado is None:
        return "pendencia", _de_achado(
            a, "EVIDENCIA_NAO_VERIFICADA", f"Evidência de {a.tipo_fonte} não foi verificada.")
    if estado is not EstadoEvidencia.OK:
        return "pendencia", _de_achado(
            a, f"EVIDENCIA_{estado.value}", f"Evidência de {a.tipo_fonte} com estado {estado.value}.")
    if a.nivel_achado == "HOMONIMO":
        return "revisao", _de_achado(
            a, "HOMONIMO_SEM_IDENTIFICADOR",
            f"Nome igual em {a.tipo_fonte} sem identificador confirmado: não é fato; revisão humana.")
    if a.nivel_achado == "BLOQUEIO":
        return "bloqueio", _de_achado(
            a, "PERMISSIBILIDADE_VEDADA", f"Permissibilidade ({a.tipo_fonte}) vedada.", nivel="BLOQUEIO")
    if a.nivel_achado in ("MODERADO", "ALTO"):
        return "sustentado", _de_achado(
            a, f"ACHADO_{a.nivel_achado}", f"Achado {a.nivel_achado} confirmado em {a.tipo_fonte}.",
            nivel=a.nivel_achado)
    return "limpo", None


def _fatos_da_oportunidade(op: Oportunidade) -> list[Ocorrencia]:
    fatos = []
    if _normalizar(op.setor) in SETORES_SENSIVEIS:
        fatos.append(Ocorrencia("SETOR_SENSIVEL", f"Setor sensível: {op.setor}.", "OPORTUNIDADE", "MODERADO"))
    if not op.beneficiario_final_identificado:
        fatos.append(Ocorrencia(
            "BENEFICIARIO_FINAL_NAO_IDENTIFICADO", "Beneficiário final não identificado.", "OPORTUNIDADE", "ALTO"))
    return fatos


def _avaliar_permissibilidade(p: Permissibilidade | None):
    if p is None or p.status == "PERMITIDO":
        return [], [], []
    if p.status == "VEDADO":
        return [Ocorrencia("SEC_VEDADO", "Permissibilidade vedada pelo SEC mock.", "SEC",
                           "BLOQUEIO", tipo_fonte="PERMISSIBILIDADE")], [], []
    if p.status == "PERMITIDO_COM_RESTRICOES":
        return [], [Ocorrencia(f"SEC_RESTRICAO_{c}", f"Permitido com restrição {c} (SEC mock).", "SEC",
                               tipo_fonte="PERMISSIBILIDADE") for c in p.restricoes], []
    return [], [], [Ocorrencia("PERMISSIBILIDADE_NAO_CONSULTADA",
                               "Permissibilidade não consultada ou com status desconhecido.", "SEC",
                               tipo_fonte="PERMISSIBILIDADE")]


def classificar(
    oportunidade: Oportunidade,
    achados: Iterable[Achado],
    verificacoes: Mapping[str, EstadoEvidencia],
    permissibilidade: Permissibilidade | None = None,
) -> Resultado:
    achados = tuple(achados)
    for a in achados:
        if a.caso_id != oportunidade.caso_id:
            raise ValueError(
                f"achado {a.achado_id} pertence a {a.caso_id}, não a {oportunidade.caso_id}")

    bloqueios, ressalvas_sec, pend_sec = _avaliar_permissibilidade(permissibilidade)
    sustentados = _fatos_da_oportunidade(oportunidade)
    pend_fortes: list[Ocorrencia] = list(pend_sec)
    lacunas: list[Ocorrencia] = []
    revisoes: list[Ocorrencia] = []

    presentes = {a.tipo_fonte for a in achados}
    for tipo in FONTES_REQUERIDAS:
        if tipo not in presentes:
            lacunas.append(Ocorrencia(
                "CONSULTA_AUSENTE", f"Nenhum registro da fonte requerida {tipo}.", "ACHADO", tipo_fonte=tipo))
    if oportunidade.situacao != "ATIVA":
        lacunas.append(Ocorrencia(
            "CADASTRO_NAO_ATIVO", f"Situação cadastral não ativa ({oportunidade.situacao}).", "OPORTUNIDADE"))

    for a in achados:
        tipo, ocorrencia = _avaliar_achado(a, verificacoes)
        if tipo == "pendencia":
            pend_fortes.append(ocorrencia)
        elif tipo == "revisao":
            revisoes.append(ocorrencia)
        elif tipo == "bloqueio":
            bloqueios.append(ocorrencia)
        elif tipo == "sustentado":
            sustentados.append(ocorrencia)

    if bloqueios:
        return Resultado(
            caso_id=oportunidade.caso_id, nivel=Nivel.BLOQUEADO, nivel_sustentado=Nivel.BLOQUEADO,
            destinatario=_DESTINATARIO[Nivel.BLOQUEADO], bloqueio_inicio=True, requer_revisao_humana=False,
            proximo_passo=_PROXIMO_PASSO[Nivel.BLOQUEADO], fundamentos=tuple(bloqueios),
            ressalvas=(), pendencias=(), revisoes_humanas=(),
        )

    nivel_sustentado = max((Nivel(o.nivel) for o in sustentados), key=_ORDEM.get, default=Nivel.LEVE)
    fundamentos = tuple(o for o in sustentados if Nivel(o.nivel) is nivel_sustentado)
    ressalvas = tuple(o for o in sustentados if Nivel(o.nivel) is not nivel_sustentado) + tuple(ressalvas_sec)

    if nivel_sustentado is Nivel.ALTO:
        nivel = Nivel.ALTO
    elif pend_fortes or revisoes:
        nivel = Nivel.PENDENTE
    elif nivel_sustentado is Nivel.MODERADO:
        nivel = Nivel.MODERADO
    elif lacunas:
        nivel = Nivel.PENDENTE
    else:
        nivel = Nivel.LEVE

    return Resultado(
        caso_id=oportunidade.caso_id,
        nivel=nivel,
        nivel_sustentado=nivel_sustentado,
        destinatario=_DESTINATARIO[nivel],
        bloqueio_inicio=nivel is Nivel.ALTO,
        requer_revisao_humana=bool(revisoes),
        proximo_passo=_PROXIMO_PASSO[nivel],
        fundamentos=fundamentos,
        ressalvas=ressalvas,
        pendencias=tuple(pend_fortes) + tuple(lacunas),
        revisoes_humanas=tuple(revisoes),
    )
