from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

BUCKET_PADRAO = "kyc-triagem-demo"


class Nivel(str, Enum):
    LEVE = "LEVE"
    MODERADO = "MODERADO"
    ALTO = "ALTO"
    PENDENTE = "PENDENTE"  # não é um nível de risco: é "ainda não dá para concluir"
    BLOQUEADO = "BLOQUEADO"  # recusa de escopo (SEC): anterior à triagem, não é nível de risco


class Destinatario(str, Enum):
    GERENTE = "GERENTE"
    SOCIO = "SOCIO"
    COMITE = "COMITE"


class EstadoEvidencia(str, Enum):
    OK = "OK"
    INEXISTENTE = "INEXISTENTE"
    SEM_ACESSO = "SEM_ACESSO"
    ALTERADA = "ALTERADA"
    INCONSISTENTE = "INCONSISTENTE"


@dataclass(frozen=True)
class Oportunidade:
    caso_id: str
    cnpj: str
    razao_social: str
    setor: str
    situacao: str
    beneficiario_final_identificado: bool
    servicos: str
    linha_de_servico: str
    valor_estimado: str  # NUMERIC no BigQuery
    gerente: str
    socio: str


@dataclass(frozen=True)
class Achado:
    caso_id: str
    achado_id: str
    tipo_fonte: str
    status_consulta: str
    nivel_achado: str
    consultado_em: str
    trecho: str
    evidencia_id: str
    gcs_uri: str


@dataclass(frozen=True)
class Permissibilidade:
    status: str
    restricoes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Ocorrencia:
    codigo: str
    descricao: str
    origem: str
    nivel: str = ""
    tipo_fonte: str = ""
    achado_id: str = ""
    evidencia_id: str = ""
    gcs_uri: str = ""
    trecho: str = ""


@dataclass(frozen=True)
class Resultado:
    caso_id: str
    nivel: Nivel
    nivel_sustentado: Nivel
    destinatario: Destinatario
    bloqueio_inicio: bool
    requer_revisao_humana: bool
    proximo_passo: str
    fundamentos: tuple[Ocorrencia, ...]
    ressalvas: tuple[Ocorrencia, ...]
    pendencias: tuple[Ocorrencia, ...]
    revisoes_humanas: tuple[Ocorrencia, ...]
