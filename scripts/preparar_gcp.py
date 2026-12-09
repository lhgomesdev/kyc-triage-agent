from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
BUCKET_ORIGINAL = "kyc-triagem-demo"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--projeto", required=True)
    p.add_argument("--bucket", required=True)
    p.add_argument("--saida", type=Path, default=RAIZ / "saida" / "gcp")
    a = p.parse_args()

    dados, sql = a.saida / "dados", a.saida / "sql"
    for pasta in (dados, sql):
        shutil.rmtree(pasta, ignore_errors=True)
        pasta.mkdir(parents=True)

    for nome in ("oportunidades.csv", "achados.csv"):
        texto = (RAIZ / "data" / nome).read_text(encoding="utf-8")
        (dados / nome).write_text(texto.replace(f"gs://{BUCKET_ORIGINAL}/", f"gs://{a.bucket}/"), encoding="utf-8")

    manifesto = json.loads((RAIZ / "data" / "manifesto_evidencias.json").read_text(encoding="utf-8"))
    novo = {k.replace(f"gs://{BUCKET_ORIGINAL}/", f"gs://{a.bucket}/"): v for k, v in manifesto.items()}
    (dados / "manifesto_evidencias.json").write_text(json.dumps(novo, indent=2, ensure_ascii=False), encoding="utf-8")

    for nome in ("sec-mock.json", "listas-sinteticas.json"):
        if (RAIZ / "data" / nome).exists():
            shutil.copy(RAIZ / "data" / nome, dados / nome)

    for arq in sorted((RAIZ / "sql" / "bigquery").glob("*.sql")):
        texto = arq.read_text(encoding="utf-8").replace("SEU_PROJETO", a.projeto)
        (sql / arq.name).write_text(texto.replace(BUCKET_ORIGINAL, a.bucket), encoding="utf-8")
    print(f"ok: {dados} e {sql}")


if __name__ == "__main__":
    main()
