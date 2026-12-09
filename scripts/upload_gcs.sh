#!/usr/bin/env bash
set -euo pipefail

BUCKET="${BUCKET:-kyc-triagem-demo}"
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREP="${PREPARADO:-$RAIZ/saida/gcp/dados}"  # saída de preparar_gcp.py (URIs com o seu bucket)
MANIFESTO="$PREP/manifesto_evidencias.json"

gcloud storage buckets describe "gs://$BUCKET" >/dev/null 2>&1 || \
  gcloud storage buckets create "gs://$BUCKET" --uniform-bucket-level-access --public-access-prevention --location="${LOCAL:-southamerica-east1}"

# CSVs para a carga no BigQuery (sql/bigquery/02_carga.sql)
gcloud storage cp "$PREP/oportunidades.csv" "$PREP/achados.csv" "gs://$BUCKET/dados/"

# Evidências: o sha256 REGISTRADO (do manifesto) vira metadado customizado do objeto.
# A referência quebrada de CL-007 não tem objeto nem entrada no manifesto: não é enviada, de propósito.
python3 - "$MANIFESTO" <<'PY' | while IFS=$'\t' read -r uri sha; do
import json, sys
for uri, reg in json.load(open(sys.argv[1], encoding="utf-8")).items():
    print(uri, reg["sha256"], sep="\t")
PY
  rel="${uri#gs://$BUCKET/}"
  arquivo="$RAIZ/data/gcs_local/$rel"
  if [[ ! -f "$arquivo" ]]; then
    echo "pulando (inexistente de propósito): $rel"
    continue
  fi
  gcloud storage cp "$arquivo" "gs://$BUCKET/$rel" --custom-metadata="sha256=$sha"
done
echo "Concluído. Conceda à service account do agente o papel customizado só com storage.objects.get (com IAM Condition de prefixo evidencias/; objectViewer inclui list) - à service account do agente."
