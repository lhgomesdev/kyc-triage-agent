SELECT o.caso_id, o.razao_social, a.tipo_fonte, a.status_consulta,
       a.nivel_achado, a.consultado_em, a.evidencia_id, a.gcs_uri, a.trecho
FROM `SEU_PROJETO.kyc_demo.oportunidades` o
LEFT JOIN `SEU_PROJETO.kyc_demo.achados` a
  ON a.caso_id = o.caso_id
WHERE o.caso_id = @caso_id
ORDER BY a.tipo_fonte, a.achado_id;
