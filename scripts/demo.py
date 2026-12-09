import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from kyc_triagem.cli import main

CASOS = [f"CL-{i:03d}" for i in range(1, 13)]

if __name__ == "__main__":
    shutil.rmtree(RAIZ / "saida", ignore_errors=True)
    codigo = main([*CASOS, "--dados", str(RAIZ / "data"), "--saida", str(RAIZ / "saida"), "--metricas"])
    print("\nPareceres em saida/pareceres/ · encaminhamentos em saida/encaminhamentos.jsonl")
    sys.exit(codigo)
