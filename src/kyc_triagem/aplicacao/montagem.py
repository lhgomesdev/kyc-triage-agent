from __future__ import annotations

import os
from pathlib import Path

from ..dominio.modelos import BUCKET_PADRAO
from .integridade import carregar_manifesto
from ..adaptadores.evidencias import LocalEvidenciaStore
from ..adaptadores.sec_mock import SecMock
from ..adaptadores.redator import RedatorTemplate
from ..adaptadores.dados import DATASET_PADRAO, SQLiteDadosRepo
from .registro import RegistroEncaminhamentos
from .servico import ServicoTriagem, agora_utc


def _backend_gcp():
    """BigQuery + GCS reais. Se KYC_SA estiver definido, age como essa service account (menor privilégio)."""
    from ..adaptadores.evidencias import GcsEvidenciaStore
    from ..adaptadores.dados import BigQueryDadosRepo
    projeto, bucket = os.environ.get("GCP_PROJECT"), os.environ.get("GCS_BUCKET")
    if not projeto or not bucket:
        raise SystemExit("erro: defina GCP_PROJECT e GCS_BUCKET para o backend gcp")
    import google.auth
    credenciais, _ = google.auth.default()
    sa = os.environ.get("KYC_SA")
    if sa:
        from google.auth import impersonated_credentials
        credenciais = impersonated_credentials.Credentials(
            source_credentials=credenciais, target_principal=sa, lifetime=3600,
            target_scopes=["https://www.googleapis.com/auth/cloud-platform"])
    from google.cloud import bigquery, storage
    bq = bigquery.Client(project=projeto, credentials=credenciais,
                         location=os.environ.get("BQ_LOCATION", "southamerica-east1"))
    repo = BigQueryDadosRepo(projeto, os.environ.get("BQ_DATASET", DATASET_PADRAO), cliente=bq, _bq=bigquery)
    store = GcsEvidenciaStore(bucket, cliente=storage.Client(project=projeto, credentials=credenciais))
    return repo, store, bucket


def criar_servico(backend: str, dados: Path, redator=None, saida: Path | None = None, agora: str | None = None):
    """Monta o ServicoTriagem. backend: 'local' (SQLite + pasta) ou 'gcp' (BigQuery + GCS)."""
    dados = Path(dados)
    registro = RegistroEncaminhamentos(saida / "encaminhamentos.jsonl" if saida else None)
    if backend == "gcp":
        repo, store, bucket = _backend_gcp()
    else:
        repo, store, bucket = SQLiteDadosRepo.de_csv(dados), LocalEvidenciaStore(dados / "gcs_local"), BUCKET_PADRAO
    return ServicoTriagem(
        repo, store, carregar_manifesto(dados / "manifesto_evidencias.json"), registro,
        bucket=bucket, redator=redator or RedatorTemplate(), fallback=RedatorTemplate(),
        agora=(lambda: agora) if agora else agora_utc, sec=SecMock.de_json(dados / "sec-mock.json"),
    )
