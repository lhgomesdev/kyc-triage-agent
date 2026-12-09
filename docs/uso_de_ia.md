# Uso de IA, bibliotecas, modelos e serviços

Como a IA entrou no desenvolvimento e no produto.

## Assistentes de IA

- **Claude Code** (CLI da Anthropic, modelo **Claude Sonnet 5.5**) como assistente de programação,
  usado para acelerar a implementação, uma etapa por vez.
- **Minhas decisões e contribuições:**
  - Escrevi o briefing do projeto com os princípios de arquitetura que guiam tudo:
    classificação 100% determinística em Python puro, LLM só redigindo, sem SQL livre, sem acesso
    indiscriminado ao bucket, "ausência de resposta não é ausência de achado" e menor privilégio.
  - Defini o processo de trabalho: uma etapa por vez, com explicação, parando até eu liberar a próxima.
  - Decidi o escopo das exceções (homônimo, referência quebrada, resposta ausente, evidência inconsistente) e a estratégia
    de rodar tudo localmente, com a mesma interface e duas implementações (SQLite/pasta local e
    BigQuery/GCS), por não ter conta GCP.
  - Resolvi as ambiguidades da política, como o tratamento do homônimo e do cadastro não ativo, alinhando-as
    aos resultados esperados dos casos de referência, e declarei as leituras que adotei.
  - Endureci a instrução do agente ADK contra jailbreak e prompt injection.
  - Trouxe experiência prévia com Google ADK (uso no dia a dia), Vertex AI e BigQuery, que guiou as
    escolhas de interface: tools fixas que só recebem `caso_id`, `DadosRepo` e `EvidenciaStore` com
    duas implementações, consultas parametrizadas e papéis de IAM mínimos.
- **Revisão e verificação:** revisei o código de cada etapa antes de liberar a seguinte, executei por
  conta própria a suíte de testes e a demo (`scripts/demo.py`) e conferi os pareceres gerados para os
  doze casos.
- **Dados:** os dados sintéticos (empresas, pessoas, sanções, processos, evidências, SEC mock) são
  100% fictícios, organizados com um prefixo por caso e com os hashes de integridade registrados no
  manifesto. A base de casos veio de um conjunto sintético de terceiros, e não sei se houve uso de IA na
  geração dele.
- BigQuery, GCS, Gemini e IAM foram executados de verdade em 11/10/2026; o que ficou só documentado (Audit Logs e alertas, SEC e CRM reais) está declarado no README.

## Modelos de linguagem usados **pelo produto**

| Modelo | Papel | Situação |
|---|---|---|
| Nenhum (padrão) | `RedatorTemplate` escreve o parecer por template, sem LLM | **Usado** na demo e nos testes |
| Gemini (`gemini-3.5-flash`, configurável por `GEMINI_MODEL`) via Google AI Studio | `RedatorGemini` e agente ADK, opcionais | **Executado** em 11/10/2026 (12 casos + agente ADK) |

O LLM nunca decide nível, encaminhamento nem liberação.

## Bibliotecas

| Biblioteca | Versão | Uso | Situação |
|---|---|---|---|
| Biblioteca padrão do Python (`sqlite3`, `csv`, `json`, `hashlib`, `re`, `dataclasses`, `pathlib`, `argparse`) | Python 3.14 (requer ≥ 3.11) | Núcleo da solução | Usada |
| `pytest` | 8.3.4 | Testes | Usada |
| `google-adk` | 2.11.0 | Agente ADK (opcional) | Montagem e laço de tools verificados com um LLM scriptado nos testes; **executada com o Gemini real** em 11/10/2026 (CLI `--adk` no CL-002 e `adk web`) |
| `google-genai` | 2.29.0 (dependência do ADK) | Cliente do Gemini (opcional) | **Executada** com o Gemini real (AI Studio) |
| `google-cloud-bigquery` | instalada (opcional) | `BigQueryDadosRepo` | **Executada** no GCP |
| `google-cloud-storage` | instalada (opcional) | `GcsEvidenciaStore` | **Executada** no GCP |
| `uv` | — | Criação do ambiente virtual | Ferramenta de desenvolvimento |

## Serviços

| Serviço | Situação |
|---|---|
| BigQuery | **Usado** (DDL, carga, view e consultas parametrizadas executados) |
| Cloud Storage | **Usado** (bucket, `upload_gcs.sh` e leitura das evidências executados) |
| Gemini (Google AI Studio) | **Usado** nos 12 casos e no agente ADK; o crédito pré-pago acabou e o `RedatorTemplate` assumiu como fallback |
| Vertex AI | **Não usado** (o Gemini foi chamado via chave do AI Studio) |
| IAM, Audit Logs | IAM **aplicado**; Audit Logs **documentados**, não configurados |
| GitHub / Internet | Não necessários para rodar |

Nenhum dado real, credencial ou chave está no repositório.
