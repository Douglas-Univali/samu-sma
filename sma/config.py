"""
Configuração do cenário da simulação SAMU-SMA.

Tudo que define "o mundo" fica aqui: tamanho da cidade, hospitais, ambulâncias,
taxas de chamados e os eventos roteirizados usados na demonstração.
Alterar estes valores muda o cenário sem mexer no código dos agentes.
"""

# ---------------------------------------------------------------- plataforma
DOMINIO = "localhost"          # domínio XMPP (servidor embutido do SPADE)
SENHA_PADRAO = "sma2026"       # senha usada no auto-registro dos agentes
PORTA_PAINEL = 8080            # painel web: http://localhost:8080

# ---------------------------------------------------------------- tempo
# 1 tick = 1 minuto simulado. TICK_SEG é quanto 1 tick dura em tempo real.
TICK_SEG = 0.5
DURACAO_TICKS = 150            # 150 min simulados (~75 s reais com TICK_SEG=0.5)
SEED = 42

# ---------------------------------------------------------------- cidade
# Grade 20x20; cada célula ~ 500 m. Linha 0 = norte, coluna 0 = oeste.
LARGURA = 20
ALTURA = 20
ATUALIZA_TRANSITO_A_CADA = 15  # ticks entre mudanças nos congestionamentos
NUM_CONGESTIONAMENTOS = 3      # "manchas" de trânsito lento simultâneas

# ---------------------------------------------------------------- chamados
TAXA_CHAMADOS = 0.10           # probabilidade de uma nova ligação a cada tick
TEMPO_NO_LOCAL = (3, 6)        # minutos de atendimento na cena (min, max)
TEMPO_INTERNACAO = (30, 70)    # minutos até a alta hospitalar (min, max)

# Metas de tempo-resposta (abertura do chamado -> chegada da ambulância), em minutos
METAS_RESPOSTA = {"vermelho": 12, "amarelo": 25, "verde": 45}
PRIORIDADE = {"vermelho": 0, "amarelo": 1, "verde": 2}

# Ligações possíveis (o texto é o que o Agente de Triagem "ouve").
TEXTOS_LIGACOES = [
    "Homem de 58 anos com dor forte no peito e suor frio",
    "Mulher desmaiou na rua e não responde",
    "Acidente de moto, vítima com sangramento intenso",
    "Idosa caiu da escada e não consegue levantar",
    "Criança com febre alta há dois dias",
    "Paciente com falta de ar e chiado no peito",
    "Corte profundo na mão com faca de cozinha",
    "Pressão alta e dor de cabeça forte",
    "Dor abdominal leve desde ontem",
    "Torção no tornozelo jogando futebol",
    "Palpitações e tontura ao levantar",
    "Atropelamento na avenida, vítima consciente",
]

# ---------------------------------------------------------------- hospitais
HOSPITAIS = [
    {"nome": "hosp_central", "rotulo": "Hospital Central", "pos": (10, 10),
     "leitos": 5, "especialidades": ["geral", "trauma", "cardio"]},
    {"nome": "hosp_norte", "rotulo": "Hospital Norte", "pos": (4, 3),
     "leitos": 3, "especialidades": ["geral", "cardio"]},
    {"nome": "hosp_praia", "rotulo": "Hospital da Praia", "pos": (16, 15),
     "leitos": 3, "especialidades": ["geral", "trauma"]},
]

# ---------------------------------------------------------------- frota
# USA = Unidade de Suporte Avançado (médico a bordo) | USB = Suporte Básico
AMBULANCIAS = [
    {"nome": "usa1", "tipo": "USA", "base": (9, 11)},
    {"nome": "usa2", "tipo": "USA", "base": (15, 4)},
    {"nome": "usb1", "tipo": "USB", "base": (3, 5)},
    {"nome": "usb2", "tipo": "USB", "base": (17, 14)},
]

# Ambulância de reforço que entra no sistema durante a execução
# (demonstra sistema aberto: ela se registra no DF e passa a receber CFPs).
REFORCO = {"tick": 70, "nome": "usb3", "tipo": "USB", "base": (5, 16)}

# ---------------------------------------------------------------- eventos roteirizados
# Acidente com múltiplas vítimas: gera vários chamados no mesmo ponto e
# sobrecarrega a frota (fila de prioridade + REFUSE das ambulâncias ocupadas).
EVENTOS = [
    {"tick": 35, "pos": (12, 6), "vitimas": 3,
     "texto": "Colisão entre carro e moto na BR-101, vítima com sangramento intenso"},
]

# ---------------------------------------------------------------- regulação
# Penalidades (em minutos equivalentes) usadas pela função de utilidade do Regulador.
PENALIDADE_USB_EM_VERMELHO = 5   # caso grave atendido sem médico
PENALIDADE_USA_EM_VERDE = 4      # "gastar" a USA em caso leve
PENALIDADE_PREEMPCAO = 3         # desviar uma ambulância que ia para um caso verde
CFP_TIMEOUT_SEG = 1.5            # tempo máximo esperando propostas (tempo real)


# ---------------------------------------------------------------- cenário "cidade grande"
def aplicar_cenario_grande() -> None:
    """Cidade 30x30 com 4 hospitais e 6 ambulâncias (opção do painel / --cidade grande)."""
    global LARGURA, ALTURA, NUM_CONGESTIONAMENTOS, TAXA_CHAMADOS, HOSPITAIS, AMBULANCIAS, REFORCO, EVENTOS
    LARGURA = ALTURA = 30
    NUM_CONGESTIONAMENTOS = 5
    TAXA_CHAMADOS = 0.14
    HOSPITAIS = [
        {"nome": "hosp_central", "rotulo": "Hospital Central", "pos": (15, 15),
         "leitos": 6, "especialidades": ["geral", "trauma", "cardio"]},
        {"nome": "hosp_norte", "rotulo": "Hospital Norte", "pos": (6, 4),
         "leitos": 4, "especialidades": ["geral", "cardio"]},
        {"nome": "hosp_praia", "rotulo": "Hospital da Praia", "pos": (24, 23),
         "leitos": 4, "especialidades": ["geral", "trauma"]},
        {"nome": "hosp_oeste", "rotulo": "Hospital Oeste", "pos": (4, 24),
         "leitos": 3, "especialidades": ["geral", "trauma", "cardio"]},
    ]
    AMBULANCIAS = [
        {"nome": "usa1", "tipo": "USA", "base": (14, 16)},
        {"nome": "usa2", "tipo": "USA", "base": (23, 6)},
        {"nome": "usa3", "tipo": "USA", "base": (6, 22)},
        {"nome": "usb1", "tipo": "USB", "base": (5, 7)},
        {"nome": "usb2", "tipo": "USB", "base": (25, 21)},
        {"nome": "usb3", "tipo": "USB", "base": (16, 26)},
    ]
    REFORCO = {"tick": 70, "nome": "usb4", "tipo": "USB", "base": (8, 15)}
    EVENTOS = [
        {"tick": 35, "pos": (18, 9), "vitimas": 3,
         "texto": "Colisão entre carro e moto na BR-101, vítima com sangramento intenso"},
    ]
