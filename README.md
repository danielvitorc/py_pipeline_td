# py_pipeline_td

Pipeline Python de conciliação entre a base **TD** (matrículas) e a base **RM/SRA** (colaboradores), com distribuição automática dos e-mails recebidos do sistema de gestão para os responsáveis de cada setor.

---

## Contexto do problema

A empresa opera com dois sistemas de RH que não se comunicam:

- **Base TD** (`ARQUIVO_BASE_A`) — sistema legado que contém colaboradores **antigos** com suas matrículas originais. Colaboradores admitidos após a migração para o sistema atual não aparecem aqui; eles existem apenas na base RM com uma chapa nova.

- **Base RM/SRA** (`ARQUIVO_BASE_B`) — sistema atual, com os dados operacionais de todos os colaboradores (setor, função, situação na folha). Usa a **chapa** como identificador próprio. Colaboradores antigos convivem aqui com os novos, mas a chapa não corresponde à matrícula legada.

- **Sistema de gestão** — sistema que gera as notificações de desconto autorizado. Foi configurado na época em que a base TD era o sistema principal e referencia as matrículas antigas. Colaboradores antigos que não puderam ter suas matrículas atualizadas continuam sendo enviados com o identificador legado; colaboradores novos, admitidos já no sistema RM, são enviados com a chapa.

Esse cenário híbrido — parte dos colaboradores identificados por matrícula antiga, parte por chapa — é o problema central que o pipeline resolve.

---

## Visão geral

O projeto resolve dois problemas operacionais:

1. **Conciliação de bases** — como parte dos colaboradores é identificada por matrícula antiga (base TD) e outra parte só existe na base RM com chapa nova, não há como cruzar as bases por identificador diretamente. O pipeline associa as duas pelo **nome normalizado** do colaborador, carregando a matrícula TD para dentro do consolidado RM. O resultado é um arquivo único com matrícula antiga + chapa + setor por colaborador.

2. **Roteamento de e-mails** — o sistema de gestão envia notificações com a matrícula antiga para colaboradores antigos e com a chapa para colaboradores novos. O pipeline extrai esse número do corpo da mensagem, busca no consolidado primeiro pela coluna `Matricula` (cobre os antigos) e, se não encontrar, tenta a coluna `Chapa` (cobre os novos). Com o setor resolvido, encaminha o e-mail original para os responsáveis cadastrados, marcando a mensagem como processada para evitar retrabalho.

---

## Fluxo

```
                        ┌─────────────────────────────┐
  data/base_td.xlsx ──► │                             │
                        │        td-merge             │──► exports/sra-merge/MERGE-YYYY-MM-DD.xlsx
  data/base_rm.xlsx ──► │                             │
                        └─────────────────────────────┘
                                      │
                              consolidado atualizado
                                      │
                                      ▼
                        ┌─────────────────────────────┐
  IMAP (Sistema de Gestão) ──► │                             │
                        │        td-emails            │──► SMTP ──► destinatários do setor
  config/setores.json ──► │                           │
                        └─────────────────────────────┘
```

### Etapas do merge (`td-merge`)

| # | Etapa | Detalhe |
|---|-------|---------|
| 1 | Leitura | Bases TD e RM lidas como texto puro (`dtype=str`) para evitar conversão de matrículas em float |
| 2 | Normalização | Nomes são normalizados (sem acentos, maiúsculas, sem caracteres especiais) para tolerância a diferenças de grafia |
| 3 | Associação | Cada linha da RM é cruzada com a base TD pelo nome; homônimos são desempatados por função ou departamento |
| 4 | Filtro | Demissões anteriores à janela configurada (padrão: 2 meses) são descartadas |
| 5 | Exportação | Consolidado salvo em `exports/sra-merge/MERGE-YYYY-MM-DD.xlsx` |

### Etapas da rotina de e-mails (`td-emails`)

| # | Etapa | Detalhe |
|---|-------|---------|
| 1 | Verificação | Localiza o consolidado mais recente; se ausente, executa o merge antes de continuar |
| 2 | Busca IMAP | Filtra mensagens **não lidas dos últimos 2 dias** pelo remetente configurado (`EMAIL_REMETENTE_FILTRO`). A janela de 2 dias garante que e-mails recebidos com o serviço desligado não sejam perdidos ao religar |
| 3 | Extração | Número do colaborador extraído do corpo via regex; pode ser matrícula antiga (colaboradores antigos) ou chapa (colaboradores novos) |
| 4 | Resolução | Setor buscado no consolidado pela coluna `Matricula` (cobre colaboradores antigos); se não encontrar, tenta `Chapa` (cobre colaboradores novos, admitidos já no sistema RM) |
| 5 | Encaminhamento | HTML original encaminhado por SMTP aos destinatários do setor em `config/setores.json` |
| 6 | Marcação | Mensagem marcada como lida (`\Seen`) após o encaminhamento para não ser processada novamente |

---

## Estrutura do projeto

```
py_pipeline_td/
├── src/pipeline_td/
│   ├── __init__.py
│   ├── config.py          # Settings validado — único ponto de leitura do .env
│   ├── domain/
│   │   ├── normalizacao.py  # funções puras: nomes, matrículas, datas (sem I/O)
│   │   ├── conciliacao.py   # regras de cruzamento, filtro e montagem do consolidado
│   │   └── modelos.py       # RegistroSaida (TypedDict), ResumoMerge, ResumoEmails
│   ├── sources/
│   │   ├── excel.py         # leitura/escrita de planilhas (pandas isolado aqui)
│   │   └── imap_smtp.py     # ClienteEmail, extração de matrícula, envio SMTP
│   ├── services/
│   │   ├── merge_service.py   # orquestra conciliação e exportação
│   │   └── email_service.py   # orquestra rotina IMAP/SMTP com injeção do cliente
│   └── cli.py               # comandos: merge / emails / setores
│
├── config/                  # ⚠️ não versionado (dados sensíveis)
│   ├── setores.json         # roteamento setor → destinatários (preencher localmente)
│   └── setores.example.json # modelo de estrutura do arquivo acima
│
├── scripts/
│   └── gerar_setores.py     # regenera config/setores.json preservando e-mails existentes
│
├── tests/
│   ├── test_normalizacao.py   # 4 testes: normalização e conversão de datas
│   ├── test_conciliacao.py    # 2 testes: associação por nome, filtro de demissão
│   └── test_email_service.py  # 2 testes: roteamento com cliente dublê (sem rede)
│
├── .github/workflows/ci.yml  # CI: lint + testes a cada push/pull request
├── Makefile                  # atalhos para os comandos mais usados
├── pyproject.toml            # dependências, entry points, configuração ruff/mypy
├── .env.example              # contrato de variáveis de ambiente (sem segredos)
└── README.md
```

A camada `domain/` não conhece pandas, IMAP, SMTP nem sistema de arquivos. Isso permite testar todas as regras de negócio sem dependências externas e substituir qualquer adaptador sem tocar nas regras.

---

## Pré-requisitos

- Python 3.13+
- [Poetry](https://python-poetry.org/) para gerenciamento de dependências
- Conta de e-mail com acesso IMAP/SMTP habilitado (Gmail: requer App Password)

---

## Instalação

```bash
git clone <url-do-repositorio>
cd py_pipeline_td

poetry install --with dev
```

---

## Configuração

### 1. Variáveis de ambiente

```bash
cp .env.example .env
```

Edite o `.env` com os valores do seu ambiente:

| Variável | Obrigatória | Padrão | Descrição |
|----------|:-----------:|--------|-----------|
| `ARQUIVO_BASE_A` | ✓ | — | Caminho da planilha TD (fonte das matrículas) |
| `ARQUIVO_BASE_B` | ✓ | — | Caminho da planilha RM/SRA (fonte dos colaboradores) |
| `PASTA_EXPORTS` | ✓ | — | Pasta raiz das exportações |
| `PASTA_SAIDA` | | `<PASTA_EXPORTS>/sra-merge` | Pasta onde o consolidado é gravado |
| `PLANILHA_VERIFICACAO` | | `<PASTA_SAIDA>/MERGE-*.xlsx` | Caminho exato ou padrão glob do consolidado (o mais recente é escolhido) |
| `ARQUIVO_SETORES` | | `config/setores.json` | Caminho do JSON de roteamento por setor |
| `EMAILS_SEM_SETOR` | | `""` | Destinatários de contingência (separados por vírgula) quando a matrícula não resolve setor ou o setor não tem mapeamento |
| `IMAP_SERVER` | | `""` | Servidor IMAP (ex.: `imap.gmail.com`) |
| `SMTP_SERVER` | | `""` | Servidor SMTP (ex.: `smtp.gmail.com`) |
| `SMTP_PORTA` | | `465` | Porta SMTP com SSL |
| `EMAIL_USER` | | `""` | Conta de automação |
| `EMAIL_PASS` | | `""` | Senha ou App Password |
| `EMAIL_REMETENTE_FILTRO` | | `""` | Remetente cujas mensagens serão processadas |
| `IMAP_FLAG_PROCESSADO` | | `PROCESSED_OK` | Flag IMAP aplicada após o encaminhamento |
| `DIAS_JANELA_BUSCA` | | `2` | Janela retroativa de busca no IMAP (dias) |
| `INTERVALO_LOOP_SEGUNDOS` | | `300` | Intervalo entre ciclos no modo monitoramento |

> **Gmail**: ative o acesso IMAP nas configurações da conta e gere uma [App Password](https://support.google.com/accounts/answer/185833) para usar em `EMAIL_PASS`.

### 2. Mapeamento de setores

```bash
cp config/setores.example.json config/setores.json
```

Edite o `config/setores.json` com os setores e destinatários do seu ambiente:

```json
{
  "Nome do Setor": ["responsavel@empresa.com", "gestor@empresa.com"],
  "Outro Setor": ["outro@empresa.com"]
}
```

As chaves devem ser exatamente iguais aos valores da coluna `Desc. Depto` do consolidado. Para listar os setores disponíveis:

```bash
make setores
# ou: poetry run td-setores
```

> ⚠️ Os arquivos `.env` e `config/setores.json` **não são versionados** por conterem dados sensíveis (credenciais e e-mails internos).

---

## Uso

### Comandos disponíveis

```bash
make merge          # executa a conciliação e exporta o consolidado
make emails         # processa um ciclo da rotina de e-mails
make monitorar      # inicia a rotina em loop contínuo
make setores        # lista os setores distintos do consolidado mais recente
make gerar-setores  # regenera config/setores.json preservando e-mails já cadastrados
```

Ou diretamente via entry points:

```bash
poetry run td-merge
poetry run td-emails
poetry run td-emails --monitorar
poetry run td-setores
```

Flags adicionais:

```bash
poetry run td merge --base-td outro/arquivo_td.xlsx  # base TD alternativa
poetry run td merge --base-rm outro/arquivo_rm.xlsx  # base RM alternativa
poetry run td -v merge                                # logs em nível DEBUG
```

### Saída do merge

```
Arquivo gerado: exports/sra-merge/MERGE-2026-12-18.xlsx
Total de registros: 5619
Com matricula associada: 3815
Sem correspondencia no TD: 1804
Descartados (demissao antes de 18/10/2026): 10257
```

O consolidado contém as colunas: `Filial`, `Matricula`, `Chapa`, `Nome completo`, `Desc.Funcao`, `Desc. Depto`, `Sit. Folha`, `Dt. Demissao`.

### Saída da rotina de e-mails

```
Planilha usada: exports/sra-merge/MERGE-2026-12-18.xlsx
Mensagens analisadas: 16
Ignoradas por flag: 0
Encaminhadas: 14
Sem matricula: 1
Sem setor na planilha: 1
```

---

## Qualidade

```bash
make test   # 8 testes (normalização, conciliação, roteamento sem rede)
make lint   # ruff (estilo e imports)
make tipo   # mypy no domínio (regras puras)
make fmt    # formata com ruff
```

O CI (GitHub Actions) roda lint e testes automaticamente a cada push e pull request para a branch `main`.

---

## Dependências

| Pacote | Uso |
|--------|-----|
| `pandas` | Leitura, transformação e exportação das planilhas Excel |
| `openpyxl` | Engine de leitura/escrita `.xlsx` usada pelo pandas |
| `imap-tools` | Acesso IMAP com API de alto nível (busca, flags, corpo HTML) |
| `python-decouple` | Leitura de variáveis do `.env` com cast e valores padrão |

Dependências de desenvolvimento: `pytest`, `ruff`, `mypy`.
