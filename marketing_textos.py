"""Conjunto pronto da tela Marketing, escrito a partir das soluções publicadas em ativasolucoestech.com.br.

Só entra aqui o que o portal afirma: sem preços, clientes, prazos ou resultados. Depois de incluído no banco, cada item é
da pessoa, que pode mudar ou excluir.
"""


def _material(nome, servico, figura, cor, chamada, apoio, texto):
    return {"nome": nome, "servico": servico, "figura": figura, "cor": cor, "chamada": chamada, "apoio": apoio, "texto": texto}


MATERIAIS = (
    _material("Painel de LED", "Painel de LED", "Painel de LED", "Azul-noite", "Sua marca em grande formato",
              "Locação de painéis de LED para feiras, congressos e eventos, do projeto à operação.",
              "Olá, {nome}! Vai ter evento, feira ou congresso por aí?\n\n*Locamos painéis de LED* em estrutura modular, com projeto, "
              "montagem, operação e desmontagem feitos pela nossa equipe.\n\nMe conte a data e o local que preparamos uma proposta."),
    _material("Totens", "Totens interativos", "Totens", "Marfim", "Atendimento ao alcance do toque",
              "Totens com tela touch para credenciamento, autoatendimento e informação ao público.",
              "Olá, {nome}! Nossos *totens com tela touch* ajudam a receber o público, orientar visitantes e agilizar o "
              "credenciamento e o autoatendimento.\n\nQuer ver qual modelo serve para o seu espaço?"),
    _material("Sonorização", "Sonorização", "Som", "Marfim", "Clareza para cada palavra",
              "Sonorização dimensionada para o público, o ambiente e a programação do seu evento.",
              "Olá, {nome}! Fazemos a *sonorização de eventos corporativos, shows e celebrações*, com caixas, microfonia e "
              "operação dimensionadas para o seu ambiente.\n\nPosso montar uma proposta para o seu próximo evento?"),
    _material("Iluminação cênica", "Iluminação cênica", "Iluminação", "Azul-noite", "Luz que transforma o palco",
              "Iluminação para apresentações, shows e eventos corporativos.",
              "Olá, {nome}! A *iluminação cênica* valoriza o palco, cria o clima do evento e dá destaque à sua marca.\n\n"
              "Trabalhamos com moving heads, par LED e controle DMX. Me conte como é o seu evento que indicamos a melhor composição."),
    _material("Palco e box truss", "Estruturas para eventos", "Estrutura e palco", "Marfim", "A base do seu evento",
              "Box truss e palco praticável para palcos, pórticos e estandes.",
              "Olá, {nome}! Montamos *estruturas de box truss e palcos praticáveis* para palcos, pórticos e estandes, "
              "integrando iluminação, painéis e cenografia.\n\nQuer um orçamento? Me diga as medidas e a data."),
    _material("Internet", "Internet para eventos", "Internet", "Azul-noite", "Internet onde seu evento estiver",
              "Conexão via satélite ou link dedicado, com equipamentos de rede e equipe técnica.",
              "Olá, {nome}! Levamos *internet para eventos* por satélite, inclusive em áreas rurais e locais remotos, ou por link "
              "dedicado de fibra.\n\nTambém locamos roteadores, switches e computadores. Onde será o seu evento?"),
    _material("Energia e clima", "Energia e climatização", "Energia e clima", "Marfim", "Energia estável, ambiente agradável",
              "Locação de geradores e climatização para eventos, feiras e contingência.",
              "Olá, {nome}! Fazemos a *locação de geradores e de climatização* para eventos, feiras, tendas e salas técnicas, com "
              "dimensionamento, montagem e operação.\n\nMe conte o que você precisa que preparamos uma proposta."),
    _material("Filas e atendimento", "Sistema AtivaSGA", "Fila de atendimento", "Marfim", "Filas organizadas do início ao fim",
              "Senhas por totem ou QR Code, painel na TV e relatórios em tempo real.",
              "Olá, {nome}! O *AtivaSGA* organiza filas e atendimento: a senha sai no totem ou por QR Code, a chamada aparece na TV e "
              "você acompanha os relatórios em tempo real.\n\nQuer ver uma demonstração?"),
    _material("Credenciamento", "Sistema AtivaSGE", "Crachá", "Terracota", "Credenciamento sem complicação",
              "Inscrições, check-in por QR Code, impressão de crachás e certificados digitais.",
              "Olá, {nome}! Com o *AtivaSGE* você cuida das inscrições, do check-in por QR Code, da impressão de crachás e dos "
              "certificados do seu evento em um só sistema.\n\nPosso mostrar como funciona?"),
    _material("Pedidos e vendas", "Sistema AtivaPOS", "Pedidos", "Terracota", "Venda pelo seu próprio canal",
              "Cardápio digital, totem, tela da cozinha e delivery em um só sistema.",
              "Olá, {nome}! O *AtivaPOS* reúne cardápio digital, pedidos em tempo real, tela da cozinha, totem de autoatendimento e "
              "delivery, sem comissão de marketplaces externos.\n\nA instalação acompanha a locação dos equipamentos, conforme "
              "proposta. Quer conhecer?"),
)


ORIGEM = "{saudacao}! Aqui é da {empresa}. Encontramos o contato da {nome} no Google Maps."
FIM = "Responda SIM para receber ou SAIR para não receber mais mensagens."


def _saudacao(nome, servico, meio):
    return {"nome": nome, "servico": servico, "texto": f"{ORIGEM}\n\n{meio}\n\n{FIM}"}


SAUDACOES = (
    _saudacao("Apresentação da empresa", "Geral",
              "Trabalhamos com tecnologia para eventos e empresas: painéis de LED, totens, internet e sistemas de atendimento. "
              "Podemos enviar uma apresentação por aqui?"),
    _saudacao("Quem realiza eventos", "Eventos",
              "Fornecemos painel de LED, som, iluminação, estrutura e internet para eventos, com montagem e operação. "
              "Podemos enviar nossas soluções por aqui?"),
    _saudacao("Organizadores e agências (parceria)", "Parcerias",
              "Temos um cadastro de parceiros para quem organiza eventos, com condições especiais em totens, painéis de LED, "
              "internet e sistemas. Podemos enviar os detalhes?"),
    _saudacao("Hotéis e espaços de eventos", "Eventos",
              "Apoiamos hotéis e espaços que recebem eventos com totens, painéis de LED, internet e credenciamento. "
              "Podemos enviar uma apresentação?"),
    _saudacao("Clínicas e locais com fila", "Sistema AtivaSGA",
              "Temos um sistema que organiza senhas e filas, com totem, QR Code e chamada na TV. "
              "Podemos enviar um resumo de como funciona?"),
    _saudacao("Restaurantes, lanchonetes e bares", "Sistema AtivaPOS",
              "Temos um sistema de pedidos com cardápio digital, tela da cozinha, totem e delivery pelo seu próprio canal. "
              "Podemos enviar uma demonstração?"),
    _saudacao("Cursos, congressos e feiras", "Sistema AtivaSGE",
              "Cuidamos do credenciamento de eventos: inscrições, check-in por QR Code, crachás e certificados. "
              "Podemos enviar como funciona?"),
    _saudacao("Internet em áreas rurais e feiras agro", "Internet para eventos",
              "Levamos internet via satélite para eventos e operações temporárias, inclusive em áreas rurais. "
              "Podemos enviar mais informações?"),
)
