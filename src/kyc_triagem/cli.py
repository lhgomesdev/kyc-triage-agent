from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path

from .aplicacao.montagem import criar_servico
from .dominio.erros import CasoInvalido, CasoNaoEncontrado
from .adaptadores.redator import RedatorTemplate
from .aplicacao.operacao import coletar_metricas, formatar


def _argumentos(argv):
    p = argparse.ArgumentParser(prog="kyc_triagem.cli", description="Triagem KYC/AML (dados sintéticos).")
    p.add_argument("casos", nargs="+", help="um ou mais caso_id, ex.: CL-001")
    p.add_argument("--dados", type=Path, default=Path(os.environ.get("KYC_DADOS", "data")),
                   help="pasta com oportunidades.csv, achados.csv, manifesto e gcs_local/ (padrão: ./data)")
    p.add_argument("--redator", choices=["template", "gemini"], default="template")
    p.add_argument("--saida", type=Path, help="grava pareceres/<caso>.md e encaminhamentos.jsonl aqui")
    p.add_argument("--agora", help="instante ISO 8601 UTC fixo (reprodutibilidade)")
    p.add_argument("--metricas", action="store_true", help="imprime métricas de operação do lote")
    p.add_argument("--backend", choices=["local", "gcp"], default="local",
                   help="local: SQLite + pasta gcs_local; gcp: BigQuery + GCS reais (veja .env.example)")
    p.add_argument("--adk", action="store_true", help="usa o agente ADK com Gemini (exige GOOGLE_API_KEY)")
    return p.parse_args(argv)


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    a = _argumentos(argv)
    dados = a.dados
    if a.redator == "gemini" or a.adk:
        if not os.environ.get("GOOGLE_API_KEY"):
            print("erro: GOOGLE_API_KEY ausente. Rode sem --redator gemini/--adk (usa o template).", file=sys.stderr)
            return 2
    redator = RedatorTemplate()
    if a.redator == "gemini":
        from .adaptadores.redator import RedatorGemini
        redator = RedatorGemini()
    servico = criar_servico(a.backend, dados, redator, a.saida, a.agora)
    if a.saida:
        (a.saida / "pareceres").mkdir(parents=True, exist_ok=True)

    resumo, triagens, erros = [], [], 0
    for caso in a.casos:
        try:
            if a.adk:
                from .agente_adk.agente import executar
                print(asyncio.run(executar(servico, caso)))
                continue
            t = servico.triar(caso)
        except (CasoInvalido, CasoNaoEncontrado) as e:
            print(f"erro [{caso!r}]: {e}", file=sys.stderr)
            erros += 1
            continue
        triagens.append(t)
        print(f"{'=' * 78}\n{t.final.texto}")
        if t.final.rejeicoes:
            print(f"[redator {redator.nome} rejeitado; usado {t.final.redator_usado}]: {'; '.join(t.final.rejeicoes)}")
        print(f"[encaminhamento registrado] {t.encaminhamento.destinatario_nome} · {t.encaminhamento.status}")
        if a.saida:
            (a.saida / "pareceres" / f"{caso}.md").write_text(t.final.texto, encoding="utf-8")
        r = t.avaliacao.resultado
        resumo.append((caso, r.nivel.value, t.encaminhamento.destinatario, "SIM" if r.bloqueio_inicio else "não",
                       "SIM" if r.requer_revisao_humana else "não", t.final.redator_usado))
    if len(resumo) > 1:
        print(f"{'=' * 78}\nRESUMO\n{'caso':<7}{'nível':<10}{'destino':<9}{'bloqueio':<9}{'revisão':<8}redator")
        for linha in resumo:
            print(f"{linha[0]:<7}{linha[1]:<10}{linha[2]:<9}{linha[3]:<9}{linha[4]:<8}{linha[5]}")
    if a.metricas and triagens:
        print(f"{'=' * 78}\n{formatar(coletar_metricas(triagens))}")
    return 2 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
