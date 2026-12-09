"""Agente de triagem KYC/AML para o `adk web`.

Uso (na raiz do projeto):  adk web adk_web
Configuração por variáveis de ambiente (lidas do .env da raiz):
  KYC_BACKEND = local (padrão) | gcp      KYC_DADOS = pasta de dados (padrão: data)
  KYC_REDATOR = template (padrão) | gemini
"""
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "src"))

from dotenv import load_dotenv

load_dotenv(RAIZ / ".env")

from kyc_triagem.agente_adk.agente import criar_agente
from kyc_triagem.aplicacao.montagem import criar_servico
from kyc_triagem.adaptadores.redator import RedatorGemini
from kyc_triagem.adaptadores.redator import RedatorTemplate

_backend = os.environ.get("KYC_BACKEND", "local")
_dados = Path(os.environ.get("KYC_DADOS", "saida/gcp/dados" if _backend == "gcp" else "data"))
if not _dados.is_absolute():
    _dados = RAIZ / _dados
_redator = RedatorGemini() if os.environ.get("KYC_REDATOR") == "gemini" else RedatorTemplate()

root_agent = criar_agente(criar_servico(_backend, _dados, _redator, saida=RAIZ / "saida" / "adk_web"))
