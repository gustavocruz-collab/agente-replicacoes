# ETL Monitor Agent

Agente Python que roda diariamente às **08:10** e verifica o status das três
tabelas de replicação na planilha de ETLs.

---

## Estrutura

```
etl_monitor/
├── monitor.py        ← Lógica principal (leitura, análise, relatório, alerta)
├── scheduler.py      ← Agendador interno (roda monitor.py às 08:10)
├── requirements.txt  ← Dependências Python
├── logs/             ← Logs de execução (criado automaticamente)
└── reports/          ← Relatórios .txt gerados (criado automaticamente)
```

---

## Instalação

```bash
pip install -r requirements.txt
```

---

## Configuração obrigatória antes de subir

Abra `monitor.py` e ajuste o dicionário `CONFIG`:

```python
CONFIG = {
    "spreadsheet_path": r"C:\caminho\real\planilha.xlsx",  # ← OBRIGATÓRIO
    "sheet_name":       "REPLICACOES",                     # ← Nome da aba
    "max_hours_outdated": 24,                              # ← Tolerância em horas
    ...
}
```

---

## Como rodar

### Teste manual (executa uma vez agora)
```bash
python monitor.py
```

### Agendador contínuo (mantém rodando e executa às 08:10)
```bash
python scheduler.py
```

### Alternativa — Cron (Linux)
```
10 8 * * * /usr/bin/python3 /caminho/para/monitor.py >> /caminho/para/cron.log 2>&1
```

### Alternativa — Task Scheduler (Windows Server)
- Programa: `python`
- Argumentos: `C:\caminho\para\monitor.py`
- Horário: `08:10`, diário

---

## Alertas — o que adaptar

Em `monitor.py`, a função `send_alert()` tem três opções comentadas:

| Método            | O que fazer                               |
|-------------------|-------------------------------------------|
| Console (padrão)  | Já funciona, só roda o script             |
| E-mail SMTP       | Descomentar bloco, preencher credenciais  |
| Teams Webhook     | Descomentar bloco, inserir URL do webhook |

---

## O que o agente verifica

| Tabela           | Colunas | Critério de alerta                          |
|------------------|---------|---------------------------------------------|
| Principal        | C:E     | STATUS ≠ OK ou data > 24h desatualizada     |
| Verificação      | G:J     | STATUS = VERIFICAR                          |
| Booleana         | M:P     | STATUS = FALSE                              |

---

## Saída esperada

Relatório gerado em `reports/etl_report_YYYYMMDD_HHMMSS.txt`:

```
============================================================
  RELATÓRIO DE MONITORAMENTO ETL — 22/06/2026 às 08:10
============================================================

⚠️  2 problema(s) encontrado(s):

── TABELA PRINCIPAL (C:E) ──────────────────────────────
   Total de registros : 16
   OK                 : 15
   Problemas          : 1

   Detalhes dos problemas:
   • POSTO MAGNOLIA 12
     Data    : 19/06/2026 15:53
     Problema: Status: VERIFICAR
...
```
