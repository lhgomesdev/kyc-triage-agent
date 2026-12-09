LOAD DATA OVERWRITE `SEU_PROJETO.kyc_demo.oportunidades`
FROM FILES (
  format = 'CSV', skip_leading_rows = 1,
  uris = ['gs://kyc-triagem-demo/dados/oportunidades.csv']
);

LOAD DATA OVERWRITE `SEU_PROJETO.kyc_demo.achados`
FROM FILES (
  format = 'CSV', skip_leading_rows = 1,
  uris = ['gs://kyc-triagem-demo/dados/achados.csv']
);
