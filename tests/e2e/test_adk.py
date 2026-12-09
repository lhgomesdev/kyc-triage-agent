import asyncio

import pytest

pytest.importorskip("google.adk")

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from tests.aplicacao.test_agente import criar_servico
from kyc_triagem.agente_adk.agente import criar_agente, executar
from kyc_triagem.aplicacao.registro import RegistroEncaminhamentos


class LlmScriptado(BaseLlm):
    model: str = "scriptado"
    caso: str = "CL-003"
    chamadas_vistas: list = []

    @classmethod
    def supported_models(cls):
        return ["scriptado"]

    async def generate_content_async(self, llm_request, stream=False):
        respostas = [p.function_response for c in llm_request.contents for p in (c.parts or []) if p.function_response]
        roteiro = [("get_caso", {"caso_id": self.caso}), ("get_achados", {"caso_id": self.caso}),
                   ("verificar_evidencia", {"caso_id": self.caso, "achado_id": {"CL-001": "A-SAN", "CL-003": "C-SAN"}[self.caso]}),
                   ("classificar", {"caso_id": self.caso}), ("emitir_parecer", {"caso_id": self.caso}),
                   ("registrar_encaminhamento", {"caso_id": self.caso})]
        if len(respostas) < len(roteiro):
            nome, args = roteiro[len(respostas)]
            parte = types.Part(function_call=types.FunctionCall(name=nome, args=args))
        else:
            parecer = next(r.response["parecer"] for r in respostas if r.name == "emitir_parecer")
            parte = types.Part(text=parecer + "\nEncaminhamento registrado.")
        yield LlmResponse(content=types.Content(role="model", parts=[parte]))


def test_agente_expoe_exatamente_as_tools_fixas():
    agente = criar_agente(criar_servico(), modelo=LlmScriptado())
    nomes = {getattr(t, "__name__", None) or getattr(t, "name", None) for t in agente.tools}
    assert nomes == {"get_caso", "get_achados", "verificar_evidencia", "classificar",
                     "emitir_parecer", "registrar_encaminhamento"}


@pytest.mark.parametrize("caso, nivel", [("CL-003", "ALTO"), ("CL-001", "LEVE")])
def test_laco_de_tools_do_adk_termina_no_parecer_validado(caso, nivel):
    registro = RegistroEncaminhamentos()
    texto = asyncio.run(executar(criar_servico(registro), caso, modelo=LlmScriptado(caso=caso)))
    assert f"Classificação preliminar: {nivel}" in texto
    assert "exclusivamente humana" in texto
    (enc,) = registro.todos()
    assert (enc.caso_id, enc.nivel, enc.status) == (caso, nivel, "AGUARDANDO_DECISAO_HUMANA")
