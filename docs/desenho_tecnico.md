# Desenho técnico

> Dados 100% sintéticos. Os testes automatizados e a demo padrão rodam na implementação local (SQLite e
> `data/gcs_local`), sem rede, com a **mesma interface**. BigQuery, GCS e Gemini também foram **executados de
> verdade em 11/10/2026** (`--backend gcp`); o detalhe do que foi e não foi executado está no README, seção
> "O que é simulado e o que NÃO foi executado".

## 1. Visão geral: mesma interface, duas implementações

```mermaid
flowchart LR
  subgraph NUCLEO["Núcleo (igual nos dois mundos)"]
    SRV["ServicoTriagem"]
    POL["politica.classificar<br/>função pura"]
    PAR["parecer + validação final"]
    RED["Redator<br/>Template ou Gemini"]
  end
  SRV --> POL
  SRV --> PAR
  PAR --> RED
  SRV -->|"DadosRepo"| R1["SQLiteDadosRepo<br/>roda"]
  SRV -->|"DadosRepo"| R2["BigQueryDadosRepo<br/>executado no GCP"]
  SRV -->|"EvidenciaStore"| E1["LocalEvidenciaStore<br/>roda"]
  SRV -->|"EvidenciaStore"| E2["GcsEvidenciaStore<br/>executado no GCP"]
  R2 --> BQ[("BigQuery<br/>kyc_demo")]
  E2 --> GCS[("GCS<br/>kyc-triagem-demo")]
  R1 --> CSV[("CSV sintéticos")]
  E1 --> LOC[("data/gcs_local")]
```

A troca é de implementação, não de lógica: `DadosRepo` e `EvidenciaStore` são interfaces (ABC), e a
validação de `caso_id` vive na interface, então toda implementação nova a herda.

## 2. Fluxo do agente

```mermaid
flowchart TD
  A["Entrada: caso_id"] --> B{"caso_id válido?<br/>regex CL-NNN e existe"}
  B -- "não" --> X["Recusa estruturada<br/>nenhuma consulta executada"]
  B -- "sim" --> C["get_caso + get_achados<br/>consultas fixas parametrizadas"]
  C --> D["verificar_evidencia por achado<br/>prefixo, existência, acesso, sha256"]
  D --> E["classificar<br/>motor determinístico"]
  E --> F["Parecer estruturado<br/>nível, destino, fundamentos, pendências"]
  F --> G["Redator escreve o texto<br/>Template ou Gemini"]
  G --> H{"Validação final<br/>contradiz nível ou destino?<br/>afirma decisão humana?<br/>evidência inventada?"}
  H -- "reprovado" --> I["Fallback: RedatorTemplate<br/>também validado"]
  H -- "aprovado" --> J["Parecer final"]
  I --> J
  J --> K["registrar_encaminhamento<br/>caso, nível, motivo, destino, instante"]
  K --> L["Humano decide<br/>gerente, sócio ou Comitê"]
```

O LLM só aparece em **G** e nunca influencia **E**. O nível é decidido antes de qualquer texto existir.

### Sequência de um caso Alto (CL-003)

```mermaid
sequenceDiagram
  participant U as Usuário ou ADK
  participant S as ServicoTriagem
  participant R as DadosRepo
  participant V as Verificação
  participant M as Motor
  participant W as Redator
  U->>S: triar("CL-003")
  S->>R: get_oportunidade, get_achados (caso_id parametrizado)
  R-->>S: oportunidade + 4 achados do CL-003
  S->>V: verificar cada gcs_uri do caso
  V-->>S: estados OK/INEXISTENTE/SEM_ACESSO/ALTERADA
  S->>M: classificar(oportunidade, achados, estados)
  M-->>S: ALTO, Comitê, bloqueio, ressalva de mídia
  S->>W: redigir(parecer estruturado)
  W-->>S: texto (validado ou substituído)
  S-->>U: parecer + encaminhamento AGUARDANDO_DECISAO_HUMANA
```

## 3. Política de risco no motor

`classificar(oportunidade, achados, verificacoes, permissibilidade=None) -> Resultado`, função pura (sem I/O, LLM ou relógio).

| Regra | Implementação |
|---|---|
| Maior nível sustentado por achado **confirmado** prevalece | Confirmado = consulta `CONCLUIDA` + evidência `OK` + nível Moderado/Alto. Menores viram `ressalvas` |
| Alto: sanção, processo/mídia confirmados, BF não identificável | Achado `ALTO` confirmado; `beneficiario_final_identificado = false` |
| Moderado: setor sensível, mídia/processo menor | Setor ∈ {apostas, criptoativos, metais preciosos, comércio exterior}; achado `MODERADO` |
| Homônimo não vira fato | `HOMONIMO`: não eleva o nível, trava Leve e Moderado (⇒ `PENDENTE`) e gera item de revisão humana com motivo |
| Consulta indisponível não conclui Leve | Consulta não concluída (`INDISPONIVEL`/`ERRO`) ou evidência não-`OK` trava Leve e Moderado ⇒ `PENDENTE`. Fonte requerida **sem registro** ou cadastro não ativo trava só o Leve: Moderado e Alto se sustentam, com a lacuna listada |
| Permissibilidade (SEC) | `VEDADO` (ou achado `BLOQUEIO` com evidência íntegra) ⇒ `BLOQUEADO`: recusa de escopo anterior à triagem, destino gerente. `PERMITIDO_COM_RESTRICOES` vira ressalva |
| Alto prevalece sobre pendência | Informação faltante nunca reduz um Alto já sustentado; a pendência continua listada |
| Evidência mínima | Cada item leva fonte, `evidencia_id`, `gcs_uri`, data/hora e trecho |
| Validade e privacidade | Parecer válido por 365 dias ou até alteração societária; finalidade, acesso e retenção no texto |

## 4. Tabelas BigQuery (`kyc_demo`)

```mermaid
erDiagram
  OPORTUNIDADES ||--o{ ACHADOS : "caso_id"
  OPORTUNIDADES {
    string caso_id PK
    string cnpj "ID-SINTETICO, nao e CNPJ"
    string razao_social
    string setor
    string situacao
    bool beneficiario_final_identificado
    string servicos
    string linha_de_servico
    numeric valor_estimado
    string gerente
    string socio
  }
  ACHADOS {
    string caso_id FK
    string achado_id
    string tipo_fonte "CADASTRO SANCOES PEP PROCESSOS MIDIA PERMISSIBILIDADE"
    string status_consulta "CONCLUIDA INDISPONIVEL"
    string nivel_achado "SEM_ACHADO MODERADO ALTO HOMONIMO NAO_AVALIADO"
    timestamp consultado_em
    string trecho "texto NAO confiavel"
    string evidencia_id
    string gcs_uri
  }
```

**Chaves e filtragem:**

- **Chave:** `caso_id` em ambas; `(caso_id, achado_id)` identifica um achado. A junção é sempre por `caso_id`, **nunca por nome da empresa** (nomes têm homônimos). BigQuery não impõe PK; a unicidade é garantida na carga.
- **Filtragem por caso:** toda consulta tem `WHERE caso_id = @caso_id` por **parâmetro** (`ScalarQueryParameter`), nunca por concatenação. Achados são lidos pela view `v_achados_caso`, com `INNER JOIN` em `oportunidades`: não existe achado "órfão".
- **Evitar contaminação entre casos (três camadas):** (1) a consulta filtra por `caso_id`; (2) o repositório confere que todo achado devolvido tem o `caso_id` pedido (senão `RuntimeError`); (3) o motor recusa achado de outro caso (`ValueError`). Testado.
- **`status_consulta` separado de `nivel_achado`:** "não consultei" (`INDISPONIVEL`, nível `NAO_AVALIADO`) é diferente de "consultei e nada achei" (`CONCLUIDA`, `SEM_ACHADO`). É isso que impede um Leve por omissão.
- **Custo:** consulta com `maximum_bytes_billed` de 20 MiB (o mínimo cobrado pelo BigQuery é 10 MiB; 10 MB falha, descoberto na execução real).

Arquivos: `sql/bigquery/01_criar_tabelas.sql`, `02_carga.sql`, `03_consulta_exemplo.sql`, `04_view_v_achados_caso.sql` **(01, 02 e 04 executados no GCP)**.

## 5. Bucket e evidências

```
gs://kyc-triagem-demo/
├── dados/                      # CSVs para a carga no BigQuery (identidade de admin)
└── evidencias/
    ├── CL-001/  a-cadastro.json  a-sancoes.json  a-pep.json  a-processos.json
    ├── CL-002/  b-cadastro.json  b-sancoes.json
    └── CL-0NN/ ...             # uma pasta por caso
```

Mapeamento local: `gs://kyc-triagem-demo/<caminho>` ⇒ `data/gcs_local/<caminho>`. As evidências ficam sob
um prefixo **por caso** (`evidencias/CL-001/a-sancoes.json`) para poder impor o escopo por código e por IAM.
O sha256 **registrado** de cada objeto fica em `data/manifesto_evidencias.json` (no GCS real seria metadado
customizado do objeto, gravado no upload por `scripts/upload_gcs.sh`).

### Verificação antes de citar uma evidência

```mermaid
flowchart TD
  U["gcs_uri do achado"] --> P{"pertence a<br/>evidencias/caso_id/<br/>sem .. nem %?"}
  P -- "não" --> S1["SEM_ACESSO<br/>leitura bloqueada"]
  P -- "sim" --> X{"objeto existe?"}
  X -- "não" --> I["INEXISTENTE<br/>referência quebrada"]
  X -- "sem permissão" --> S2["SEM_ACESSO"]
  X -- "sim" --> H{"hash registrado<br/>e sha256 confere?"}
  H -- "não" --> A["ALTERADA"]
  H -- "sim" --> C{"conteúdo declara o mesmo<br/>caso_id e evidencia_id?"}
  C -- "não" --> A
  C -- "sim" --> N{"status e nível do snapshot<br/>batem com o registro?"}
  N -- "não" --> IN["INCONSISTENTE"]
  N -- "sim" --> OK["OK<br/>pode ser citada"]
```

**Como detecto referência quebrada, arquivo alterado e evidência inconsistente:** quebrada = o objeto não existe
(`INEXISTENTE`, CL-007); alterado = o sha256 recalculado difere do registrado (`ALTERADA`, coberto por teste);
inconsistente = o snapshot contradiz o `nivel_achado` ou o `status_consulta` do registro (`INCONSISTENTE`, CL-012: o
agente não escolhe em silêncio, escala). No GCS real somam-se `generation` e CRC32C. Qualquer estado diferente de
`OK` vira **pendência**, nunca Leve.

## 6. Permissões (menor privilégio) e controle de acesso

Resumo; a tabela completa e a justificativa estão em [`testes_e_operacao.md`](testes_e_operacao.md) §4 **(aplicado no GCP)**.

| Identidade | Papel / permissão | Escopo |
|---|---|---|
| SA do agente | `bigquery.dataViewer` | dataset/views de leitura |
| SA do agente | `bigquery.jobUser` | projeto |
| SA do agente | papel customizado só com `storage.objects.get` + IAM Condition | prefixo `evidencias/` do bucket |
| SA do agente | `aiplatform.user` (só se Vertex AI) | projeto |
| Admin de carga | escrita em BigQuery e bucket | identidade separada, fora do agente |
| Pessoas | gerente, sócio, Comitê | acesso ao parecer conforme o nível; decisão humana registrada |

## 7. Escolhas técnicas e trade-offs

| Escolha | Alternativa | Por que escolhi |
|---|---|---|
| Classificação em Python puro | Pedir o nível ao LLM | Auditável, testável, reproduzível; o LLM não decide risco |
| LLM só redige, com validação final | Confiar no prompt | Prompt é probabilístico; a defesa é determinística. Custo: validação heurística (falso positivo cai no fallback) |
| Pendência ⇒ nunca Leve | Assumir "sem achado" se a fonte falhou | Ausência de resposta não é ausência de achado |
| Tools fixas que só recebem `caso_id` | Dar SQL/URI ao agente | Elimina SQL livre e leitura indiscriminada do bucket por construção |
| SQLite local com a mesma interface | Emulador do BigQuery | Zero dependência e zero custo; o BigQuery real foi executado depois (`--backend gcp`) e os testes seguem sem rede |
| Prefixo por caso no bucket | Pasta única | Permite impor escopo no código e no IAM |
| `RedatorTemplate` como padrão e fallback | Gemini obrigatório | Demo e testes nunca dependem de rede; o Gemini é opcional |
| Sha256 em manifesto separado | Coluna no BigQuery | O contrato de dados não tem a coluna; no GCS real vira metadado do objeto |

### Leituras da política (declaradas)

Homônimo ⇒ Pendente com revisão humana; cadastro não ativo (a política exige
"ativo" para Leve mas não define o nível) impede Leve sem rebaixar Moderado/Alto; permissibilidade vedada ⇒
Bloqueado, que não é nível de risco. Entidade societária no exterior não tem campo no contrato e não foi modelada.
`bloqueio_inicio` vale para Alto e Bloqueado.
