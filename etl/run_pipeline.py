"""Pipeline completo: extract → transform → validate → (load no Supabase).

Uso:
    python -m etl.run_pipeline                 # extrai, transforma e valida (sem carga)
    python -m etl.run_pipeline --load          # + carga no Supabase (SUPABASE_ADMIN_DB_URL no .env)
    python -m etl.run_pipeline --skip-extract  # reaproveita data/raw
"""
from __future__ import annotations

import argparse
import logging
import sys

from etl import extract, transform, validate

log = logging.getLogger("pipeline")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ETL do projeto B3 · Análise Histórica")
    ap.add_argument("--skip-extract", action="store_true", help="usa os arquivos já existentes em data/raw")
    ap.add_argument("--no-trader", action="store_true", help="não lê o banco Trader (só fontes externas)")
    ap.add_argument("--load", action="store_true", help="carrega no Supabase após validar")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", datefmt="%H:%M:%S")

    if not args.skip_extract:
        log.info("EXTRACT: %s", extract.run(trader=not args.no_trader, external=True))
    out = transform.run()
    checks = validate.run(out)
    for c in checks:
        log.log(logging.INFO if c.ok else logging.ERROR, "%s %s — %s", "OK " if c.ok else "FALHA", c.nome, c.detalhe)
    if not all(c.ok for c in checks if c.critico):
        log.error("Validação reprovada: carga cancelada.")
        return 1
    if args.load:
        from etl import load

        log.info("LOAD: %s", load.load())
    return 0


if __name__ == "__main__":
    sys.exit(main())
