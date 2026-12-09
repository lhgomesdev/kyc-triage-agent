CREATE OR REPLACE VIEW `SEU_PROJETO.kyc_demo.v_achados_caso` AS
SELECT a.caso_id, a.achado_id, a.tipo_fonte, a.status_consulta, a.nivel_achado,
       a.consultado_em, a.trecho, a.evidencia_id, a.gcs_uri
FROM `SEU_PROJETO.kyc_demo.achados` a
INNER JOIN `SEU_PROJETO.kyc_demo.oportunidades` o
  ON a.caso_id = o.caso_id;
