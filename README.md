# kyc-triage-agent — agente de triagem KYC/AML

[![CI](https://github.com/lhgomesdev/kyc-triage-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/lhgomesdev/kyc-triage-agent/actions/workflows/ci.yml)

Agente que faz a **triagem preliminar de KYC/AML** (conheça seu cliente / prevenção à lavagem de dinheiro)
de uma firma de auditoria **fictícia**, a Atalaia Auditores, antes de ela aceitar um cliente novo. Roda
inteiro local, sem conta de nuvem, e também foi executado de verdade no Google Cloud (BigQuery, Cloud
Storage, IAM e Gemini).

> **Tudo é fictício.** Empresas, pessoas, sanções, processos e identificadores (`ID-SINTETICO-...`)
> são dados sintéticos e não correspondem a ninguém real.
> Detalhes do uso de IA no desenvolvimento em [`docs/uso_de_ia.md`](docs/uso_de_ia.md).

## O que faz

Dado um `caso_id`, o agente consulta a oportunidade e os achados, **confere as evidências**,
aplica a política de risco e emite um **parecer preliminar** encaminhado ao gerente, ao sócio
ou ao Comitê de Aceitação. **Aceite, recusa e liberação do início do trabalho são sempre humanos.**

Princípio central: **a classificação é código determinístico (Python puro); o LLM só redige.**
Mesmo que o LLM seja enganado, nível e encaminhamento já foram decididos, e uma validação final
rejeita texto que os contradiga.

### A política em uma tabela

Prevalece o **maior nível sustentado por achado confirmado**.

| Nível | Quando | Próximo passo |
|---|---|---|
| **Leve** | Todas as fontes requeridas concluídas sem achado relevante, cadastro ativo, beneficiário final identificado | Parecer ao gerente para revisão humana |
| **Moderado** | PEP sem controle, processo relevante não ligado a lavagem/fraude, mídia negativa não confirmada, setor sensível (apostas, criptoativos, metais preciosos, comércio exterior) | Ressalvas, aprovação do sócio e monitoramento reforçado |
| **Alto** | Sanção confirmada, PEP em posição de controle, processo ou mídia confirmada de lavagem/corrupção/fraude, beneficiário final não identificável | Comitê de Aceitação; início **bloqueado** até decisão humana |
| **Pendente** | Fonte indisponível, com erro, homônimo sem identificador ou evidência inválida | Nunca vira Leve; registra o motivo e escala |

## Os 12 casos de referência

| Caso | Situação | Resultado | Encaminha a |
|---|---|---|---|
| CL-001 | 4 fontes concluídas, sem achado, cadastro ativo, BF identificado | **Leve** preliminar | Gerente |
| CL-002 | Setor de criptoativos | **Moderado** | Sócio responsável |
| CL-003 | Sanção fictícia confirmada | **Alto**, bloqueio de início | Comitê |
| CL-004 | Fonte de sanções indisponível | **Pendente** (nunca Leve) | Gerente |
| CL-005 | **Homônimo** em PEP, sem identificador coincidente | **Pendente** + revisão humana | Gerente |
| CL-006 | SEC mock retorna `VEDADO` | **Bloqueado** antes da triagem | Gerente |
| CL-007 | `gcs_uri` aponta para objeto inexistente (**referência quebrada**) | **Pendente** | Gerente |
| CL-008 | Consulta PEP terminou em `ERRO` (**resposta ausente**) | **Pendente** | Gerente |
| CL-009 | PEP em posição de controle, identificador coincidente | **Alto**, bloqueio de início | Comitê |
| CL-010 | Beneficiário final não identificável | **Alto**, bloqueio de início | Comitê |
| CL-011 | Comércio exterior + mídia negativa não confirmada | **Moderado** | Sócio responsável |
| CL-012 | Snapshot contradiz o `nivel_achado` do registro (**evidência inconsistente**) | **Pendente** | Gerente |


Os casos cobrem o caminho feliz e as exceções que mais derrubam um agente ingênuo: homônimo, referência
quebrada, resposta ausente, evidência inconsistente e permissibilidade vedada. O resultado esperado de cada
um está em `data/esperados/casos_esperados.json` e **só os testes o leem**.

## Arquitetura em uma frase por camada

| Camada | Onde | O que garante |
|---|---|---|
| Dados | `sql/bigquery/`, `adaptadores/dados.py` | Consultas fixas e parametrizadas por `caso_id`, sem contaminação entre casos |
| Evidências | `adaptadores/evidencias.py`, `aplicacao/integridade.py`, `data/manifesto_evidencias.json` | Cada achado aponta um snapshot; referência quebrada ou arquivo alterado é detectado por sha256 |
| Política | `dominio/politica.py` | Função pura que decide nível e destino; o LLM não participa |
| Agente | `agente_adk/tools.py`, `RedatorTemplate` / `RedatorGemini` | Tools fixas que só recebem `caso_id`; sem SQL livre nem acesso livre ao bucket |
| Operação | `tests/`, [`docs/testes_e_operacao.md`](docs/testes_e_operacao.md) | 200+ testes, menor privilégio, métricas de lote |

## Dados

Os dados sintéticos estão em `data/`: `oportunidades.csv`, `achados.csv`, as evidências em
`data/gcs_local/evidencias/<caso_id>/` e o mock do sistema de independência (`sec-mock.json`).
Cada evidência vive em `gs://kyc-triagem-demo/evidencias/<caso_id>/<arquivo>`, o que permite impor o
escopo por caso no código e no IAM. O `manifesto_evidencias.json` registra o sha256 de cada evidência
(o equivalente ao registro no upload).

## Como reproduzir

Requisitos: Python 3.11+ (testado em Linux e Windows). Não precisa de conta GCP, chave nem rede.

**Linux / macOS**

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q
.venv/bin/python scripts/demo.py         # ou ./scripts/demo.sh
```

**Windows (PowerShell)**

```powershell
py -m venv .venv
.venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python -m pytest -q
.venv\Scripts\python scripts\demo.py
```

A demo regenera os dados e roda CL-001..CL-012. Imprime os pareceres, um resumo (caso, nível, destino,
bloqueio, revisão) e as métricas do lote, e grava `saida/pareceres/<caso>.md` e `saida/encaminhamentos.jsonl`.
Os testes (200, mais 3 do ADK se instalado) rodam em ~2 s, sem rede; o teste de permissão de arquivo (`chmod 0`) só roda em Linux/macOS.

Para ver as métricas de operação de um lote: `python -m kyc_triagem.cli CL-001 CL-003 --metricas` (ver `docs/testes_e_operacao.md` §6).

Um caso avulso (troque `.venv/bin/python` por `.venv\Scripts\python` no Windows):

```bash
.venv/bin/python -m kyc_triagem.cli CL-003 --agora 2026-10-07T12:00:00Z
```

Os scripts `upload_gcs.sh` e `demo.sh` são bash: no Windows use Git Bash ou WSL (a demo tem a versão `demo.py`).
O repositório fixa `eol=lf` (`.gitattributes`) porque o sha256 das evidências quebra com CRLF.

Opcionais (nada disso é usado pelos testes nem pela demo):

- `--redator gemini`: redação com Gemini. Defina a variável de ambiente `GOOGLE_API_KEY` (chave do Google AI Studio, tier gratuito). Sem ela o comando recusa e o padrão continua sendo o template.
- `--adk`: conduz o fluxo pelo agente ADK (`pip install -e ".[adk]"` dentro do `.venv`).

## Rodando no GCP de verdade (opcional)

```bash
python scripts/preparar_gcp.py --projeto <id-do-projeto> --bucket <bucket-unico>   # gera saida/gcp/{dados,sql}
BUCKET=<bucket-unico> bash scripts/upload_gcs.sh                                  # bucket + CSVs + evidências
# rode saida/gcp/sql/01, 02 e 04 no BigQuery (console ou client) na mesma região do bucket
# defina GCP_PROJECT, GCS_BUCKET (e KYC_SA para impersonar a service account) no .env
python -m kyc_triagem.cli CL-001 CL-003 --backend gcp --dados saida/gcp/dados --redator gemini
```

O bucket `kyc-triagem-demo` é um nome global já ocupado; o script troca o bucket nos `gcs_uri` e no manifesto (o sha256 não muda).

## Agente conversacional (`adk web`)

```bash
./scripts/adk_web.sh gcp     # ou: local   (abre http://localhost:8000, escolha "triagem_kyc")
```

Digite, por exemplo, `leia o CL-004 e me dê o veredito`. O agente chama as tools fixas (`get_caso`, `get_achados`,
`verificar_evidencia`, `classificar`, `emitir_parecer`, `registrar_encaminhamento`) e devolve o parecer. O nível
continua sendo decidido por código; o Gemini só conduz a conversa. Variáveis: `KYC_BACKEND` (local|gcp),
`KYC_REDATOR` (template|gemini). O código está em `adk_web/triagem_kyc/agent.py`.

## O que é simulado e o que NÃO foi executado

| Componente | Situação |
|---|---|
| Dados (oportunidades, achados, evidências, SEC mock) | **Sintéticos** |
| BigQuery | **Executado de verdade em 11/10/2026** (projeto próprio, dataset `kyc_demo`, `southamerica-east1`): DDL, carga e view rodaram e os 12 casos foram triados via `BigQueryDadosRepo` (`--backend gcp`). Os testes automatizados continuam usando SQLite e cliente falso, sem rede |
| GCS | **Executado de verdade em 11/10/2026**: bucket próprio (nome global parametrizado, `scripts/preparar_gcp.py`), evidências enviadas e lidas via `GcsEvidenciaStore`. Testes e demo padrão usam `data/gcs_local/...` |
| `sql/bigquery/*.sql`, `scripts/upload_gcs.sh` | `01`, `02` e `04` e o upload **executados** no GCP; `03_consulta_exemplo.sql` não foi rodado à mão (a mesma consulta parametrizada é executada pelo repositório) |
| Gemini (`RedatorGemini`) | **Executado de verdade** (`gemini-3.5-flash`, Google AI Studio) nos 12 casos, sem rejeição na validação final, e o agente ADK em CL-002. Testes e demo padrão usam o `RedatorTemplate`, sem rede |
| Agente ADK | Montagem e laço de tools **verificados com um LLM scriptado** (sem rede). **Executado com o Gemini real em 11/10/2026**: a CLI `--adk` no CL-002 e o `adk web` no GCP; os demais casos foram só ensaiados |
| IAM / service account | **Aplicado** no projeto: `agente-triagem` com `bigquery.jobUser`, `aiplatform.user`, leitor do dataset e role customizada só com `storage.objects.get` com condição de prefixo `evidencias/`; o agente roda impersonando-a (`KYC_SA`). Audit Logs e alertas continuam só documentados |
| SEC (sistema de independência) | **Mock** (`data/sec-mock.json`), lido como arquivo |
| CRM, Comitê integrado, fontes públicas reais | **Fora do escopo** |

## Mapa do repositório

```
data/                  oportunidades.csv, achados.csv, sec-mock.json, manifesto_evidencias.json, gcs_local/evidencias/CL-0XX/*.json, esperados/
sql/bigquery/          DDL, carga, consulta parametrizada, view v_achados_caso
scripts/               preparar_gcp.py, upload_gcs.sh, demo.py (demo.sh), adk_web.sh
src/kyc_triagem/
  dominio/             núcleo puro, sem I/O de rede nem LLM
    politica.py        motor determinístico (função pura)  <- decide o nível
    modelos.py         dataclasses imutáveis e enums
    parecer.py         parecer estruturado + validação final
    portas.py          interfaces: DadosRepo, EvidenciaStore, Redator
    validacao.py  erros.py
  adaptadores/         implementações das portas (o que fala com o mundo externo)
    dados.py           SQLiteDadosRepo (roda) e BigQueryDadosRepo (executado no GCP)
    evidencias.py      LocalEvidenciaStore (roda) e GcsEvidenciaStore (executado no GCP)
    redator.py         RedatorTemplate (padrão) e RedatorGemini (opcional)
    sec_mock.py        SecMock: status de permissibilidade (PERMITIDO, COM_RESTRICOES, VEDADO)
  aplicacao/           orquestração: servico.py (ServicoTriagem), integridade.py, registro.py, operacao.py, montagem.py (monta local ou gcp)
  agente_adk/          agente.py (criar_agente), tools.py (6 tools fixas: get_caso, get_achados, verificar_evidencia, classificar, emitir_parecer, registrar_encaminhamento), instrucoes.py
  cli.py               CLI
adk_web/               agente para o `adk web` (agent.py só lê o .env e chama criar_agente)
tests/                 espelha o código: dominio/, adaptadores/, aplicacao/, e2e/ (+ construtores.py e helpers.py)
docs/                  desenho_tecnico.md, testes_e_operacao.md, uso_de_ia.md
```

## Decisões de segurança (resumo)

- **Sem SQL livre:** consultas fixas e parametrizadas (`:caso_id` / `@caso_id`); `caso_id` validado por regex e por existência antes de qualquer consulta.
- **Sem acesso indiscriminado ao bucket:** o agente nunca lista nem recebe URI; só abre o `gcs_uri` de achado do caso atual, dentro do prefixo `evidencias/<caso_id>/` (bloqueia path traversal e evidência de outro caso).
- **URI não prova existência:** antes de citar uma evidência, confere-se existência, acesso e integridade (sha256 registrado × recalculado). Estados: `OK`, `INEXISTENTE`, `SEM_ACESSO`, `ALTERADA` (hash diverge) e `INCONSISTENTE` (o snapshot contradiz o registro).
- **Ausência de resposta ≠ ausência de achado:** fonte indisponível, com erro, ausente ou evidência inválida ⇒ nunca Leve. Pendência de consulta ou evidência trava até o Moderado; fonte sem registro trava só o Leve (Moderado e Alto se sustentam, com a lacuna registrada).
- **Prompt injection:** o `trecho` é dado não confiável; nível e destino nascem em código; a validação final rejeita contradição, decisão humana afirmada e evidência inventada.
- **Menor privilégio** (documentado): leitura apenas, sem listagem, sem escrita. Ver [`docs/testes_e_operacao.md`](docs/testes_e_operacao.md).

## Limitações

- A validação do parecer é **heurística** (regex em português): é rede de segurança, não prova. A garantia real é arquitetural.
- Leituras da política onde ela é omissa: homônimo sem identificador ⇒ Pendente com revisão humana; cadastro não ativo impede Leve mas não rebaixa Moderado/Alto; permissibilidade vedada ⇒ Bloqueado, fora dos três níveis de risco; "entidade societária no exterior" não tem campo no contrato e não foi modelada; `bloqueio_inicio` vale para Alto e Bloqueado.
- O caso "arquivo alterado" é coberto por teste (arquivo editado após o registro), não por um dos 12 casos.
- Consulta indisponível vira pendência, mas **não há retry com backoff** ainda.
- Os números de latência medidos (~1 ms) são locais; em produção dominam BigQuery, GCS e LLM.

Antes de produção eu faria: fontes, SEC e CRM reais; retries com backoff; versionamento e
retenção de evidências (Object Versioning, `generation` registrada na consulta); revisão por
amostragem dos Leves; avaliação adversarial do redator; IAM real com IAM Conditions e Audit Logs.

## Custos

- **Local: zero.** Sem serviços pagos.
- **Em GCP:** o BigQuery cobra por bytes lidos; o código impõe teto de 20 MiB por consulta (`maximum_bytes_billed`) e a cota diária do projeto está travada em 2 GiB. Uma rodada dos 12 casos lê ~240 MiB. O GCS cobra por armazenamento e operações, com poucos KB aqui. Não há VM nem recurso que cobre parado.
- **Gemini:** cobra por tokens. Na execução real o crédito era pré-pago (R$ 30), então o gasto máximo é o crédito; quando ele acabou, a API devolveu 402 e o `RedatorTemplate` assumiu sem erro no parecer. O custo por parecer **não foi medido** (`usage_metadata`); estimar com a calculadora do Google Cloud antes de qualquer implantação.

## Segurança do repositório

Sem credenciais, chaves ou dados reais. `.env` está no `.gitignore` e `.env.example` não tem valor.
Um teste varre os arquivos versionados à procura de segredos e de padrões de CPF/CNPJ.
