# AtivaBuscaLEADs

Programa para Windows que busca empresas no Google Maps pelo tipo de negócio e pela cidade e monta uma lista de leads com nome, telefone, e-mail, site, categoria, endereço, nota e redes sociais. Gratuito, desenvolvido por Leomar Soares de Almeida para a Ativa Soluções Tech.

A busca roda no próprio computador, sem chave de API, e os leads ficam em um banco SQLite local. O WhatsApp é opcional e usa um servidor Evolution API da empresa.

## Baixar, instalar e abrir

1. Baixe o [AtivaBuscaLEADs-Setup-x64.exe](https://github.com/leomarsa/ativa-buscaleads/releases/latest/download/AtivaBuscaLEADs-Setup-x64.exe), para Windows 64 bits.
2. Execute o arquivo. A instalação pede senha de administrador e não precisa de Python.
3. Abra pelo ícone do AtivaBuscaLEADs.

O instalador não tem assinatura digital, então o Windows pode mostrar "O Windows protegeu o computador". Clique em **Mais informações > Executar assim mesmo**.

Sem Chrome, Chromium, Edge ou Brave no computador, a primeira busca baixa um navegador próprio, de cerca de 100 MB.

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

## Como usar

1. Em **Buscar leads**, escolha buscar por tipo de negócio ou por nome da empresa e informe o estado e a cidade. O bairro é opcional.
2. Escolha a abrangência e clique em **Buscar leads**. Dá para cancelar: o que já foi encontrado fica salvo.
3. Exporte em CSV ou Excel. Com mais de um lead selecionado, a exportação leva só os selecionados.

| Abrangência | O que faz |
| --- | --- |
| Rápida | Até cerca de 40 empresas |
| Normal | Até cerca de 100 empresas |
| Cidade inteira | Divide a área urbana em 9 partes e pesquisa uma por vez |

**Início** abre com o que há para fazer hoje (ações do funil, parcelas a cobrar, entregas, orçamentos perto de vencer e mensagens do Copiloto para aprovar), as vendas do mês, o caminho do lead à venda, os leads novos por semana e as buscas recentes. Cada linha tem ao lado a ação que a resolve, e cada pessoa vê só o que o perfil permite. Enquanto o funil e as vendas não são usados, a tela mostra os primeiros passos. **Meus leads** reúne todas as empresas encontradas, sem repetição. **Histórico** reabre ou repete uma busca. O clima e o dólar da tela Início vêm da internet; em **Configurações > Início** dá para escolher cidade, fuso, fonte e intervalos.

## WhatsApp Connect

1. Informe a URL, a API Key e o nome da instância da Evolution API v2 e clique em **Testar conexão**.
2. Clique em **Conectar instância** e leia o QR Code no celular.
3. Clique em **Ativar integração**.

Depois, selecione um lead e use **Enviar WhatsApp**. Se a conexão estiver salva e a integração desativada, o programa testa a conexão e ativa ali mesmo, depois da sua confirmação. O envio é de um lead por vez e sempre pede confirmação. Se a resposta do servidor se perder, a mensagem fica como falha com o aviso de que pode ter sido entregue, e nada é reenviado sozinho. O programa só envia: as respostas aparecem no próprio WhatsApp.

O botão **Verificar WhatsApp** consulta quais telefones têm WhatsApp e marca cada um com um ícone verde na lista. Nenhuma mensagem é enviada. A consulta vai em lotes de 20, com pausa, e o resultado fica guardado.

Se a instância também for usada por outro sistema, reiniciar, desconectar ou excluir afeta os dois.

## Tabela de leads em páginas

A tabela mostra uma página por vez, com as setas para mudar de página no rodapé. Em **Linhas por página**, escolha **Ajustar à tela** (o padrão, sem barra de rolagem), 25, 50 ou 100. O filtro, a ordenação, **Exportar**, **Importar para lista** e **Verificar WhatsApp** valem para todos os leads, não só para a página à vista. **Ctrl+A** seleciona todas as páginas do filtro, e a seleção continua ao mudar de página.

## Funil de vendas

1. Em **Meus leads** ou **Buscar leads**, selecione as empresas e clique em **Adicionar ao funil**. Escolha o serviço, a data de início e quantos contatos fazer por dia útil. Quem já está no funil ou não quer receber contato fica de fora.
2. Em **Funil > Quadro**, cada empresa aparece em uma etapa: A contatar, Contatado, Em conversa, Diagnóstico ou Proposta. O cartão mostra a próxima ação, em vermelho quando está atrasada.
3. Depois de cada conversa, clique em **Registrar contato**: anote o resultado, escolha a etapa e marque a próxima ação. Toda negociação aberta tem uma próxima ação com data.
4. Dois cliques no cartão abrem a **ficha**, com os dados da negociação, o histórico e as mensagens de WhatsApp. O botão direito mostra todas as ações.
5. Encerre com **Marcar como ganho** ou **Marcar como perdido**. Em **Funil > Encerradas**, veja os resultados, mude a data de retorno ou traga a empresa de volta.

Quem é perdido por **Pediu para não receber** tem o número bloqueado também nas campanhas e não volta ao funil. Uma empresa com histórico no funil não pode ser excluída; se entrou por engano, use antes **Retirar do funil**. A lista de serviços vem da tela **Serviços**.

## Relatórios

1. Em **Relatórios**, escolha o relatório à esquerda e o período. Em **Personalizado**, digite as duas datas.
2. **Agrupar por** muda o recorte, como cidade, cliente, vendedor ou mês. Clique no título de uma coluna para ordenar.
3. **Exportar PDF** gera um documento com os dados do emitente. **Exportar Excel** e **Exportar CSV** levam a tabela com números que podem ser somados.

| Relatório | O que mostra |
| --- | --- |
| Leads captados, Buscas realizadas | Empresas novas e quais buscas rendem mais |
| Conversão do funil, Ganhos e perdas | Em que etapa as empresas param, tempo em cada uma, vendas e motivos de perda |
| Vendas, Itens vendidos, Recebimentos | Pedidos confirmados por mês, cliente, vendedor ou cidade; itens; parcelas recebidas, a vencer e vencidas |
| Clientes, Produtos e serviços | Origem dos clientes, cadastros incompletos, preços que faltam e estoque baixo |
| Campanhas | Mensagens enviadas, respostas e pedidos para sair |

Os relatórios só leem os dados. Cada pessoa vê os pedidos que o perfil dela permite; custo e margem dependem de permissão própria.

## Copiloto IA

Faz buscas sozinho no dia e na hora marcados, monta a lista de campanha e deixa as boas-vindas prontas para você aprovar. Não usa inteligência artificial paga e não envia nada sem a sua aprovação.

1. Em **Copiloto IA > Nova tarefa**, escolha quando a tarefa se repete, o tipo de negócio, a cidade e a lista que recebe as empresas. A lista pode ser nova.
2. **Executar agora** faz a tarefa na hora, sem mudar a agenda. **Pausar** deixa a tarefa parada; ao ativar, vale o próximo horário.
3. Em **Histórico**, veja o resultado de cada execução e abra as empresas ou a lista.

- Entram na lista as empresas que a tarefa ainda não tinha posto nela. Ficam de fora as sem telefone, quem não quer receber e as que você retirou da lista.
- O programa precisa estar aberto. Se estiver fechado no horário, a tarefa é feita uma vez quando ele abrir.
- **Abrir o programa sozinho no horário** cria uma tarefa no Agendador do Windows, que abre o programa minimizado. A sessão do Windows precisa estar iniciada. Vem desligado.
- Se a busca falhar, ela é repetida até duas vezes, com 15 minutos de intervalo. Uma busca feita à mão tem prioridade: a tarefa espera ela terminar.

### Boas-vindas

1. Na tarefa, marque **Preparar as boas-vindas** e escolha a saudação. As saudações ficam em **Marketing > Saudações** e precisam oferecer SAIR.
2. Em **Copiloto IA > Para aprovar**, use **Enviar teste** para receber a mensagem no seu próprio número. Sem o teste confirmado, nenhum lote é liberado.
3. Confira as empresas marcadas, edite ou recuse o que quiser e clique em **Aprovar**. Cada aprovação libera até 10 mensagens, e saem no máximo 10 por dia.
4. Em **Respostas**, veja quem respondeu. Quem responde só SIM fica autorizado, quem responde SAIR é bloqueado, e as outras respostas esperam a sua decisão.

- Entram só empresas novas: ficam de fora quem já recebeu mensagem, autorizou, pediu para sair, é cliente, está no funil ou não tem WhatsApp. Cada número recebe boas-vindas uma vez só, e uma empresa recusada não volta em outra busca.
- As mensagens saem de segunda a sexta, das 9h às 17h, com pelo menos 5 minutos entre elas, e o programa precisa estar aberto. Antes de cada uma, ele lê as respostas.
- O envio para sozinho se o WhatsApp desconectar, depois de três falhas seguidas ou de três pedidos de SAIR entre as últimas vinte empresas. **Parar envio**, desligar o Copiloto ou fechar o programa também param. O que não saiu volta para aprovar.
- Essas empresas ainda não autorizaram receber mensagens. Muitas reclamações podem levar o WhatsApp a bloquear o número.

O robô no canto inferior direito avisa quando uma busca ou uma tarefa termina. Clique nele para ver o que há para hoje e uma dica da tela aberta. Para ocultar, use o botão direito ou **Configurações > Geral**. Com a janela baixa, aparece só a cabeça.

## Clientes

1. Em **Clientes > Novo cliente**, escolha pessoa física ou jurídica. O CPF ou o CNPJ é conferido pelos dígitos verificadores, inclusive o CNPJ com letras, e não se repete. Ele pode ficar em branco e ser preenchido depois.
2. O endereço é preenchido ao digitar o CEP (ViaCEP). **Buscar CNPJ** traz os dados públicos da empresa (BrasilAPI). Sem internet, tudo pode ser preenchido à mão.
3. Em **Clientes > Importar da busca**, escolha uma busca e as empresas que entram no cadastro. O Google não informa o CNPJ: o filtro **Sem CPF/CNPJ** mostra quem falta completar.
4. Em **Buscar leads** e **Meus leads**, o botão direito tem **Importar para cadastro de cliente**. A ficha abre com os dados do Google e procura o que falta: e-mail, celular e CNPJ no site da empresa; o CNPJ do dono do domínio no Registro.br; razão social, sócio-administrador e endereço nos dados públicos do CNPJ (BrasilAPI); e a inscrição estadual (CNPJ.ws). No fim, ela mostra de onde veio cada dado, para conferir e salvar. **Cadastrar cliente**, nas vendas ganhas do funil, faz o mesmo.
5. Um CNPJ só é preenchido quando o telefone, o endereço ou o nome com a cidade confirmam que é daquela empresa. Sem isso, ele aparece no aviso e fica fora da ficha. A inscrição municipal não tem consulta pública nacional.
6. Com várias empresas selecionadas, todas entram de uma vez com os dados do Google. Depois, **Completar dados**, na ficha de cada uma, procura o resto.

Os dados ficam só no banco local e entram no backup. As consultas enviam só o CEP, o CNPJ e o domínio do site.

## Vendas

1. Em **Vendas > Novo orçamento**, escolha o cliente e inclua os itens: produtos para venda, produtos para locação, serviços ou um item digitado na hora. O desconto pode ser em reais ou em porcentagem, por item e no total.
2. Em **Pagamento**, escolha a forma, a entrada e o número de parcelas e clique em **Gerar parcelas**. Se o total mudar, a diferença vai para as parcelas em aberto. As já recebidas não mudam.
3. **Gerar PDF** cria o documento com o logotipo e os dados da aba Emitente. No botão direito, **Copiar resumo para mensagem** copia um texto curto para colar na conversa.
4. Quando o cliente aprovar, clique em **Confirmar pedido**. Ele passa a contar como venda e os produtos vendidos saem do estoque. Depois, **Iniciar** e **Concluir** acompanham a entrega.
5. Em **Recebimentos**, veja o que está vencido ou a vencer e registre cada parcela recebida.
6. Em **Vendedores**, veja o resultado de cada pessoa no período, com meta mensal e comissão.

- Se faltar estoque, o programa avisa e deixa confirmar mesmo assim. Na locação, ele confere as peças livres entre a entrega e a devolução.
- Cancelar devolve o estoque e pede o motivo. Pedido com parcela recebida só é cancelado depois do estorno. Só orçamento pode ser excluído.
- A margem aparece quando todos os itens têm custo no cadastro. Custo, margem e anotação interna não saem no PDF.
- O funil cria um orçamento com o serviço e o valor da negociação, no botão direito do quadro e em **Encerradas**. A tela Clientes também tem **Novo orçamento**.
- Cada pessoa vê e faz o que o perfil dela permite. O vendedor vê só os próprios pedidos.
- O PDF não é nota fiscal.

## Produtos e serviços

**Produtos** reúne equipamentos e materiais para venda, locação ou os dois. **Serviços** reúne o que a empresa oferece. As duas telas têm filtro por categoria e situação, ordenação pelo título da coluna, **Duplicar**, **Inativar** e exportação em CSV e Excel.

- O código em branco é numerado sozinho (P0001, S0001). Código e nome não se repetem.
- Preço em branco quer dizer que ainda não foi definido, e o filtro **Sem preço** mostra quem falta completar. Com custo e preço, a ficha mostra a margem sobre o preço de venda.
- Quantidade em branco quer dizer que o estoque não é controlado. Com quantidade igual ou menor que o mínimo, o produto aparece em **Estoque baixo**. A venda confirmada em **Vendas** dá baixa sozinha; a locação não tira do estoque.
- O serviço com **Oferecer no Funil de vendas** marcado aparece ao adicionar empresas ao funil e ao fechar uma venda. Trocar o nome também muda as negociações abertas; as encerradas guardam o nome da época.
- Na atualização, a lista que ficava em **Funil > Serviços** passa para este cadastro, junto com os serviços do portal da Ativa, sem preço.

## Marketing

Em **Marketing > Materiais** ficam as artes e os textos das campanhas. O programa já vem com um conjunto escrito a partir das soluções do portal da Ativa.

- **Novo material** cria uma arte com a marca (chamada, texto de apoio, figura ou foto, e cor) ou usa uma imagem pronta. O nome e o contato que aparecem na arte vêm da aba Emitente; se eles mudarem, as artes são refeitas.
- **Criar campanha** abre uma campanha nova com o texto e a imagem do material. O mesmo material aparece no campo **Material** ao criar uma campanha.
- **Salvar imagem** grava a arte em JPG para usar em outros lugares.

Em **Marketing > Saudações** ficam os textos do primeiro contato, sem imagem. Para usar, abra uma empresa em **Primeiro contato** ou **Enviar WhatsApp** e escolha a saudação. Os campos são `{saudacao}` (Bom dia, Boa tarde ou Boa noite), `{nome}`, `{empresa}` (o nome da aba Emitente), `{cidade}` e `{categoria}`.

## Campanhas

1. Depois de uma busca, clique em **Importar para lista**: vai o resultado inteiro ou só as empresas selecionadas, para uma lista nova ou já existente. O **Histórico** e **Meus leads** têm o mesmo botão, e o menu do botão direito na tabela tem **Copiar para lista de campanha**. Em **Campanhas > Listas**, **Nova lista** cria uma lista vazia ou já com uma busca, e **Importar busca** acrescenta outras, com filtro por cidade, categoria, nota e site.
2. Use **Primeiro contato** para pedir permissão, uma empresa por vez. Quando a empresa aceitar, clique em **Registrar autorização**.
3. Quem recusar deve ser marcado como **Não quer receber**.
4. Em **Campanhas > Campanhas**, clique em **Nova campanha**:
   - **Mensagem**: lista, material de Marketing ou imagem JPG ou PNG, texto com `{nome}`, `{cidade}` e `{categoria}`, e prévia. A identificação da empresa (aba Emitente) e a frase do SAIR entram sozinhas.
   - **Disparo**: data de início, dias, horário, limite por dia e intervalo.
   - **Teste e revisão**: envie a mensagem para um número seu, cadastrado em WhatsApp Connect > Números autorizados, confira no celular e inicie.
5. Em **Respostas**, veja quem respondeu. Quem responde SAIR é bloqueado sozinho.

Regras da campanha:

- Só recebe quem tem autorização registrada, e cada número recebe uma vez.
- Uma campanha por vez. Os envios só andam com o programa aberto; ao abrir de novo, ela volta pausada.
- Antes de cada envio o programa confere a conexão e lê as respostas. Para isso, o servidor da Evolution API precisa guardar as mensagens (`DATABASE_SAVE_DATA_NEW_MESSAGE=true`). O início da campanha confere isso com a mensagem de teste.
- Ela pausa sozinha se o WhatsApp desconectar, com 3 falhas seguidas, se as respostas não puderem ser lidas ou se mais de 5% pedirem para sair depois de 20 envios.
- Envio com resultado incerto fica como **Conferir** e não é refeito sozinho.

O bloqueio é do número: ele continua mesmo se o lead for excluído e encontrado de novo, ou se um backup antigo for importado. A aba **Permissões** mostra todos os registros.

## Usuários e perfis de acesso

1. Em **Usuários e perfis**, clique em **Cadastrar administrador**. A partir daí o programa pede usuário e senha ao abrir. Antes disso, ele abre direto e com tudo liberado.
2. Guarde o código de recuperação que aparece. Ele devolve o acesso ao administrador que esquecer a senha e deixa de valer depois de usado.
3. Em **Novo usuário**, informe o nome, o usuário, o perfil e uma senha provisória. A pessoa cria a própria senha na primeira entrada.
4. Em **Perfis de acesso**, marque o que cada perfil pode ver e fazer. Já vêm prontos Administrador, Gerente, Vendedor e Operador; dá para alterar, duplicar e criar outros. A mudança vale na próxima entrada de cada pessoa.

- O menu e os botões mostram só o que o perfil permite. Usuários, perfis e backup são sempre só do Administrador.
- O item com o seu nome, no pé do menu, tem **Trocar senha** e **Trocar de usuário**. O Copiloto e os envios já liberados continuam com o programa bloqueado.
- Um usuário não é apagado, só inativado, porque o nome dele continua no que registrou. Depois de 5 senhas erradas, é preciso esperar 30 segundos.
- Todos os usuários veem os mesmos leads, clientes e negociações deste computador.
- As senhas ficam guardadas só como resumo (scrypt). As permissões valem dentro do programa: quem tem acesso à pasta de dados no Windows consegue ler o banco.
- Um backup com usuários traz os dele ao ser importado; um backup sem usuários mantém os atuais.

## Backup e migração

**Configurações > Backup e migração** gera um arquivo único com os dados e as configurações. Com senha, o arquivo é cifrado e leva também as chaves de API; sem senha, as chaves ficam de fora. A importação substitui os dados atuais e guarda antes uma cópia do banco.

## Limites

- O Google mostra no máximo cerca de 120 empresas por pesquisa.
- E-mails e redes sociais só aparecem quando a empresa os publica no próprio site.
- Muitas buscas grandes em sequência podem fazer o Google limitar a conexão por algumas horas.
- Telefones e e-mails podem ser dados pessoais. Siga a LGPD ao entrar em contato.

## Estrutura

```text
main.py                janela principal, menu e rodapé
carregamento.py        tela de carregamento
dashboard.py           tela Início; inicio_dados.py reúne as pendências do dia e os números; indicadores.py consulta clima e dólar
telas.py               busca, leads e histórico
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

## Créditos

- [Google Maps Scraper Kit](https://github.com/Mahanaicoach/google-maps-scraper-kit) 2.3.2, de Mahan, sob licença MIT (`kit/LICENSE`). As versões posteriores usam outra licença (AGPL-3.0 ou comercial): não atualize a pasta `kit` sem avaliar isso.
- Municípios e população: IBGE. Coordenadas: [GeoNames](https://www.geonames.org/), CC BY 4.0.
- Localização dos poucos municípios sem coordenadas na base: © colaboradores do OpenStreetMap.
- Fontes: Barlow e Source Sans 3, sob a SIL Open Font License 1.1 (licenças em `assets/fontes`).
