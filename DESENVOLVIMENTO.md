# Desenvolvimento

Para quem quer executar pelo código, gerar o instalador ou alterar o programa. Para só usar, baixe o instalador na [página inicial](README.md).

## Executar pelo código-fonte

1. Clique em **Code > Download ZIP** e extraia a pasta.
2. Instale o [Python](https://www.python.org/downloads/) 3.10 ou superior, com a opção tcl/tk marcada.
3. Execute `instalar.bat` uma vez e abra pelo `iniciar.bat`.

## Gerar o instalador

Em um Windows 64 bits com Python e [Inno Setup](https://jrsoftware.org/isdl.php) 6 ou 7, execute `gerar_instalador.bat`. O arquivo sai em `dist\installer\AtivaBuscaLEADs-Setup-x64.exe`. Copie só esse arquivo para o outro computador e execute. Lá não é preciso ter Python, mas a instalação pede senha de administrador.

- O instalador não leva leads, funil, dados do emitente nem chaves. Cada computador começa vazio e tem os próprios dados, em `%LOCALAPPDATA%\AtivaBuscaLEADs\data`.
- Para levar os dados, use **Configurações > Backup e migração**: exporte em um computador e importe no outro.
- Para atualizar, feche o programa e execute o instalador novo por cima. Os dados ficam. Desinstalar também não apaga os dados.
- A versão do instalador é a de `VERSAO`, em `main.py`.

## Estrutura

```text
main.py                janela principal, menu e rodapé
carregamento.py        tela de carregamento
dashboard.py           tela Início; inicio_dados.py reúne a agenda da semana, os números e as sugestões; indicadores.py consulta clima e dólar
telas.py               busca, leads e histórico
conexao.py             estado da internet (app.internet, para qualquer tela) e indicador de Buscar leads
sobre.py, creditos.py  janela Sobre, contatos, apoio via Pix e licenças
configuracoes.py       abas Geral, Emitente, Início e Backup e migração
acesso.py              usuários, perfis, permissões e sessão; acesso_tela.py é a entrada e usuarios.py, a tela Usuários e perfis
emitente.py            dados da empresa e consultas de CNPJ e CEP
verificacao.py         quais telefones têm WhatsApp, em lotes
agente_tela.py         tela Copiloto IA; agente.py é o relógio e agente_dados.py, as regras e o histórico
boas_vindas.py         boas-vindas do Copiloto: preparo, aprovação e limites; boas_vindas_tela.py é a aba Para aprovar
agendador.py           tarefa do Windows que abre o programa no horário
mascote.py             robô do canto inferior direito: animação e balões
clientes.py            tela Clientes, ficha e importação; regras em clientes_dados.py
catalogo.py            telas Produtos e Serviços e suas fichas; regras em catalogo_dados.py
funil.py               quadro e negociações encerradas; janelas em funil_janelas.py e regras em funil_dados.py
campanhas.py           listas de empresas e permissões; dados em campanhas_dados.py e permissoes.py
disparos.py            campanhas: mensagem, público, regras de disparo e respostas; telas em disparos_tela.py
fila.py, imagens.py    envio uma por vez, com pausas automáticas, e imagens das campanhas
whatsapp.py            telas do WhatsApp; whatsapp_api.py e whatsapp_dados.py fazem a conexão e o histórico
backup.py, cofre.py    pacote de migração e chaves protegidas pelo Windows
painel_ui.py           ícones, cartões e rodapé
componentes.py         cards e tabela de leads
busca.py               monta a busca, traduz o andamento e lê o resultado
motor_busca.py         processo separado que executa o kit
motor_servidor.py      motor do kit, lendo também a empresa única
leads.py, database.py  SQLite: leads, histórico, migrações e backup
exportacao.py          CSV e Excel
estilo.py, visual.py   cores da Ativa, fontes e desenho dos botões, campos, abas e cartões
ui_icons.py, fontes.py ícones e carregamento das fontes de assets/fontes
dialogos.py            avisos e perguntas do programa
responsive_layout.py   ajuste à resolução
dados_base/            municípios brasileiros
app.spec, build_exe.bat, gerar_instalador.bat, installer.iss   executável (PyInstaller) e instalador (Inno Setup)
kit/                   Google Maps Scraper Kit 2.3.2, sem alterações
data/                  banco, backups, exportações e registros (fora do Git)
```

O motor escuta apenas em `127.0.0.1`, na porta 8791 (8792 no programa instalado), e é encerrado ao fechar o programa. Se uma busca falhar, veja `data/logs/ultima_busca.log`.

## Testes

```bat
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest tests
```

Os testes usam um motor e um servidor de WhatsApp falsos. Não acessam o Google nem enviam mensagens.
