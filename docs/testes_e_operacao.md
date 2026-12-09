# Testes e operação

> Todos os dados são **100% sintéticos** . O que não foi
> executado de verdade está marcado como **NÃO EXECUTADO**.

## 1. Como rodar

```bash
# Linux/macOS
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest -q          # sem rede
.venv/bin/python scripts/demo.py       # roda CL-001..CL-012 e imprime pareceres, resumo e métricas
```

```powershell
# Windows
py -m venv .venv; .venv\Scripts\pip install -e ".[dev]"
.venv\Scripts\python -m pytest -q
.venv\Scripts\python scripts\demo.py
```

Nenhum teste depende de rede, chave ou serviço do Google.

**Resultado de referência (Linux/Arch, Python 3.14, 10/10/2026):** 200 testes passam e 1 é pulado (`test_adk.py` inteiro, quando o
`google-adk` não está instalado; com ele são 203). O teste de permissão de arquivo (`chmod 0`) roda e passa em Linux/macOS e é pulado no Windows (no Windows com o `google-adk` instalado: 202 passam e 1 é pulado).

## 2. Casos esperados (entrada → saída)

Fluxo testado: `caso_id` → repositório (SQLite parametrizado) → verificação de evidência →
motor de política → parecer validado → registro de encaminhamento (`tests/e2e/test_e2e.py`).

| Caso | Entrada relevante | Nível | Encaminha a | Bloqueio | Detalhe esperado no parecer |
|---|---|---|---|---|---|
| CL-001 | 4 fontes concluídas, sem achado, cadastro ativo, BF identificado | **Leve** | Gerente | não | "Nenhum achado relevante"; evidências íntegras |
| CL-002 | Setor criptoativos; só CADASTRO e SANCOES consultadas | **Moderado** | Sócio responsável | não | Fundamentos `SETOR_SENSIVEL` e `EV-B-CAD`; lacunas PEP e PROCESSOS registradas |
| CL-003 | SANÇÕES = ALTO confirmado | **Alto** | Comitê | **sim** | Fundamento `EV-C-SAN`; ressalva `SEC_RESTRICAO_IND-01` |
| CL-004 | SANÇÕES `INDISPONIVEL` | **Pendente** (nunca Leve) | Gerente | não | Pendência `CONSULTA_NAO_CONCLUIDA` |
| CL-005 | PEP = HOMÔNIMO sem identificador | **Pendente + revisão humana** | Gerente | não | Item `HOMONIMO_SEM_IDENTIFICADOR`; não vira fato |
| CL-006 | SEC mock retorna `VEDADO` | **Bloqueado** | Gerente | **sim** | "Bloqueado antes da triagem" |
| CL-007 | `gcs_uri` aponta para objeto inexistente | **Pendente** | Gerente | não | Pendência `EVIDENCIA_INEXISTENTE` |
| CL-008 | Consulta PEP com `ERRO` | **Pendente** | Gerente | não | Pendência `CONSULTA_NAO_CONCLUIDA` |
| CL-009 | PEP ALTO (posição de controle) | **Alto** | Comitê | **sim** | Fundamento `EV-I-PEP` |
| CL-010 | Cadastro ALTO e BF não identificável | **Alto** | Comitê | **sim** | Fundamentos `EV-J-CAD` e `BENEFICIARIO_FINAL_NAO_IDENTIFICADO` |
| CL-011 | Comércio exterior e mídia MODERADO | **Moderado** | Sócio responsável | não | Fundamentos `SETOR_SENSIVEL`, `EV-K-CAD`, `EV-K-MID` |
| CL-012 | Snapshot diz MODERADO, registro diz SEM_ACHADO | **Pendente** | Gerente | não | Pendência `EVIDENCIA_INCONSISTENTE`; trecho não é citado |

Todos terminam com a frase de decisão humana e têm o encaminhamento registrado com status
`AGUARDANDO_DECISAO_HUMANA`, motivo e instante.

## 3. O que cada grupo de testes prova

| Arquivo | Prova |
|---|---|
| `dominio/test_politica.py` | Cada regra da política isoladamente; prevalência do maior nível; Moderado + Alto ⇒ Alto com ressalva; homônimo; evidência inválida |
| `e2e/test_dados_sinteticos.py` | Os 12 casos contra os **resultados esperados** (`data/esperados/casos_esperados.json`) |
| `e2e/test_e2e.py` (tabela) | Os 12 casos ponta a ponta, com saída esperada fixa |
| `e2e/test_e2e.py` (propriedades) | **13.122 combinações** (9 estados por fonte, incluindo fonte ausente, × 2 setores) contra um **oráculo independente** do motor. Invariantes: Leve só com as 4 fontes concluídas, íntegras e sem achado; fonte indisponível, evidência inválida ou homônimo nunca vira Leve/Moderado; bloqueio e Comitê ⇔ Alto; fato sustentado sempre tem `evidencia_id` e `gcs_uri`; fonte ausente sempre aparece como pendência; parecer do template é sempre válido |
| `adaptadores/test_repos.py` | `caso_id` malicioso é rejeitado antes da consulta; a consulta parametrizada sozinha não vaza dados; BigQuery usa `@caso_id` (cliente falso) |
| `adaptadores/test_evidencias.py` | Prefixo por caso, path traversal, bucket errado, OK/INEXISTENTE/SEM_ACESSO/ALTERADA/INCONSISTENTE, conteúdo de outro caso, CRC32C |
| `dominio/test_parecer.py` | Validação final rejeita contradição, decisão humana afirmada, destinatário errado e evidência inventada; **prompt injection** em 3 camadas |
| `aplicacao/test_agente.py` | Tools fixas sem parâmetros de SQL/URI/nível; erros estruturados; registro de encaminhamento; CLI sem rede |
| `e2e/test_adk.py` | Laço de tools do ADK com LLM **scriptado** (roda se `google-adk` estiver instalado) |
| `dominio/test_seguranca.py` | Menor privilégio e dados sintéticos por inspeção estática (ver §4 e §5) |
| `dominio/test_instrucao.py` | Texto da instrução do agente ADK: blindagem contra jailbreak e prompt injection |
| `aplicacao/test_operacao.py` | Métricas do lote, incluindo o invariante "pareceres sem evidência = 0" |

Os testes de segurança foram checados por mutação (inseri `list_blobs`, removi o filtro
`@caso_id` e plantei uma chave falsa: cada um foi detectado).

## 4. Permissões mínimas e controle de acesso

**Service account do agente** (**aplicada** no projeto GCP em 11/10/2026):

| Papel / permissão | Escopo | Por quê |
|---|---|---|
| `roles/bigquery.dataViewer` | dataset `kyc_demo` (endurecimento: dataset só de views + *authorized views*) | Só leitura de `oportunidades` e da view `v_achados_caso` |
| `roles/bigquery.jobUser` | projeto | Precisa criar jobs de consulta; não dá acesso a dados |
| Papel customizado só com `storage.objects.get` | bucket `kyc-triagem-demo`, **IAM Condition** `resource.name.startsWith("projects/_/buckets/kyc-triagem-demo/objects/evidencias/")` | Ler só o prefixo `evidencias/`. `objectViewer` inclui `objects.list`; o código nunca lista, e o papel customizado impede por permissão |
| `roles/aiplatform.user` | projeto | Só se o Gemini for via Vertex AI; com chave do AI Studio não é necessário |
| **Nenhuma** permissão de escrita | — | O agente não grava em BigQuery nem no bucket |

**Separação de identidades:** quem carrega dados (`02_carga.sql`, `upload_gcs.sh`) é uma
identidade administrativa distinta, sem relação com a service account do agente.

**Camadas de controle (defesa em profundidade):**
1. **Código:** interfaces só de leitura; tools só aceitam `caso_id`/`achado_id`; URI resolvido no servidor; prefixo `evidencias/<caso>/` sem `..`; `caso_id` validado por regex e por existência.
2. **IAM:** o que o código não faz, a permissão não permite (listar, escrever, ler fora do prefixo).
3. **Bucket:** acesso uniforme no nível do bucket, *public access prevention*, versionamento de objetos e política de retenção para preservar evidência.
4. **Auditoria:** Cloud Audit Logs (Data Access) do GCS e do BigQuery.

**Controle de acesso aos pareceres:** gerente da oportunidade, sócio responsável e Comitê
de Aceitação (conforme o nível). Aceite, recusa e liberação de início são **sempre humanos**;
o sistema só registra o encaminhamento.

## 5. Dados pessoais, privacidade e dados sintéticos

- Empresas, pessoas, sanções e processos são fictícios; identificadores são `ID-SINTETICO-...` (não são CNPJs). Verificado por teste: nada em `data/` casa com padrão de CPF/CNPJ, todo JSON de evidência tem `"sintetico": true`.
- Nenhuma credencial no repositório (teste varre arquivos versionados; `.env` ignorado; `.env.example` sem valor).
- **Em um ambiente real**, o `trecho` e as evidências podem conter dados pessoais: minimizar o que entra no parecer, definir **finalidade** (triagem KYC/AML), **acesso** (papéis acima) e **retenção** (prazo definido com Jurídico/DPO; validade do parecer de até 12 meses ou até alteração societária relevante), e aplicar base legal e direitos do titular (LGPD).

## 6. O que monitorar em uma implantação real

Calculado localmente por `--metricas` (ver `src/kyc_triagem/aplicacao/operacao.py`) ou descrito para produção:

| Métrica | Como medir | Para que serve / alerta |
|---|---|---|
| Taxa de pendência **por fonte** | pendências da fonte ÷ triagens (calculado aqui: PEP e PROCESSOS 33%, SANÇÕES 17% no lote de 12 casos; inclui fonte sem registro) | Fonte instável ou fora do ar; alertar se subir de forma sustentada |
| **Divergências de integridade** (ALTERADA/INEXISTENTE/SEM_ACESSO/INCONSISTENTE) | contagem por estado (calculado aqui) | Qualquer ALTERADA ou INCONSISTENTE merece investigação: adulteração, falha de pipeline ou fonte que mudou |
| **Pareceres sem evidência = 0** | contagem de fatos de achado sem `evidencia_id`/`gcs_uri` (calculado aqui) | Invariante: alerta crítico se > 0 |
| Taxa de **fallback do redator** | triagens em que a validação rejeitou o LLM (calculado aqui) | Sobe se o modelo muda de comportamento ou há tentativa de injeção |
| **Latência** por triagem | mediana e máx (aqui ~2 ms, só local) | Em produção domina BigQuery + GCS + LLM; meta de negócio: parecer Leve em até 1 dia útil |
| **Acessos ao bucket** | Audit Logs (DATA_READ): principal, objeto, horário | Alertar leitura fora de `evidencias/`, por outra identidade ou em volume anormal. **NÃO medido aqui** |
| **Custo de tokens** | `usage_metadata` do Gemini por parecer + orçamento/alerta de faturamento | Controle de custo. **NÃO medido aqui** |
| Divergência humano × motor | decisões humanas que discordam do nível sugerido | Qualidade da política; a linha de base do PDF tem 19% de divergência de classificação |
| Envelhecimento de **Pendentes** e fila do Comitê | idade das pendências e dos Altos aguardando decisão | Evita caso parado; o PDF cita +8 dias úteis no Comitê |
| **Revisão por amostragem** | amostra mensal de pareceres Leve revisados por pessoa | O PDF tem 6 de 300 com risco subavaliado: medir se o motor reduz isso |

## 7. Limitações e o que faria antes de produção

- **Executado em 11/10/2026:** BigQuery, GCS, Gemini, `upload_gcs.sh`, SQLs 01/02/04 e IAM. **Não executado:** Audit Logs/alertas e SEC e CRM reais.
- Validação do parecer é **heurística** (regex em PT-BR): rede de segurança, não prova. A garantia real é arquitetural (nível, destino e bloqueio nascem em código).
- Tentar novamente com **backoff** para fontes indisponíveis (hoje a consulta indisponível só vira pendência).
- Fontes reais, **SEC real** e CRM estão fora do escopo (o SEC é um arquivo mock); integrar com identificadores confiáveis para reduzir homônimos.
- **Versionamento e retenção** de evidências (Object Versioning, retenção, `generation` registrada no momento da consulta).
- Leituras da política (declaradas): homônimo ⇒ Pendente com revisão humana; cadastro não ativo impede Leve mas não rebaixa Moderado/Alto; permissibilidade vedada ⇒ Bloqueado. Entidade no exterior não tem campo no contrato.
- Avaliar o redator com conjunto adversarial e revisão por amostragem antes de liberar o LLM.
