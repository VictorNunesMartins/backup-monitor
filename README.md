# Backup Monitor

[![tests](https://github.com/VictorNunesMartins/backup-monitor/actions/workflows/tests.yml/badge.svg)](https://github.com/VictorNunesMartins/backup-monitor/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)

Dashboard desktop que acompanha relatórios de backup de **qualquer ferramenta** (Veeam, Acronis, Bacula, scripts próprios etc.). Basta apontar o app para a pasta com os relatórios em **CSV ou Excel**. Ele detecta as colunas, padroniza os status e processa os arquivos novos assim que eles aparecem.

> *A desktop dashboard for backup reports from any tool. Point it at a folder of CSV/Excel files: it auto-detects columns, normalizes statuses (PT/EN) and watches for new reports.*

![Dashboard](docs/dashboard.png)

## Funcionalidades

- **Escolha da pasta na interface**: clique em 📁 e selecione onde ficam os relatórios. A escolha fica salva.
- **CSV e Excel**: `.csv`, `.txt`, `.xlsx`, `.xlsm` e `.xls`. O delimitador (`,`, `;` ou tab) e a codificação são detectados sozinhos, e todas as abas de uma planilha são lidas.
- **Detecção automática de colunas**: o app encontra as colunas de *nome*, *status* e *data* pelo cabeçalho ou pelo conteúdo, em português ou inglês. Arquivos sem cabeçalho também funcionam.
- **Status padronizados**: `Sucesso`, `OK` e `Completed` viram **Sucesso**. `Falha`, `Error` e `Failed` viram **Falha**. `Aviso`, `Warning` e `Partial` viram **Aviso**. Textos compostos, como *"Completed with warnings"*, também são classificados.
- **Data flexível**: vem da coluna do relatório. Se não houver, sai do nome do arquivo (`relatorio_2026-07-13.csv`) ou da data de modificação.
- **Tempo real**: arquivos novos ou alterados entram no dashboard sem precisar reiniciar. Funciona com pastas do OneDrive e do Google Drive.
- **Histórico**: gráficos dos últimos 7 ou 30 relatórios.

  ![Gráfico](docs/grafico.png)

- **Alertas**: um banner aparece quando o último relatório tem falhas ou avisos. Opcionalmente, o app também envia e-mail.

## Instalação

Requer **Python 3.10+**.

```bash
git clone https://github.com/VictorNunesMartins/backup-monitor.git
cd backup-monitor
pip install -r requirements.txt
python main.py
```

No primeiro uso, clique em **📁** no canto superior direito e escolha a pasta dos relatórios. O app processa o histórico que já existe e passa a acompanhar os arquivos novos.

## Formatos aceitos

O app lê qualquer tabela com pelo menos uma coluna de nome e uma de status. Estes exemplos funcionam sem nenhuma configuração:

```csv
JobName,Status,Data
VMW - SRV-ARQUIVOS,Success,2026-07-12
VMW - SRV-BANCO,Failed,2026-07-12
```

```csv
Servidor;Resultado;Data
SRV-ARQUIVOS;Sucesso;12/07/2026
SRV-BANCO;Falha;12/07/2026
SRV-EMAIL;Aviso;12/07/2026
```

O equivalente em Excel também funciona, inclusive com várias abas. Há mais exemplos na pasta [`examples/`](examples/).

Para testar a leitura de um arquivo sem abrir a interface:

```bash
python -m backup_monitor.parser examples/relatorio_portugues.csv
```

## Configuração

A configuração e o histórico ficam fora do repositório:

| Sistema | Pasta |
| --- | --- |
| Windows | `%APPDATA%\BackupMonitor\` |
| Linux / macOS | `~/.config/BackupMonitor/` |

O `config.json` é criado pela interface, mas também pode ser editado à mão:

```json
{
  "watch_directory": "D:/Relatorios/Backup",
  "recursive": false,
  "extensions": [".csv", ".txt", ".xlsx", ".xlsm", ".xls"],
  "column_map": {
    "name": "Job Name",
    "status": "Last Result",
    "date": "Creation Time"
  },
  "status_overrides": {
    "backup parcial": "Warning",
    "expirado": "Failed"
  },
  "refresh_interval_minutes": 5
}
```

| Chave | Descrição |
| --- | --- |
| `watch_directory` | Pasta monitorada (também pode ser escolhida pelo botão 📁). |
| `recursive` | `true` para incluir as subpastas. |
| `extensions` | Extensões de arquivo aceitas. |
| `column_map` | Nome exato do cabeçalho de cada coluna. Com `null`, a detecção é automática. |
| `status_overrides` | Classificação manual de textos de status. Valores: `Success`, `Failed`, `Warning` ou `Other`. |
| `refresh_interval_minutes` | Intervalo de atualização automática do dashboard. |

### Alertas por e-mail (opcional)

O e-mail só é enviado se estas variáveis de ambiente estiverem definidas antes de abrir o app:

```bash
SMTP_HOST=smtp.seudominio.com
SMTP_PORT=465                         # ou 587 (STARTTLS)
SMTP_USER=alertas@seudominio.com
SMTP_PASS=********
MAIL_TO=suporte@seudominio.com
MAIL_FROM=alertas@seudominio.com      # opcional; padrão = SMTP_USER
MAIL_SUBJECT="Backup Monitor - Alerta" # opcional
```

Quando um relatório novo tem jobs em **Falha** ou **Aviso**, o app envia um e-mail. O mesmo conjunto de alertas não é enviado duas vezes.

## Gerar executável (Windows)

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --name BackupMonitor main.py
```

O executável fica em `dist/BackupMonitor.exe` e a configuração é feita na primeira execução.

## Estrutura do projeto

```
backup-monitor/
├── main.py                  # ponto de entrada (python main.py)
├── backup_monitor/
│   ├── app.py               # inicialização (logging + Qt)
│   ├── config.py            # configuração persistente
│   ├── parser.py            # leitura de CSV/Excel e detecção de colunas
│   ├── status.py            # padronização de status (PT/EN)
│   ├── database.py          # histórico em SQLite
│   ├── watcher.py           # monitoramento da pasta
│   ├── notifier.py          # alertas por e-mail (opcional)
│   └── ui/
│       ├── main_window.py   # janela principal
│       ├── widgets.py       # cards, gráfico e banner
│       └── theme.py         # cores e estilos
├── examples/                # relatórios de exemplo
├── tests/                   # testes (pytest)
└── docs/                    # imagens do README
```

## Desenvolvimento

```bash
pip install -e ".[dev]"
pytest          # testes
ruff check .    # lint
```

## Licença

[MIT](LICENSE)
