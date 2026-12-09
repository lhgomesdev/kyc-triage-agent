from __future__ import annotations

import os

from ..adaptadores.redator import MODELO_PADRAO
from ..aplicacao.servico import ServicoTriagem
from .instrucoes import INSTRUCAO
from .tools import criar_tools

APP = "kyc_triagem"


def criar_agente(servico: ServicoTriagem, modelo=None):
    from google.adk.agents import Agent
    return Agent(
        name="triagem_kyc",
        model=modelo or os.environ.get("GEMINI_MODEL", MODELO_PADRAO),
        description="Triagem KYC/AML com tools fixas; classificação determinística.",
        instruction=INSTRUCAO,
        tools=criar_tools(servico),
    )


async def executar(servico: ServicoTriagem, caso_id: str, modelo=None) -> str:
    from google.adk.runners import InMemoryRunner
    from google.genai import types

    runner = InMemoryRunner(agent=criar_agente(servico, modelo), app_name=APP)
    sessao = await runner.session_service.create_session(app_name=APP, user_id="triagem")
    mensagem = types.Content(role="user", parts=[types.Part(text=f"Faça a triagem do caso {caso_id}.")])
    texto = ""
    async for evento in runner.run_async(user_id="triagem", session_id=sessao.id, new_message=mensagem):
        if evento.is_final_response() and evento.content and evento.content.parts:
            texto = "".join(p.text or "" for p in evento.content.parts)
    return texto
