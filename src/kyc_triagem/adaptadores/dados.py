from __future__ import annotations

import csv
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from ..dominio.modelos import Achado, Oportunidade
from ..dominio.portas import DadosRepo


_DDL = """
CREATE TABLE oportunidades (
  caso_id TEXT PRIMARY KEY, cnpj TEXT, razao_social TEXT, setor TEXT, situacao TEXT,
  beneficiario_final_identificado INTEGER, servicos TEXT, linha_de_servico TEXT,
  valor_estimado TEXT, gerente TEXT, socio TEXT
);
CREATE TABLE achados (
  caso_id TEXT, achado_id TEXT PRIMARY KEY, tipo_fonte TEXT, status_consulta TEXT,
  nivel_achado TEXT, consultado_em TEXT, trecho TEXT, evidencia_id TEXT, gcs_uri TEXT
);
CREATE INDEX idx_achados_caso ON achados (caso_id);
"""

_SQLITE_SQL_OPORTUNIDADE = "SELECT * FROM oportunidades WHERE caso_id = :caso_id"
_SQLITE_SQL_ACHADOS = "SELECT * FROM achados WHERE caso_id = :caso_id ORDER BY tipo_fonte, achado_id"


class SQLiteDadosRepo(DadosRepo):
    def __init__(self, conexao: sqlite3.Connection):
        self._con = conexao
        self._con.row_factory = sqlite3.Row

    @classmethod
    def de_csv(cls, pasta_dados: Path) -> "SQLiteDadosRepo":
        con = sqlite3.connect(":memory:")
        con.executescript(_DDL)
        for tabela in ("oportunidades", "achados"):
            with (Path(pasta_dados) / f"{tabela}.csv").open(encoding="utf-8", newline="") as f:
                linhas = list(csv.DictReader(f))
            colunas = list(linhas[0])
            if tabela == "oportunidades":
                for r in linhas:
                    r["beneficiario_final_identificado"] = int(r["beneficiario_final_identificado"] == "true")
            con.executemany(
                f"INSERT INTO {tabela} ({', '.join(colunas)}) VALUES ({', '.join(':' + c for c in colunas)})",
                linhas,
            )
        con.commit()
        return cls(con)

    def _buscar_oportunidade(self, caso_id: str) -> Oportunidade | None:
        r = self._con.execute(_SQLITE_SQL_OPORTUNIDADE, {"caso_id": caso_id}).fetchone()
        if r is None:
            return None
        d = dict(r)
        d["beneficiario_final_identificado"] = bool(d["beneficiario_final_identificado"])
        return Oportunidade(**d)

    def _buscar_achados(self, caso_id: str) -> list[Achado]:
        return [Achado(**{k: (v or "") for k, v in dict(r).items()})
                for r in self._con.execute(_SQLITE_SQL_ACHADOS, {"caso_id": caso_id})]


_IDENT = re.compile(r"[A-Za-z0-9_-]{1,64}")
DATASET_PADRAO = "kyc_demo"
_LIMITE_BYTES = 20 * 1024 * 1024  # teto de custo por consulta (20 MiB; o BigQuery cobra no mínimo 10 MiB)

_BQ_SQL_OPORTUNIDADE = """
SELECT caso_id, cnpj, razao_social, setor, situacao, beneficiario_final_identificado,
       servicos, linha_de_servico, valor_estimado, gerente, socio
FROM `{ref}.oportunidades`
WHERE caso_id = @caso_id
"""
_BQ_SQL_ACHADOS = """
SELECT caso_id, achado_id, tipo_fonte, status_consulta, nivel_achado, consultado_em,
       trecho, evidencia_id, gcs_uri
FROM `{ref}.v_achados_caso`
WHERE caso_id = @caso_id
ORDER BY tipo_fonte, achado_id
"""


def _texto(valor) -> str:
    if valor is None:
        return ""
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%dT%H:%M:%SZ")
    return str(valor)


class BigQueryDadosRepo(DadosRepo):
    def __init__(self, projeto: str, dataset: str = DATASET_PADRAO, cliente=None, _bq=None):
        for nome, valor in (("projeto", projeto), ("dataset", dataset)):
            if not _IDENT.fullmatch(valor):
                raise ValueError(f"{nome} inválido: {valor!r}")
        self._ref = f"{projeto}.{dataset}"
        if cliente is None or _bq is None:
            from google.cloud import bigquery as _bq_real
            _bq = _bq or _bq_real
            cliente = cliente or _bq_real.Client(project=projeto)
        self._cliente, self._bq = cliente, _bq

    def _consultar(self, sql: str, caso_id: str):
        config = self._bq.QueryJobConfig(
            query_parameters=[self._bq.ScalarQueryParameter("caso_id", "STRING", caso_id)],
            maximum_bytes_billed=_LIMITE_BYTES,
        )
        return list(self._cliente.query(sql.format(ref=self._ref), job_config=config).result())

    def _buscar_oportunidade(self, caso_id: str) -> Oportunidade | None:
        linhas = self._consultar(_BQ_SQL_OPORTUNIDADE, caso_id)
        if not linhas:
            return None
        d = {k: linhas[0][k] for k in Oportunidade.__dataclass_fields__}
        d["beneficiario_final_identificado"] = bool(d["beneficiario_final_identificado"])
        return Oportunidade(**{k: (v if isinstance(v, bool) else _texto(v)) for k, v in d.items()})

    def _buscar_achados(self, caso_id: str) -> list[Achado]:
        return [Achado(**{k: _texto(r[k]) for k in Achado.__dataclass_fields__})
                for r in self._consultar(_BQ_SQL_ACHADOS, caso_id)]
