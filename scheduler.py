"""
=============================================================
 Scheduler — ETL Monitor
=============================================================
 Mantém o agente rodando e executa às 08:10 todos os dias.

 Como usar no servidor:
   python scheduler.py

 Alternativa com cron (Linux/Mac):
   10 8 * * * /usr/bin/python3 /caminho/para/monitor.py

 Alternativa com Task Scheduler (Windows):
   - Programa: python
   - Argumentos: C:\caminho\para\monitor.py
   - Horário: 08:10 diário
=============================================================
"""

import schedule
import time
import logging
from datetime import datetime

from monitor import run, setup_logging

logger = setup_logging()

# Horário de execução diária
EXECUTION_TIME = "08:10"


def job():
    logger.info(f"[Scheduler] Executando job agendado — {datetime.now()}")
    run()


def main():
    logger.info(f"[Scheduler] Agente iniciado. Execução diária às {EXECUTION_TIME}.")
    logger.info("[Scheduler] Aguardando próxima janela...")

    schedule.every().day.at(EXECUTION_TIME).do(job)

    while True:
        schedule.run_pending()
        time.sleep(30)  # Verifica a cada 30 segundos


if __name__ == "__main__":
    main()
