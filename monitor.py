"""
=============================================================
 ETL Monitor Agent — G2 Code
=============================================================
 Agente que verifica diariamente o status dos ETLs na
 planilha de replicações (abas REPLICACOES).

 Lógica:
   - Lê as três tabelas da aba REPLICACOES
   - Identifica registros com status VERIFICAR ou FALSE
   - Verifica datas desatualizadas (configurable threshold)
   - Gera relatório em texto e salva em logs/
   - Envia alerta (e-mail ou print — adaptar conforme servidor)

 Para adaptar ao servidor:
   - Ajustar SPREADSHEET_PATH com o caminho real
   - Configurar send_alert() com o método de notificação desejado
   - Configurar o cron/agendador (ver scheduler.py)

=============================================================
"""

import os
import sys
import logging
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

# ─────────────────────────────────────────
# CONFIGURAÇÕES — Adaptar antes de subir
# ─────────────────────────────────────────

CONFIG = {
    # Caminho da planilha (absoluto ou relativo ao servidor)
    "spreadsheet_path": r"C:\caminho\para\planilha.xlsx",  # <-- ADAPTAR

    # Nome da aba na planilha
    "sheet_name": "REPLICACOES",

    # Tolerância máxima de desatualização (em horas)
    # Registros mais antigos que isso geram alerta
    "max_hours_outdated": 24,

    # Onde salvar os relatórios gerados
    "reports_dir": Path(__file__).parent / "reports",

    # Onde salvar os logs de execução
    "logs_dir": Path(__file__).parent / "logs",
}

# Layout das colunas — Adaptar se as posições mudarem
# Baseado na planilha observada (índices 0-based)
TABLE_LAYOUT = {
    # Tabela principal: NOMEFILIAL | DATA/HORA | STATUS
    "main": {
        "col_name":     "C",   # Nome da filial
        "col_datetime": "D",   # Data/hora
        "col_status":   "E",   # Status (OK / VERIFICAR)
        "usecols":      "C:E",
        "header_row":   0,
    },
    # Tabela de verificação: ID_FILIAL | NOMEFILIAL | DATA/HORA | STATUS
    "verification": {
        "col_id":       "G",
        "col_name":     "H",
        "col_datetime": "I",
        "col_status":   "J",
        "usecols":      "G:J",
        "header_row":   0,
    },
    # Tabela booleana: ID_FILIAL | NOMEFILIAL | DATA/HORA | STATUS
    "boolean": {
        "col_id":       "M",
        "col_name":     "N",
        "col_datetime": "O",
        "col_status":   "P",
        "usecols":      "M:P",
        "header_row":   0,
    },
}


# ─────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────

def setup_logging():
    """Configura logging para arquivo e console."""
    log_dir = CONFIG["logs_dir"]
    log_dir.mkdir(parents=True, exist_ok=True)

    log_file = log_dir / f"monitor_{datetime.now().strftime('%Y%m%d')}.log"

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    return logging.getLogger(__name__)


logger = setup_logging()


# ─────────────────────────────────────────
# LEITURA DA PLANILHA
# ─────────────────────────────────────────

def load_spreadsheet(path: str, sheet: str) -> dict[str, pd.DataFrame]:
    """
    Lê as três tabelas da planilha.
    Retorna um dict com DataFrames: 'main', 'verification', 'boolean'.
    """
    logger.info(f"Abrindo planilha: {path} | Aba: {sheet}")

    try:
        xl = pd.ExcelFile(path)
    except FileNotFoundError:
        logger.error(f"Planilha não encontrada: {path}")
        raise
    except Exception as e:
        logger.error(f"Erro ao abrir planilha: {e}")
        raise

    tables = {}

    # ── Tabela principal (C:E) ──────────────────────────────────────────
    df_main = pd.read_excel(
        xl,
        sheet_name=sheet,
        usecols="C:E",
        header=0,
    ).dropna(how="all")

    df_main.columns = ["NOMEFILIAL", "DATA_HORA", "STATUS"]
    df_main = df_main.dropna(subset=["NOMEFILIAL"])
    tables["main"] = df_main
    logger.info(f"Tabela principal: {len(df_main)} registros carregados")

    # ── Tabela de verificação (G:J) ─────────────────────────────────────
    df_verif = pd.read_excel(
        xl,
        sheet_name=sheet,
        usecols="G:J",
        header=0,
    ).dropna(how="all")

    df_verif.columns = ["ID_FILIAL", "NOMEFILIAL", "DATA_HORA", "STATUS"]
    df_verif = df_verif.dropna(subset=["ID_FILIAL"])
    tables["verification"] = df_verif
    logger.info(f"Tabela de verificação: {len(df_verif)} registros carregados")

    # ── Tabela booleana (M:P) ───────────────────────────────────────────
    df_bool = pd.read_excel(
        xl,
        sheet_name=sheet,
        usecols="M:P",
        header=0,
    ).dropna(how="all")

    df_bool.columns = ["ID_FILIAL", "NOMEFILIAL", "DATA_HORA", "STATUS"]
    df_bool = df_bool.dropna(subset=["ID_FILIAL"])
    tables["boolean"] = df_bool
    logger.info(f"Tabela booleana: {len(df_bool)} registros carregados")

    return tables


# ─────────────────────────────────────────
# ANÁLISE DE STATUS
# ─────────────────────────────────────────

def check_main_table(df: pd.DataFrame) -> dict:
    """
    Verifica a tabela principal.
    Detecta STATUS != 'OK' e datas desatualizadas.
    """
    now = datetime.now()
    threshold = now - timedelta(hours=CONFIG["max_hours_outdated"])

    issues = []

    for _, row in df.iterrows():
        filial  = str(row["NOMEFILIAL"]).strip()
        status  = str(row["STATUS"]).strip().upper()
        dt      = row["DATA_HORA"]

        # Verifica status anômalo
        if status not in ("OK",):
            issues.append({
                "tabela":  "Principal",
                "filial":  filial,
                "data":    dt,
                "problema": f"Status: {status}",
            })
            continue  # Já registrou, não checa data

        # Verifica data desatualizada
        if pd.notna(dt):
            try:
                dt_parsed = pd.to_datetime(dt)
                if dt_parsed < threshold:
                    issues.append({
                        "tabela":  "Principal",
                        "filial":  filial,
                        "data":    dt_parsed.strftime("%d/%m/%Y %H:%M"),
                        "problema": f"Desatualizado há mais de {CONFIG['max_hours_outdated']}h",
                    })
            except Exception:
                issues.append({
                    "tabela":  "Principal",
                    "filial":  filial,
                    "data":    str(dt),
                    "problema": "Data inválida ou não reconhecida",
                })

    return {
        "total":  len(df),
        "issues": issues,
        "ok":     len(df) - len(issues),
    }


def check_verification_table(df: pd.DataFrame) -> dict:
    """
    Verifica a tabela de verificação (G:J).
    Qualquer registro aqui com STATUS=VERIFICAR é alerta.
    """
    issues = []

    for _, row in df.iterrows():
        filial = str(row["NOMEFILIAL"]).strip()
        status = str(row["STATUS"]).strip().upper()
        dt     = row["DATA_HORA"]
        id_f   = row["ID_FILIAL"]

        if "VERIFICAR" in status or status not in ("OK",):
            issues.append({
                "tabela":   "Verificação",
                "id_filial": id_f,
                "filial":   filial,
                "data":     dt,
                "problema": f"Pendente de verificação: {status}",
            })

    return {
        "total":  len(df),
        "issues": issues,
        "ok":     len(df) - len(issues),
    }


def check_boolean_table(df: pd.DataFrame) -> dict:
    """
    Verifica a tabela booleana (M:P).
    STATUS=FALSE é alerta.
    """
    issues = []

    for _, row in df.iterrows():
        filial = str(row["NOMEFILIAL"]).strip()
        dt     = row["DATA_HORA"]
        id_f   = row["ID_FILIAL"]
        status = row["STATUS"]

        # Aceita tanto string "FALSE" quanto booleano False
        is_false = (
            str(status).strip().upper() == "FALSE"
            or status is False
        )

        if is_false:
            issues.append({
                "tabela":    "Booleana",
                "id_filial": id_f,
                "filial":    filial,
                "data":      dt,
                "problema":  "STATUS = FALSE",
            })

    return {
        "total":  len(df),
        "issues": issues,
        "ok":     len(df) - len(issues),
    }


# ─────────────────────────────────────────
# GERAÇÃO DO RELATÓRIO
# ─────────────────────────────────────────

def build_report(results: dict) -> str:
    """
    Monta o texto do relatório consolidado.
    """
    now_str = datetime.now().strftime("%d/%m/%Y às %H:%M")
    lines = []

    lines.append("=" * 60)
    lines.append(f"  RELATÓRIO DE MONITORAMENTO ETL — {now_str}")
    lines.append("=" * 60)

    total_issues = sum(r["issues"].__len__() for r in results.values())

    if total_issues == 0:
        lines.append("\n✅  Todas as tabelas estão OK. Nenhuma anomalia encontrada.\n")
    else:
        lines.append(f"\n⚠️  {total_issues} problema(s) encontrado(s):\n")

    for table_name, result in results.items():
        header = {
            "main":         "TABELA PRINCIPAL (C:E)",
            "verification": "TABELA DE VERIFICAÇÃO (G:J)",
            "boolean":      "TABELA BOOLEANA (M:P)",
        }.get(table_name, table_name.upper())

        lines.append(f"\n── {header} ──────────────────────────────")
        lines.append(f"   Total de registros : {result['total']}")
        lines.append(f"   OK                 : {result['ok']}")
        lines.append(f"   Problemas          : {len(result['issues'])}")

        if result["issues"]:
            lines.append("\n   Detalhes dos problemas:")
            for issue in result["issues"]:
                filial   = issue.get("filial", "—")
                data     = issue.get("data", "—")
                problema = issue.get("problema", "—")
                id_f     = issue.get("id_filial", "")
                id_str   = f" [ID: {id_f}]" if id_f else ""
                lines.append(f"   • {filial}{id_str}")
                lines.append(f"     Data    : {data}")
                lines.append(f"     Problema: {problema}")

    lines.append("\n" + "=" * 60)
    lines.append("   Fim do relatório")
    lines.append("=" * 60 + "\n")

    return "\n".join(lines)


def save_report(report_text: str) -> Path:
    """Salva o relatório em arquivo .txt com timestamp."""
    report_dir = CONFIG["reports_dir"]
    report_dir.mkdir(parents=True, exist_ok=True)

    filename = f"etl_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    path = report_dir / filename

    path.write_text(report_text, encoding="utf-8")
    logger.info(f"Relatório salvo em: {path}")
    return path


# ─────────────────────────────────────────
# ALERTAS — Adaptar para o servidor
# ─────────────────────────────────────────

def send_alert(report_text: str, has_issues: bool):
    """
    Envia o alerta. Adaptar para o método usado no servidor:
      - E-mail via SMTP
      - Microsoft Teams Webhook
      - Slack Webhook
      - Gravação em banco de dados
      - Etc.

    Por ora, apenas imprime no console e salva em arquivo.
    """
    # ── Opção 1: Print no console (padrão) ──────────────────
    print(report_text)

    # ── Opção 2: E-mail via SMTP (descomentar e adaptar) ────
    # import smtplib
    # from email.mime.text import MIMEText
    #
    # subject = "⚠️ ETL Monitor — Problemas encontrados" if has_issues else "✅ ETL Monitor — Tudo OK"
    # msg = MIMEText(report_text, "plain", "utf-8")
    # msg["Subject"] = subject
    # msg["From"]    = "etl-monitor@empresa.com"      # <-- ADAPTAR
    # msg["To"]      = "equipe@empresa.com"            # <-- ADAPTAR
    #
    # with smtplib.SMTP("smtp.empresa.com", 587) as server:  # <-- ADAPTAR
    #     server.starttls()
    #     server.login("usuario", "senha")                   # <-- ADAPTAR
    #     server.send_message(msg)
    # logger.info("E-mail de alerta enviado")

    # ── Opção 3: Teams Webhook (descomentar e adaptar) ───────
    # import requests, json
    # WEBHOOK_URL = "https://outlook.office.com/webhook/..."  # <-- ADAPTAR
    # payload = {"text": f"```\n{report_text}\n```"}
    # requests.post(WEBHOOK_URL, data=json.dumps(payload),
    #               headers={"Content-Type": "application/json"})
    # logger.info("Alerta enviado para Teams")


# ─────────────────────────────────────────
# PONTO DE ENTRADA PRINCIPAL
# ─────────────────────────────────────────

def run():
    """Executa o ciclo completo de monitoramento."""
    logger.info("=" * 50)
    logger.info("Iniciando monitoramento dos ETLs")
    logger.info("=" * 50)

    try:
        # 1. Carrega planilha
        tables = load_spreadsheet(
            CONFIG["spreadsheet_path"],
            CONFIG["sheet_name"],
        )

        # 2. Analisa cada tabela
        results = {
            "main":         check_main_table(tables["main"]),
            "verification": check_verification_table(tables["verification"]),
            "boolean":      check_boolean_table(tables["boolean"]),
        }

        # 3. Gera relatório
        report = build_report(results)

        # 4. Salva relatório
        save_report(report)

        # 5. Envia alerta
        total_issues = sum(len(r["issues"]) for r in results.values())
        send_alert(report, has_issues=total_issues > 0)

        logger.info(f"Monitoramento concluído. Problemas encontrados: {total_issues}")

    except Exception as e:
        logger.error(f"Erro crítico na execução do agente: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    run()
