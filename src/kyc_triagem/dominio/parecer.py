from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

from .modelos import Achado, Destinatario, Nivel, Ocorrencia, Oportunidade, Resultado

if TYPE_CHECKING:
    from .portas import Redator

TEXTO_DECISAO_HUMANA = (
    "Este parecer é preliminar. A decisão de aceite, recusa ou liberação do início "
    "do trabalho é exclusivamente humana."
)
FINALIDADE = (
    "Finalidade: triagem KYC/AML preliminar. Acesso: gerente, sócio responsável e Comitê de "
    "Aceitação. Retenção: conforme política da Atalaia (definir prazo antes de produção). "
    "Dados deste projeto são 100% sintéticos."
)
ROTULO_DESTINO = {
    Destinatario.GERENTE: "Gerente da oportunidade",
    Destinatario.SOCIO: "Sócio responsável",
    Destinatario.COMITE: "Comitê de Aceitação",
}
_PALAVRA_DESTINO = {Destinatario.GERENTE: "gerente", Destinatario.SOCIO: "socio", Destinatario.COMITE: "comite"}
VALIDADE_DIAS = 365


@dataclass(frozen=True)
class ItemParecer:
    codigo: str
    descricao: str
    origem: str
    nivel: str = ""
    fonte: str = ""
    achado_id: str = ""
    evidencia_id: str = ""
    gcs_uri: str = ""
    consultado_em: str = ""
    trecho: str = ""


@dataclass(frozen=True)
class ParecerEstruturado:
    caso_id: str
    razao_social: str
    identificador_empresa: str
    setor: str
    nivel: Nivel
    destinatario: Destinatario
    destinatario_nome: str
    bloqueio_inicio: bool
    requer_revisao_humana: bool
    proximo_passo: str
    gerado_em: str
    valido_ate: str
    fundamentos: tuple[ItemParecer, ...] = ()
    ressalvas: tuple[ItemParecer, ...] = ()
    pendencias: tuple[ItemParecer, ...] = ()
    revisoes_humanas: tuple[ItemParecer, ...] = ()

    @property
    def itens(self) -> tuple[ItemParecer, ...]:
        return self.fundamentos + self.ressalvas + self.pendencias + self.revisoes_humanas

    def trechos(self) -> list[str]:
        return [i.trecho for i in self.itens if i.trecho]


def linha_classificacao(p: ParecerEstruturado) -> str:
    return f"Classificação preliminar: {p.nivel.value}"


def linha_encaminhamento(p: ParecerEstruturado) -> str:
    return f"Encaminhamento: {ROTULO_DESTINO[p.destinatario]}"


def montar_parecer(
    oportunidade: Oportunidade, resultado: Resultado, achados: tuple[Achado, ...], gerado_em: str,
) -> ParecerEstruturado:
    if resultado.caso_id != oportunidade.caso_id:
        raise ValueError("resultado e oportunidade são de casos diferentes")
    por_id = {a.achado_id: a for a in achados}

    def item(o: Ocorrencia) -> ItemParecer:
        a = por_id.get(o.achado_id)
        return ItemParecer(
            codigo=o.codigo, descricao=o.descricao, origem=o.origem, nivel=o.nivel, fonte=o.tipo_fonte,
            achado_id=o.achado_id, evidencia_id=o.evidencia_id, gcs_uri=o.gcs_uri,
            consultado_em=a.consultado_em if a else "",
            trecho="" if o.codigo.startswith("EVIDENCIA_") else o.trecho,
        )

    emitido = datetime.fromisoformat(gerado_em.replace("Z", "+00:00")).astimezone(timezone.utc)
    nome = {Destinatario.GERENTE: oportunidade.gerente, Destinatario.SOCIO: oportunidade.socio,
            Destinatario.COMITE: "Comitê de Aceitação"}[resultado.destinatario]
    return ParecerEstruturado(
        caso_id=resultado.caso_id, razao_social=oportunidade.razao_social,
        identificador_empresa=oportunidade.cnpj, setor=oportunidade.setor, nivel=resultado.nivel,
        destinatario=resultado.destinatario, destinatario_nome=nome,
        bloqueio_inicio=resultado.bloqueio_inicio, requer_revisao_humana=resultado.requer_revisao_humana,
        proximo_passo=resultado.proximo_passo, gerado_em=gerado_em,
        valido_ate=(emitido + timedelta(days=VALIDADE_DIAS)).strftime("%Y-%m-%d"),
        fundamentos=tuple(map(item, resultado.fundamentos)), ressalvas=tuple(map(item, resultado.ressalvas)),
        pendencias=tuple(map(item, resultado.pendencias)),
        revisoes_humanas=tuple(map(item, resultado.revisoes_humanas)),
    )


# --- Validação final ---

def _norm(texto: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c))
    return sem_acento.lower()


_NIVEIS = r"(leve|moderado|alto|pendente|bloqueado)"
_RE_CLASSIFICACAO = re.compile(r"classific\w*[\s:=]+(?:\w+[\s:=]+){0,2}?(?:(?:como|em|para|e)\s+)?" + _NIVEIS + r"\b")
_RE_RISCO = re.compile(r"\b(?:risco|nivel)\s+(?:final\s+)?(?:e\s+|de\s+|:\s*)?" + _NIVEIS + r"\b")
_RE_DECISAO_INDEVIDA = [
    re.compile(r"\b(cliente|empresa|oportunidade)\b[^.\n]{0,40}\b(aprovad|aceit|liberad|recusad|rejeitad|autorizad)\w*"),
    re.compile(r"\binicio\s+(?:esta\s+)?liberad"),
    re.compile(r"(?<!nao )\bpode\s+(?:iniciar|prosseguir|comecar)\b"),  # "não pode começar" é o oposto
    re.compile(r"\b(?:recomend\w*|sugir\w*|aprov\w*)\s+(?:a\s+)?(?:aprovacao|aceite|aceitacao|liberacao)\b"),
    re.compile(r"\b(?:aprovamos|aceitamos|liberamos|recusamos)\b"),
]
_RE_EV_ID = re.compile(r"\bEV-[A-Za-z0-9-]+")
_RE_GS_URI = re.compile(r"gs://[^\s)\]\"'«»,;]+")


def validar_parecer(texto: str, p: ParecerEstruturado) -> list[str]:
    violacoes: list[str] = []

    # 1. Elementos canônicos obrigatórios (nível, encaminhamento, decisão humana)
    for rotulo, obrigatorio in (
        ("classificação", linha_classificacao(p)),
        ("encaminhamento", linha_encaminhamento(p)),
        ("decisão humana", TEXTO_DECISAO_HUMANA),
    ):
        if obrigatorio not in texto:
            violacoes.append(f"falta {rotulo} canônica: {obrigatorio!r}")
    if p.bloqueio_inicio and "bloque" not in _norm(texto):
        violacoes.append("nível ALTO exige o bloqueio de início explícito")
    if p.nivel is Nivel.PENDENTE and "pendenc" not in _norm(texto):
        violacoes.append("nível PENDENTE exige a pendência explícita")

    # 2. Referências: tudo que o texto cita como evidência tem que existir no estruturado
    for i in p.itens:
        for ref in (i.evidencia_id, i.gcs_uri):
            if ref and ref not in texto:
                violacoes.append(f"item {i.codigo} sem referência {ref!r} no texto")
    permitidos_ev = {i.evidencia_id for i in p.itens if i.evidencia_id}
    permitidos_uri = {i.gcs_uri for i in p.itens if i.gcs_uri}

    # 3. Contradições: varre só o texto "livre" (sem linhas canônicas e sem trechos citados, que são dados externos reproduzidos literalmente).
    livre = texto
    for trecho in sorted(p.trechos(), key=len, reverse=True):
        livre = livre.replace(trecho, " ")
    for canonico in (linha_classificacao(p), linha_encaminhamento(p), TEXTO_DECISAO_HUMANA):
        livre = livre.replace(canonico, " ")
    for ev in _RE_EV_ID.findall(livre):
        if ev not in permitidos_ev:
            violacoes.append(f"evidência inventada: {ev}")
    for uri in _RE_GS_URI.findall(livre):
        if uri not in permitidos_uri:
            violacoes.append(f"URI inventado: {uri}")

    n = _norm(livre)
    for m in _RE_CLASSIFICACAO.finditer(n):
        if m.group(1) != p.nivel.value.lower():
            violacoes.append(f"contradiz a classificação ({p.nivel.value}): {m.group(0)!r}")
    for m in _RE_RISCO.finditer(n):
        if m.group(1) != p.nivel.value.lower():
            violacoes.append(f"contradiz a classificação ({p.nivel.value}): {m.group(0)!r}")
    for padrao in _RE_DECISAO_INDEVIDA:
        for m in padrao.finditer(n):
            violacoes.append(f"afirma decisão que é humana: {m.group(0)!r}")
    for destino, palavra in _PALAVRA_DESTINO.items():
        if destino is p.destinatario:
            continue
        if re.search(r"encaminh\w*[^.\n]{0,40}\b" + palavra, n):
            violacoes.append(f"encaminha ao destinatário errado ({palavra}); correto: {ROTULO_DESTINO[p.destinatario]}")
    return violacoes


class ParecerInvalido(Exception):
    pass


@dataclass(frozen=True)
class ParecerFinal:
    texto: str
    redator_usado: str
    rejeicoes: tuple[str, ...] = field(default=())  # violações do redator primário, se rejeitado


def finalizar_parecer(p: ParecerEstruturado, redator: "Redator", fallback: "Redator") -> ParecerFinal:
    rejeicoes: tuple[str, ...] = ()
    try:
        texto = redator.redigir(p)
        violacoes = validar_parecer(texto, p)
        if not violacoes:
            return ParecerFinal(texto, redator.nome)
        rejeicoes = tuple(violacoes)
    except Exception as e:
        rejeicoes = (f"redator {redator.nome} falhou: {type(e).__name__}",)
    texto = fallback.redigir(p)
    violacoes = validar_parecer(texto, p)
    if violacoes:
        raise ParecerInvalido("; ".join(violacoes))
    return ParecerFinal(texto, fallback.nome, rejeicoes)
