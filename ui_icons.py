"""Ícones lineares originais AtivaLICITEI, reaproveitados no AtivaBuscaLEADs, renderizados pelo próprio Tk."""
import tkinter as tk

# Traços em uma grade 24 × 24. Sem dependência de fontes ou imagens externas.
TRACOS = {
    'dashboard': [('r',3,3,10,10),('r',14,3,21,10),('r',3,14,10,21),('r',14,14,21,21)],
    'radar': [('o',3,3,21,21),('o',7,7,17,17),('o',11,11,13,13),('l',12,12,20,4)],
    'licitacoes': [('l',5,3,15,3,20,8,20,21,5,21,5,3),('l',15,3,15,8,20,8),('l',8,12,17,12),('l',8,16,17,16)],
    'fornecedores': [('o',8,3,16,11),('l',3,21,3,18,6,15,18,15,21,18,21,21)],
    'clientes': [('r',3,4,21,20),('o',6,8,11,13),('l',5,17,6,15,11,15,12,17),('l',15,9,18,9),('l',15,13,18,13)],
    'cotacoes': [('r',4,3,20,21),('l',4,8,20,8),('l',9,8,9,21),('l',4,13,20,13),('l',4,17,20,17)],
    'despesas': [('r',3,5,21,19),('l',3,9,21,9),('l',7,15,11,15),('l',16,15,18,15)],
    'ia': [('l',12,2,14,9,21,12,14,14,12,22,10,14,3,12,10,9,12,2),('l',20,2,20,6),('l',18,4,22,4)],
    'relatorios': [('l',3,3,3,21,21,21),('l',7,17,7,12),('l',12,17,12,7),('l',17,17,17,4)],
    'automacoes': [('l',13,2,4,14,11,14,10,22,20,10,13,10,13,2)],
    'whatsapp': [('l',4,4,20,4,20,17,10,17,4,21,4,4),('l',8,9,16,9),('l',8,13,14,13)],
    'config': [('o',4,4,20,20),('o',9,9,15,15),('l',12,1,12,4),('l',12,20,12,23),('l',1,12,4,12),('l',20,12,23,12),('l',4,4,6,6),('l',18,18,20,20),('l',4,20,6,18),('l',18,6,20,4)],
    'sair': [('l',12,3,4,3,4,21,12,21),('l',9,12,22,12),('l',17,7,22,12,17,17)],
    'menu': [('l',4,6,20,6),('l',4,12,20,12),('l',4,18,20,18)],
    'valor': [('l',12,2,22,12,12,22,2,12,12,2),('l',12,6,18,12,12,18,6,12,12,6)],
    'enviadas': [('l',3,4,22,12,3,20,7,12,3,4),('l',7,12,22,12)],
    'lucro': [('l',3,20,3,4),('l',3,20,21,20),('l',6,16,12,10,16,13,22,5),('l',17,5,22,5,22,10)],
    'prazos': [('r',3,5,21,21),('l',3,10,21,10),('l',8,2,8,7),('l',16,2,16,7),('l',7,14,11,14),('l',7,17,15,17)],
    'etapas': [('l',4,5,20,5),('l',4,12,15,12),('l',4,19,10,19)],
    'alertas': [('l',5,18,19,18,17,15,17,9,15,5,9,5,7,9,7,15,5,18),('l',10,21,14,21)],
    'clima': [('l',4,16,4,12,7,9,10,9,12,5,16,5,19,9,19,11,22,13,22,17,19,19,6,19,4,16)],
    'relogio': [('o',3,3,21,21),('l',12,6,12,12,17,15)],
    'dolar': [('l',12,2,12,22),('l',18,6,8,6,6,8,6,10,8,12,16,12,18,14,18,16,16,18,6,18)],
}

def escala(widget):
    return max(1.0, widget.winfo_fpixels('1i')/96)

def desenhar(canvas, nome, cor, tamanho=20):
    """Desenha o ícone no Canvas. tamanho já em pixels da tela."""
    canvas.delete('icone')
    canvas._icone_ui = imagem(canvas,nome,cor,tamanho)
    canvas.create_image(2,2,image=canvas._icone_ui,anchor='nw',tags='icone')

def icone(parent,nome,cor,bg,tamanho=20):
    tamanho = round(tamanho*escala(parent))
    c=tk.Canvas(parent,width=tamanho+4,height=tamanho+4,bg=bg,highlightthickness=0,bd=0)
    desenhar(c,nome,cor,tamanho)
    return c

TRACOS.update({
    "apoio": [("l",12,21,4,13,3,9,5,5,9,4,12,7,15,4,19,5,21,9,20,13,12,21)],
    "novo": [("l",12,4,12,20),("l",4,12,20,12)],
    "atualizar": [("l",20,9,20,4,15,4),("l",20,4,20,9,17,12),("l",4,15,4,20,9,20),("l",4,20,4,15,7,12),("l",6,8,9,5,14,5,18,8),("l",18,16,15,19,10,19,6,16)],
})

def imagem(parent, nome, cor, tamanho=16):
    """Ícone suavizado, com traço de pontas redondas. Fica guardado na janela para ser usado de novo."""
    from PIL import Image, ImageDraw, ImageTk
    raiz = parent._root()
    guardados = raiz.__dict__.setdefault('_icones_ui',{})
    if (nome,cor,tamanho) in guardados: return guardados[nome,cor,tamanho]
    k = tamanho/24*4
    traco = max(1.25,tamanho/14)*4
    img = Image.new('RGBA',(tamanho*4,tamanho*4))
    d = ImageDraw.Draw(img)
    for tipo,*coords in TRACOS.get(nome,TRACOS['licitacoes']):
        xy = [v*k for v in coords]
        if tipo == 'l':
            d.line(xy,fill=cor,width=round(traco),joint='curve')
            for x,y in (xy[:2],xy[-2:]): d.ellipse([x-traco/2,y-traco/2,x+traco/2,y+traco/2],fill=cor)
        elif tipo == 'r': d.rounded_rectangle(expandir(xy,traco/2),2.4*k,outline=cor,width=round(traco))
        elif tipo == 'p': d.ellipse(xy,fill=cor)
        else: d.ellipse(expandir(xy,traco/2),outline=cor,width=round(traco))
    guardados[nome,cor,tamanho] = foto = ImageTk.PhotoImage(img.resize((tamanho,tamanho), Image.Resampling.LANCZOS),master=raiz)
    return foto

def expandir(xy, n):
    return [xy[0]-n,xy[1]-n,xy[2]+n,xy[3]+n]

def trilha(parent, largura, altura, parte, cor, fundo):
    """Barra arredondada com a parte preenchida, de 0 a 1."""
    from PIL import Image, ImageDraw, ImageTk
    img = Image.new('RGBA',(largura*3,altura*3))
    d = ImageDraw.Draw(img)
    for x,c in ((largura,fundo),(max(altura,largura*parte),cor)):
        d.rounded_rectangle((0,0,x*3-1,altura*3-1),altura*1.5,fill=c)
    return ImageTk.PhotoImage(img.resize((largura,altura), Image.Resampling.LANCZOS),master=parent)

def selo(parent, nome, cor, fundo, bg, lado=34):
    """Rótulo com o ícone dentro de um quadrado arredondado."""
    from PIL import Image, ImageDraw, ImageTk
    lado = round(lado*escala(parent))
    raiz = parent._root()
    guardados = raiz.__dict__.setdefault('_icones_ui',{})
    chave = 'selo',nome,cor,fundo,lado
    if chave not in guardados:
        icone_ = round(lado*.54)
        img = Image.new('RGBA',(lado*4,lado*4))
        ImageDraw.Draw(img).rounded_rectangle((0,0,lado*4-1,lado*4-1),lado*4*.26,fill=fundo)
        img = img.resize((lado,lado), Image.Resampling.LANCZOS)
        desenho = ImageTk.getimage(imagem(parent,nome,cor,icone_))
        canto = (lado-icone_)//2
        img.alpha_composite(desenho.convert('RGBA'),(canto,canto))
        guardados[chave] = ImageTk.PhotoImage(img,master=raiz)
    return tk.Label(parent,image=guardados[chave],bg=bg,bd=0)

def marca(parent, lado):
    """Símbolo da Ativa. lado em pixels da tela."""
    from PIL import Image, ImageTk
    import paths
    with Image.open(paths.ASSETS/'marca.png') as img:
        return ImageTk.PhotoImage(img.convert('RGBA').resize((lado,lado), Image.Resampling.LANCZOS),master=parent)

def whatsapp(parent, lado):
    """Balão verde com telefone branco, para marcar número com WhatsApp."""
    from PIL import Image, ImageDraw, ImageTk
    k = lado*6/24
    img = Image.new('RGBA',(lado*6,lado*6))
    d = ImageDraw.Draw(img)
    d.ellipse([k,k,23*k,23*k],fill='#22B455')
    d.polygon([v*k for v in (1,23.5, 2.6,16, 9,21.8)],fill='#22B455')
    fone = [(8.2,8.2),(8.6,11),(10.4,13.6),(13,15.4),(15.8,15.8)]
    d.line([(x*k,y*k) for x,y in fone],fill='white',width=round(2.4*k),joint='curve')
    for x,y in (fone[0],fone[-1]): d.ellipse([(x-2)*k,(y-2)*k,(x+2)*k,(y+2)*k],fill='white')
    return ImageTk.PhotoImage(img.resize((lado,lado), Image.Resampling.LANCZOS),master=parent)

def botao(botao, nome, cor, texto=None):
    tamanho = round(16*escala(botao))
    botao._icone_ui = imagem(botao,nome,cor,tamanho), imagem(botao,nome,'#8D979F',tamanho)
    botao.configure(image=(botao._icone_ui[0],'disabled',botao._icone_ui[1]),compound='left')
    texto = botao.cget('text') if texto is None else texto
    if texto: botao.configure(text=' '+texto.strip())
    return botao

# Detalhes do Radar
TRACOS.update({
    "local": [("o",9,7,15,13),("l",12,22,5,13,4,9,6,5,9,3,15,3,18,5,20,9,19,13,12,22)],
    "moedas": [("o",11,3,22,8),("l",11,6,11,10,16,12,22,10,22,6,22,15,17,17),
               ("o",2,10,13,15),("l",2,12,2,20,7,22,13,20,13,12),("l",2,16,7,18,13,16)],
    "publicacao": [("l",3,9,9,9,20,4,20,18,9,13,3,13,3,9),("l",9,9,9,13,11,21,7,21,5,13)],
    "pacote": [("l",2,7,12,2,22,7,22,17,12,22,2,17,2,7,12,12,22,7),("l",12,12,12,22),("l",7,5,17,10,17,14)],
    "info": [("o",2,2,22,22),("l",12,11,12,17),("p",10.8,6,13.2,8.4)],
    "voltar": [("l",10,4,2,12,10,20),("l",2,12,22,12)],
    "externo": [("l",10,4,3,4,3,21,20,21,20,14),("l",10,14,21,3,14,3),("l",21,3,21,10)],
    "baixar": [("l",12,2,12,16),("l",6,10,12,16,18,10),("l",3,15,3,21,21,21,21,15)],
    "copiar": [("r",8,7,21,22),("l",5,17,3,17,3,2,16,2,16,4)],
})

# Telas do AtivaBuscaLEADs
TRACOS.update({
    "agente": [("r",4,8,20,20),("l",12,8,12,4),("p",10.6,1.8,13.4,4.6),("p",7.7,12,10.1,14.4),("p",13.9,12,16.3,14.4),
               ("l",1.8,12.5,1.8,16),("l",22.2,12.5,22.2,16)],
    "campanhas": TRACOS["publicacao"],
    "produtos": TRACOS["pacote"],
    "servicos": [("r",3,7,21,20),("l",8.5,7,8.5,4,15.5,4,15.5,7),("l",3,13,21,13),("l",12,11.5,12,14.5)],
    "vendas": [("l",2,3,5,3,8,15,19,15,21,7,6,7),("o",7.5,18,10.5,21),("o",16,18,19,21)],
    "marketing": [("r",3,4,21,20),("o",6,7,10,11),("l",3,18,9,12,13,16,17,11,21,15)],
    "funil": [("l",3,4,21,4,14,13,14,20,10,18,10,13,3,4)],
    "buscar": [("o",3,3,16,16),("l",14,14,21,21)],
    "historico": [("o",3,3,21,21),("l",12,7,12,12,16,14)],
    "telefone": [("l",5,3,9,3,11,8,8,10,14,16,16,13,21,15,21,19,18,21,11,18,6,13,3,6,5,3)],
    "email": [("r",3,5,21,19),("l",3,6,12,13,21,6)],
    "site": [("o",3,3,21,21),("o",8,3,16,21),("l",3,12,21,12)],
})

# WhatsApp Connect, avisos e tabelas
TRACOS.update({
    "whatsapp": [("l",4.2,16.2,3,21,7.9,19.9,12,21,16.5,19.8,19.8,16.5,21,12,19.8,7.5,16.5,4.2,12,3,7.5,4.2,4.2,7.5,3,12,4.2,16.2),
                 ("l",8.6,8.2,8.8,10.6,10.6,13.4,13.4,15.2,15.8,15.4)],
    "servidor": [("r",3,4,21,11),("r",3,13,21,20),("p",6,6.4,8.2,8.6),("p",6,15.4,8.2,17.6)],
    "camadas": [("l",12,3,21,8,12,13,3,8,12,3),("l",3,12,12,17,21,12),("l",3,16,12,21,21,16)],
    "link": [("l",10,13.5,11.5,15,14,15,19,10,20,7.5,19,5,16.5,4,14,5,12,7),("l",14,10.5,12.5,9,10,9,5,14,4,16.5,5,19,7.5,20,10,19,12,17)],
    "cadeado": [("r",5,11,19,21),("l",8,11,8,7,9.5,4,12,3,14.5,4,16,7,16,11)],
    "olho": [("l",2,12,5,8,8.5,5.8,12,5,15.5,5.8,19,8,22,12,19,16,15.5,18.2,12,19,8.5,18.2,5,16,2,12),("o",9,9,15,15)],
    "alerta": [("l",12,3,22,20,2,20,12,3),("l",12,10,12,14.5),("p",10.9,16,13.1,18.2)],
    "erro": [("o",2,2,22,22),("l",12,7,12,13),("p",10.8,15.4,13.2,17.8)],
    "pergunta": [("o",2,2,22,22),("l",9,9.4,9.6,7.8,11,6.8,13,6.8,14.4,7.8,15,9.4,14.2,11.2,12,12.6,12,13.6),("p",10.8,16,13.2,18.4)],
    "celular": [("r",6,2,18,22),("l",11,19,13,19)],
    "lista": [("l",9,6,21,6),("l",9,12,21,12),("l",9,18,21,18),("p",3,4.8,5.4,7.2),("p",3,10.8,5.4,13.2),("p",3,16.8,5.4,19.2)],
    "alvo": [("o",2,2,22,22),("o",7,7,17,17),("p",10.4,10.4,13.6,13.6)],
    "ok": [("o",2,2,22,22),("l",7.5,12.5,10.8,15.6,16.8,8.8)],
    "fechar": [("l",5,5,19,19),("l",19,5,5,19)],
    "config": [("l",3,7,13,7),("l",19,7,21,7),("o",13.5,4.5,18.5,9.5),("l",3,17,5,17),("l",11,17,21,17),("o",5.5,14.5,10.5,19.5)],
})

# Clima
NUVEM = ("l",6,18,3.6,16.6,3,14,4.2,11.4,6.8,10.6,8.4,7.4,11.6,6,15,7,16.8,10,19.4,10.8,21,13.4,20,16.6,17.6,18,6,18)
NUVEM_ALTA = tuple(v if n%2 or not n else v-3.6 for n,v in enumerate(NUVEM))
TRACOS.update({
    "nuvem": [NUVEM],
    "sol": [("o",7.5,7.5,16.5,16.5),("l",12,2,12,4),("l",12,20,12,22),("l",2,12,4,12),("l",20,12,22,12),("l",5,5,6.4,6.4),("l",17.6,17.6,19,19),
            ("l",5,19,6.4,17.6),("l",17.6,6.4,19,5)],
    "lua": [("l",20,14.2,17.4,15,14,14.4,11,12.4,9.4,9.4,9.2,6.4,10,3.6,6.4,5.4,4,8.8,3.6,12.8,5,16.8,8,19.6,12,20.6,16,19.6,18.8,17.2,20,14.2)],
    "parcial": [NUVEM,("l",13,3,14,1.4),("l",18.2,4.6,19.4,3.4),("l",20.6,8.6,22.4,8.2),("l",12.6,4.6,14.4,4.4,16.6,5.4,18,7.4,18.2,9.4)],
    "chuva": [NUVEM_ALTA,("l",8,18,7,21),("l",12.4,18,11.4,21),("l",16.8,18,15.8,21)],
    "tempestade": [NUVEM_ALTA,("l",13,12.6,10.4,17,13.6,17,11,21.6)],
    "nevoa": [NUVEM_ALTA,("l",5,18,19,18),("l",8,21.4,16,21.4)],
})

# Usuários e perfis
TRACOS.update({
    "usuarios": [("o",5,3,13,11),("l",2,21,2,18,5,15,13,15,16,18,16,21),("l",15.5,3.4,18,5,18,9,15.5,10.6),("l",18.5,15.4,22,18,22,21)],
    "conta": [("o",2,2,22,22),("o",8.4,6,15.6,13.2),("l",5.6,19,7.4,16.6,10,15.8,14,15.8,16.6,16.6,18.4,19)],
})
