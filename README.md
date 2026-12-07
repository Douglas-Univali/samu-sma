# SAMU-SMA — Sistema Multiagente para regulação de ambulâncias

**Página do projeto:** https://douglas-univali.github.io/samu-sma/

Trabalho de Sistemas Multiagentes. Uma central do SAMU simulada por **agentes em Python (SPADE)** que
conversam por mensagens **FIPA-ACL**: a Triagem recebe as ligações e classifica a gravidade, o Regulador
escolhe a ambulância por **Contract Net**, negocia o leito com os hospitais e acompanha cada missão
até a entrega do paciente. Tudo pode ser acompanhado ao vivo num **painel web**.

![Painel](docs/painel.png)

---

## Sumário

1. [Requisitos](#1-requisitos)
2. [Instalação](#2-instalação)
3. [Como rodar](#3-como-rodar)
4. [Usando o painel](#4-usando-o-painel)
5. [Os agentes](#5-os-agentes)
6. [O ambiente](#6-o-ambiente)
7. [A comunicação](#7-a-comunicação-fipa-acl)
8. [Testes](#8-testes)
9. [Estrutura do projeto](#9-estrutura-do-projeto)
10. [Configurando o cenário](#10-configurando-o-cenário)
11. [Problemas comuns](#11-problemas-comuns)

---

## 1. Requisitos

* Um computador com **Windows 10/11**, **Linux** ou **macOS** e **internet** (só na primeira vez, para baixar as bibliotecas).
* **Python 3.10, 3.11, 3.12, 3.13 ou 3.14**. Recomendamos o **3.12**.
  O **3.15 não serve**: a biblioteca de agentes (SPADE 4.1.4) ainda não instala nele.
* Um navegador (Chrome, Edge, Firefox...).

Não precisa instalar mais nada: o servidor de mensagens XMPP já vem embutido no SPADE.

## 2. Instalação passo a passo (PC sem nada instalado)

### Passo 1: instalar o Python 3.12

**Windows**

1. Abra https://www.python.org/downloads/release/python-31210/
2. Role até **Files** e clique em **Windows installer (64-bit)**.
3. Abra o arquivo baixado. **Na primeira tela, marque a caixa "Add python.exe to PATH"** (fica embaixo).
4. Clique em **Install Now** e espere terminar. Depois clique em **Close**.

Para conferir, abra o **PowerShell** (menu Iniciar → digite `powershell` → Enter) e rode:

```powershell
py -0
```

Deve aparecer uma linha com `3.12`. Se você já tinha outro Python, ele aparece também; não tem problema.

**Linux (Ubuntu/Debian)**

```bash
sudo apt update
sudo apt install python3 python3-venv python3-pip
python3 --version        # precisa ser 3.10 a 3.14
```

**macOS**: baixe e instale o **macOS 64-bit universal2 installer** na mesma página do Python 3.12.

### Passo 2: descompactar o projeto

1. Clique com o botão direito no `.zip` → **Extrair tudo...** → **Extrair**.
2. Entre na pasta extraída até ver os arquivos `iniciar.bat`, `painel.py` e `README.md`.

> **Importante:** não rode o projeto de dentro do `.zip` sem extrair. Evite também pastas sincronizadas
> com OneDrive se der erro de permissão; a Área de Trabalho ou `C:\samu_sma` funcionam bem.

### Passo 3: rodar

**Windows (jeito fácil):** dê **dois cliques em `iniciar.bat`**.

* Na primeira vez ele cria o ambiente e instala as bibliotecas (de 1 a 3 minutos, precisa de internet).
* Depois o painel abre sozinho no navegador em `http://localhost:8080`.
* Nas próximas vezes abre direto, em poucos segundos.
* Se o Windows mostrar "O Windows protegeu o computador", clique em **Mais informações → Executar assim mesmo**.
* **Não feche a janela preta** enquanto estiver usando o painel. Para encerrar, feche-a.

**Linux/macOS:** abra o terminal na pasta do projeto e rode `bash iniciar.sh`.

No painel, clique em **Iniciar simulação**. Nada roda antes disso.

### Instalação manual (se preferir digitar os comandos)

Abra o PowerShell **dentro da pasta do projeto** (no Explorador de Arquivos, clique na barra de endereço,
digite `powershell` e aperte Enter). Depois rode um comando de cada vez:

```powershell
py -3.12 -m venv venv
.\venv\Scripts\python -m pip install -r requirements.txt
$env:PYTHONUTF8=1
.\venv\Scripts\python painel.py --abrir
```

Linux/macOS:

```bash
python3 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python painel.py --abrir
```

Os comandos chamam o Python de dentro do `venv` diretamente, então não é preciso "ativar" o ambiente
(no Windows, o `activate` costuma ser bloqueado pela política de scripts).

## 3. Como rodar

### Painel web interativo (recomendado)

Dois cliques em `iniciar.bat` (ou `bash iniciar.sh`). Abre `http://localhost:8080`.
Clique em **Iniciar simulação**. Para encerrar: feche a janela preta ou aperte `Ctrl+C` nela.

### Simulação no terminal

No PowerShell, dentro da pasta, troque `python` por `.\venv\Scripts\python` (Linux/macOS: `venv/bin/python`).


| Comando | O que faz |
|---|---|
| `python main.py` | 150 minutos simulados (cerca de 75 s) com cada mensagem ACL impressa no terminal |
| `python main.py --tick 0.2` | mais rápido (segundos reais por minuto simulado) |
| `python main.py --estrategia simples` | linha de base: fila por ordem de chegada e ambulância mais próxima |
| `python main.py --cidade grande` | cidade 30×30 com 4 hospitais e 6 + 1 ambulâncias |
| `python main.py --seed 7` | outro sorteio de ligações e trânsito |
| `python main.py --sem-painel --silencioso --tick 0.05` | execução rápida, só o relatório final |
| `python comparar.py` | compara as estratégias `simples` e `utilidade` em várias seeds (cerca de 1 min) |

No fim de cada execução o relatório é impresso e salvo em `resultados/relatorio_<estrategia>_seed<seed>.json`.

## 4. Usando o painel

**Quadro principal**
* **Tempo simulado**: minuto atual e duração total, com barra de progresso.
* **Indicadores**: chamados recebidos, aguardando ambulância, em atendimento e concluídos.
* **Mapa da cidade**: vítimas (cor = gravidade), ambulâncias (azul = USA, roxo = USB), hospitais,
  bases e trânsito. Cada agente mostra um resumo curto do que está fazendo.
  **Passe o mouse** sobre um agente para ver os detalhes; **clique** para ver o histórico dele.
* **Mensagens no mapa**: cada mensagem ACL aparece como um ponto que viaja de quem enviou para quem
  recebeu (cor = tipo: amarelo pedido de propostas, rosa proposta, verde aceite, vermelho recusa).
  Triagem e Regulador ficam na **Central 192**, o quadrado amarelo no canto do mapa.

**Controles (embaixo do mapa)**

| Controle | Função |
|---|---|
| Iniciar simulação | começa uma simulação nova com as configurações escolhidas |
| Pausar / Continuar | congela e retoma os agentes |
| Reiniciar | recomeça do zero |
| Encerrar | interrompe a simulação |
| Velocidade | de 0,5× a 16×, pode mudar durante a execução |
| Mensagens no mapa | liga ou desliga a animação das mensagens entre agentes |
| Resumos | liga ou desliga as etiquetas no mapa |
| Configurações | cidade (padrão ou grande), estratégia, semente e duração |
| Linha do tempo | −10 min, −1 min, +1 min, arrastar a barra e **Ao vivo**: revê qualquer minuto já simulado |
| Nova ligação | digite o relato de uma ligação e clique em **Ligar para o 192**; em **Local** dá para clicar no mapa e escolher onde está a vítima (senão o local é sorteado). A ligação passa pela Triagem e pelo Regulador como qualquer outra; o link que aparece abre o chamado no Histórico |

**Coluna da direita**: legenda, cada ambulância (tipo, estado e o que está fazendo) e cada hospital
(especialidades, leitos, ambulância chegando com qual paciente e pacientes internados).

**Abas de baixo**

* **Histórico**: tudo o que aconteceu, minuto a minuto, em ordem cronológica, com quem fez, para quem e
  o quê. Filtros por tipo (chamados, mensagens, sensores e atuadores, ambiente), por agente e por
  chamado. Clique numa mensagem para ver os dados que ela carregava.
* **Chamados**: tabela com gravidade, ocorrência, ambulância, hospital e tempo até a chegada.
* **Indicadores**: tempos médios por gravidade, metas, vagas zero, desvios e mensagens.
* **Agentes**: ficha de cada agente (objetivo, prioridades, sensores, atuadores, comportamentos e
  comunicação) e as propriedades do ambiente.
* **Comparar estratégias**: roda a estratégia `simples` e a `utilidade` com as mesmas sementes (até 5)
  e mostra cada indicador lado a lado, com o melhor em verde (diferença menor que 5% conta como empate).
  Usa a cidade e a duração das Configurações; cerca de 15 s por execução. Encerra a simulação em
  andamento, porque as duas não podem rodar ao mesmo tempo.

**Resultado de referência** (`python comparar.py --seeds 1 2 3`, 150 min, cidade padrão):

| Indicador | simples | utilidade |
|---|---|---|
| Graves atendidos por USA | 36% | 61% |
| Graves dentro da meta (12 min) | 61% | 56% |
| Tempo médio até a vítima: graves | 13,1 min | 13,7 min |
| Tempo médio até a vítima: leves | 8,9 min | 14,8 min |
| Espera média na fila do regulador | 0,9 min | 2,3 min |

A estratégia `utilidade` manda bem mais USA (com médico) para os casos graves e põe os graves na frente
da fila; o preço é esperar um pouco mais pela USA e deixar os leves para depois. Os números variam um
pouco de uma execução para outra, porque os agentes trocam mensagens em paralelo.

## 5. Os agentes

| Agente | Qtd. | Objetivo | Sensores | Atuadores | Tipo |
|---|---|---|---|---|---|
| **Triagem** (atendente 192) | 1 | classificar cada ligação em gravidade e especialidade | linha telefônica | mensagens ao Regulador | reativo simples (regras) |
| **Regulador** | 1 | dar ambulância e leito a todo chamado, priorizando os graves | nenhum (só mensagens) | CFP, ACCEPT/REJECT, INFORM | baseado em utilidade |
| **Ambulância** (USA/USB) | 4 + 1 reforço | chegar rápido, atender e levar ao hospital | GPS e trânsito local | mover, sinalizar estado, embarcar/desembarcar | baseado em objetivos (máquina de estados) |
| **Hospital** | 3 | receber pacientes compatíveis sem estourar a capacidade | ocupação dos leitos | reservar, internar, dar alta | reativo baseado em modelo |
| **DF** (páginas amarelas) | 1 | permitir que os agentes se encontrem | — | mensagens | reativo |
| **Monitor** | 1 | medir o desempenho e alimentar o painel | avisos dos agentes | API web e relatório | observador |

**Prioridades do Regulador** (estratégia `utilidade`): fila grave → moderada → leve; custo de cada
proposta = tempo de chegada + 5 min se for USB num caso grave + 4 min se for USA num caso leve
+ 3 min se desviar uma ambulância. Caso grave pode desviar uma ambulância que ia para um caso leve.
Sem leito em nenhum hospital, aciona a **vaga zero**.

## 6. O ambiente

Cidade em grade 20×20 (cada quadra ≈ 500 m; 1 passo = 1 minuto).
**Parcialmente observável · estocástico · sequencial · dinâmico · discreto · multiagente cooperativo.**
Ligações aleatórias, trânsito que muda a cada 15 minutos, acidente com 3 vítimas no minuto 35 e
ambulância de reforço no minuto 70.

## 7. A comunicação (FIPA-ACL)

* **FIPA-Subscribe**: o Regulador assina o DF e é avisado quando uma ambulância ou um hospital entra.
* **FIPA-Request**: Triagem → Regulador (REQUEST/AGREE); Ambulância → Regulador (pedido de leito).
* **Contract Net (ambulâncias)**: CFP → PROPOSE(tempo de chegada)/REFUSE → ACCEPT/REJECT → INFORM/FAILURE.
* **Contract Net (leitos)**: CFP → PROPOSE(leitos, distância)/REFUSE → ACCEPT → INFORM ou FAILURE (se o
  leito foi ocupado entre a proposta e o aceite, o Regulador tenta o próximo hospital).
  Sem leito em lugar nenhum: **vaga zero** (REQUEST obrigatório ao hospital apto mais próximo).
* **Renegociação**: um caso grave pode desviar uma ambulância que ia para um caso leve.

Ontologias: `registro`, `chamado`, `despacho`, `leito`, `missao`, `monitoramento`.

## 8. Testes

```powershell
$env:PYTHONUTF8=1
.\venv\Scripts\python -m unittest discover -s tests -v
```

20 testes, cerca de 45 s:

| Arquivo | O que verifica |
|---|---|
| `tests/test_triagem.py` | cada relato do cenário é classificado como esperado, inclusive em maiúsculas e sem acento |
| `tests/test_acl.py` | o conteúdo das mensagens chega intacto e o Sniffer registra tudo |
| `tests/test_ambiente.py` | linha telefônica, evento com várias vítimas, ciclo do leito e dados do painel |
| `tests/test_simulacao.py` | simulação completa em 3 cenários: cada ligação vira chamado com o mesmo texto, chega ao Regulador, vai para um hospital com a especialidade certa, na ordem certa, sem leito reservado duas vezes |

## 9. Estrutura do projeto

```
samu_sma/
├── main.py                 simulação (terminal): sobe o XMPP, os agentes e o relógio do ambiente
├── iniciar.bat             prepara o ambiente e abre o painel (Windows, dois cliques)
├── iniciar.sh              o mesmo para Linux/macOS
├── painel.py               painel web interativo
├── comparar.py             compara as estratégias em várias seeds
├── requirements.txt
├── sma/
│   ├── config.py           cenário: cidade, hospitais, frota, taxas, eventos, penalidades
│   ├── ambiente.py         cidade, sensores, atuadores e histórico de ações
│   ├── acl.py              performativas, ontologias, mensagens e Sniffer
│   ├── agentes/            um arquivo por agente (base, df, triagem, regulador, ambulancia, hospital, monitor)
│   └── web/
│       ├── servidor.py     servidor do painel (inicia e controla as simulações)
│       ├── painel.html
│       └── static/         painel.css e painel.js
├── tests/                  testes automáticos
├── docs/                   imagens
└── resultados/             relatórios gerados (criada automaticamente)
```

## 10. Configurando o cenário

Tudo em `sma/config.py`: tamanho da cidade, hospitais (posição, leitos, especialidades), ambulâncias
(tipo e base), taxa de ligações, textos das ligações, metas de tempo, eventos roteirizados e
penalidades do Regulador. A função `aplicar_cenario_grande()` define a cidade 30×30.

Ao incluir um texto novo de ligação, inclua também o resultado esperado em `tests/test_triagem.py`.

## 11. Problemas comuns

| Sintoma | Solução |
|---|---|
| `iniciar.bat` diz que não encontrou o Python | instale o Python 3.12 (passo 1) marcando **Add python.exe to PATH**; feche e abra o `iniciar.bat` de novo |
| `'py' não é reconhecido` / `'python' não é reconhecido` | o Python não foi instalado ou faltou marcar **Add python.exe to PATH**: rode o instalador de novo, escolha **Modify** e marque essa opção, ou reinstale |
| Ao digitar `python` abre a Microsoft Store | é um atalho do Windows, não o Python de verdade: instale pelo python.org (passo 1) |
| `No matching distribution found for spade==4.1.4` | o Python é 3.15 ou mais novo: instale o 3.12 e apague a pasta `venv` (o `iniciar.bat` usa o 3.12 sozinho) |
| `No Python at '...'` ou erro logo ao abrir | a pasta `venv` veio de outro computador ou de um Python que foi removido: apague a pasta `venv` e rode o `iniciar.bat` de novo |
| `execução de scripts foi desabilitada` ao rodar `activate` | não precisa ativar: use `iniciar.bat` ou os comandos com `.\venv\Scripts\python` |
| Erro de acentuação (`UnicodeEncodeError`) | rode `$env:PYTHONUTF8=1` antes (o `iniciar.bat` já faz isso) |
| Firewall do Windows pergunta sobre o Python | pode clicar em **Permitir** (é só a conexão local do painel) ou cancelar; funciona dos dois jeitos |
| O navegador não abriu sozinho | abra manualmente `http://localhost:8080` |
| Porta 8080 ocupada | `.\venv\Scripts\python painel.py --abrir --porta 9000` e abra `http://localhost:9000` |
| Painel parado em "Iniciando agentes…" | aguarde uns 5 s; se continuar, veja as mensagens na janela preta |
| "Ligar para o 192" desativado | a simulação precisa estar rodando e ao vivo (não pausada na linha do tempo) |

### Ao enviar o projeto em `.zip`

**Não inclua a pasta `venv`** (nem `__pycache__`): ela só funciona no computador onde foi criada e pesa
centenas de MB. Quem receber o `.zip` só precisa dar dois cliques em `iniciar.bat`, que cria o `venv` de novo.
