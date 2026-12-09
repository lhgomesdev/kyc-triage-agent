-- Substitua SEU_PROJETO e ajuste a região/dataset ao seu ambiente.
CREATE SCHEMA IF NOT EXISTS `SEU_PROJETO.kyc_demo`;

CREATE TABLE IF NOT EXISTS `SEU_PROJETO.kyc_demo.oportunidades` (
  caso_id STRING, cnpj STRING, razao_social STRING, setor STRING,
  situacao STRING, beneficiario_final_identificado BOOL,
  servicos STRING, linha_de_servico STRING, valor_estimado NUMERIC,
  gerente STRING, socio STRING
);

CREATE TABLE IF NOT EXISTS `SEU_PROJETO.kyc_demo.achados` (
  caso_id STRING, achado_id STRING, tipo_fonte STRING,
  status_consulta STRING, nivel_achado STRING, consultado_em TIMESTAMP,
  trecho STRING, evidencia_id STRING, gcs_uri STRING
);
