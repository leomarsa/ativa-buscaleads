"""Usuários, perfis, senha e o que cada perfil vê e faz."""
import sqlite3
import tkinter as tk

import pytest

import acesso as A
import backup
import database

SENHA = "segredo-123"


def admin(**extra):
    return A.criar_administrador({"nome": "Ana Admin", "login": "Ana", **extra}, SENHA, SENHA)


def pessoa(login, perfil_id, nome=None):
    """Usuário com a senha definitiva já criada. Volta para a sessão do administrador."""
    uid = A.salvar({"nome": nome or login.title(), "login": login, "perfil_id": perfil_id}, senha="provisoria1", confirmacao="provisoria1")
    A.entrar(login, "provisoria1")
    A.trocar_senha("provisoria1", SENHA, SENHA)
    A.entrar("ana", SENHA)
    return uid


def test_sem_usuarios_tudo_continua_aberto(banco):
    assert not A.ativo() and A.usuario() is None and A.pode("registros.excluir") and A.pode_tela("usuarios")
    assert [p["nome"] for p in A.perfis()] == ["Administrador", "Gerente", "Vendedor", "Operador"]
    with pytest.raises(A.ErroAcesso):
        A.salvar({"nome": "Rui", "login": "rui", "perfil_id": 3}, senha=SENHA, confirmacao=SENHA)


def test_entrada_e_senhas(banco):
    admin()
    assert A.usuario()["login"] == "ana" and A.usuario()["perfil"] == "Administrador" and A.pode("usuarios.gerir")
    guardada = banco.execute("SELECT senha FROM usuarios").fetchone()[0]
    assert guardada.startswith("scrypt$") and SENHA not in guardada
    A.sair()
    assert not A.pode("leads.usar") and not A.pode_tela("funil") and A.pode_tela("dashboard")
    for login, senha in (("ana", "errada"), ("ninguem", SENHA)):
        with pytest.raises(A.ErroAcesso, match="incorretos"):
            A.entrar(login, senha)
    assert A.entrar(" ANA ", SENHA)["ultimo_acesso"] and A.ultimo_login() == "ana"
    with pytest.raises(A.ErroAcesso, match="já foi"):
        admin()


def test_muitas_tentativas(banco, monkeypatch):
    admin()
    agora = [1000.0]
    monkeypatch.setattr(A.time, "monotonic", lambda: agora[0])
    for _ in range(A.MAX_ERROS):
        with pytest.raises(A.ErroAcesso, match="incorretos"):
            A.entrar("ana", "x")
    with pytest.raises(A.ErroAcesso, match="Espere"):
        A.entrar("ana", SENHA)
    agora[0] += A.ESPERA_S + 1
    assert A.entrar("ana", SENHA)


def test_senha_provisoria(banco):
    admin()
    uid = A.salvar({"nome": "Rui Reis", "login": "rui", "perfil_id": 3}, senha="provisoria1", confirmacao="provisoria1")
    assert A.entrar("rui", "provisoria1")["trocar_senha"] and not A.pode("leads.usar")          # nada antes de criar a própria
    for atual, nova, outra in (("errada", SENHA, SENHA), ("provisoria1", "curta", "curta"), ("provisoria1", SENHA, "x"), ("provisoria1",) * 3):
        with pytest.raises(A.ErroAcesso):
            A.trocar_senha(atual, nova, outra)
    A.trocar_senha("provisoria1", SENHA, SENHA)
    assert A.pode("leads.usar") and not A.pode("valores.custo") and not A.pode("usuarios.gerir")
    with pytest.raises(A.SemPermissao):
        A.salvar({"nome": "X", "login": "xis", "perfil_id": 1}, uid)
    A.entrar("ana", SENHA)
    A.salvar({"nome": "Rui Reis", "login": "rui", "perfil_id": 2}, uid, "outra-senha", "outra-senha")
    assert A.obter(uid)["trocar_senha"] and A.obter(uid)["perfil"] == "Gerente"


def test_sempre_ha_um_administrador(banco):
    admin()
    eu = A.usuario()
    with pytest.raises(A.ErroAcesso):
        A.mudar_situacao(eu["id"], False)
    with pytest.raises(A.ErroAcesso):
        A.salvar({**eu, "perfil_id": 2}, eu["id"])
    uid = pessoa("rui", 3)
    A.mudar_situacao(uid, False)
    assert [u["login"] for u in A.usuarios_ativos()] == ["ana"]
    with pytest.raises(A.ErroAcesso, match="inativo"):
        A.entrar("rui", SENHA)
    with pytest.raises(A.ErroAcesso, match="já existe"):
        A.salvar({"nome": "Outro", "login": "RUI", "perfil_id": 3}, senha=SENHA, confirmacao=SENHA)
    with pytest.raises(sqlite3.IntegrityError):
        banco.execute("DELETE FROM perfis WHERE id = 3")


def test_perfis(banco):
    admin()
    novo = A.salvar_perfil("Estagiário", "", {"catalogo.editar", "usuarios.gerir", "inventada"})
    assert A.obter_perfil(novo)["permissoes"] == {"catalogo.usar", "catalogo.editar"}        # usuários e backup não se delegam
    A.salvar_perfil("Estagiário", "", {"pedidos.criar"}, novo)
    assert A.obter_perfil(novo)["permissoes"] == {"pedidos.ver", "pedidos.criar"}
    with database.conexao() as con:                 # permissão de um módulo que esta versão ainda não conhece
        con.execute("UPDATE perfis SET permissoes = permissoes || ' futuro.ver' WHERE id = 3")
    A.salvar_perfil("Vendas", "", {"leads.usar"}, 3)
    assert A.obter_perfil(3)["permissoes"] == {"leads.usar", "futuro.ver"}
    A.salvar_perfil("Vendas", "", {"relatorios.exportar"}, 3)
    assert A.obter_perfil(3)["permissoes"] == {"relatorios.ver", "relatorios.exportar", "futuro.ver"}
    with pytest.raises(A.ErroAcesso, match="Já existe"):
        A.salvar_perfil("vendas", "", set())
    pessoa("rui", novo)
    for perfil in (A.ADMIN, novo):
        with pytest.raises(A.ErroAcesso):
            A.excluir_perfil(perfil)
    A.excluir_perfil(4)
    with pytest.raises(A.ErroAcesso):
        A.salvar_perfil("Chefe", "", set(), A.ADMIN)


def test_codigo_de_recuperacao(banco):
    codigo = admin()
    pessoa("rui", 3)
    A.sair()
    for login, tentativa in (("ana", "AAAA-AAAA"), ("rui", codigo)):
        with pytest.raises(A.ErroAcesso, match="não confere"):
            A.recuperar(login, tentativa, "nova-senha-1", "nova-senha-1")
    novo = A.recuperar("ana", codigo.lower().replace("-", " "), "nova-senha-1", "nova-senha-1")
    assert A.usuario()["login"] == "ana" and novo != codigo
    A.sair()
    with pytest.raises(A.ErroAcesso):
        A.recuperar("ana", codigo, SENHA, SENHA)


def test_backup_sem_usuarios_nao_abre_o_programa(banco, tmp_path):
    antigo = backup.exportar(backup.fotografar(), str(tmp_path), planilhas=False)["caminho"]
    codigo = admin()
    pessoa("rui", 3)
    backup.importar(backup.abrir(antigo))
    assert [u["login"] for u in A.listar()] == ["ana", "rui"] and A.entrar("ana", SENHA)
    A.sair()
    assert A.recuperar("ana", codigo, SENHA, SENHA)
    com = backup.exportar(backup.fotografar(), str(tmp_path / "x") if (tmp_path / "x").mkdir() else str(tmp_path / "x"), planilhas=False)["caminho"]
    pessoa("lia", 4)
    backup.importar(backup.abrir(com))
    assert [u["login"] for u in A.listar()] == ["ana", "rui"]           # um backup com usuários traz os dele


# ------------------------------------------------------------ telas
@pytest.fixture
def abrir(banco):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem tela")
    import main
    abertos = []

    def f():
        a = main.App()
        abertos.append(a)
        a.update()
        return a
    yield f
    for a in abertos:
        a.agente.encerrar()
        a.destroy()


def entrar(app, login, senha=SENHA):
    app.entrada.v["login"].set(login)
    app.entrada.v["senha"].set(senha)
    app.entrada.bt.invoke()
    app.update()


def no_menu(app):
    return {k for k, b in app.nav.items() if b.winfo_manager()}


def test_sem_usuarios_abre_direto(abrir):
    app = abrir()
    assert app.entrada is None and app.tela_atual == "dashboard" and "conta" not in no_menu(app) and "usuarios" in no_menu(app)
    app.mostrar("usuarios")
    app.update()
    assert app.tela("usuarios").inicio.winfo_ismapped()


def test_menu_e_botoes_de_cada_perfil(abrir):
    admin()
    pessoa("rui", 3, "Rui Reis")
    A.sair()
    app = abrir()
    assert app.entrada and not app._lateral.winfo_ismapped() and app._telas == {}
    entrar(app, "rui", "errada")
    assert app.entrada and "incorretos" in app.entrada.lb_erro.cget("text")
    entrar(app, "rui")
    assert app.entrada is None and no_menu(app) == {"dashboard", "relatorios", "buscar", "fornecedores", "historico", "funil", "vendas", "clientes", "produtos", "servicos",
                                                    "info", "conta", "sair"}
    assert app.nav["conta"].rotulo == "Rui" and "Rui" in app.tela("dashboard").lb_saudacao.cget("text")
    with pytest.raises(A.SemPermissao):
        app.mostrar("config")
    for acao in (app.backup, app.tela("fornecedores").lista.excluir, app.tela("produtos").excluir, lambda: app.tela("clientes").exportar("csv"),
                 app.tela("fornecedores").lista.adicionar_a_lista):
        with pytest.raises(A.SemPermissao):
            acao()
    lista, produtos = app.tela("fornecedores").lista, app.tela("produtos")
    assert not lista.bt_excluir.winfo_manager() and not lista.bt_csv.winfo_manager() and lista.bt_funil.winfo_manager()
    assert not {"custo_reais", "margem"} & set(produtos.tv.cget("columns")) and not produtos.bt_novo.winfo_manager()
    app.trocar_usuario()
    app.update()
    assert app.entrada and A.usuario() is None and app._telas == {} and app.entrada.bt.winfo_viewable() and app.entrada.winfo_width() > 600
    entrar(app, "ana")
    assert no_menu(app) == set(app.nav) and app.tela("produtos").bt_novo.winfo_manager()
    for chave, _, classe in __import__("main").MENU:            # todas as telas abrem depois da troca
        if classe:
            app.mostrar(chave)
            app.update()


def test_custo_escondido_nao_se_perde(abrir):
    import catalogo
    import catalogo_dados as C
    admin()
    pessoa("lia", 4)
    pid = C.PRODUTOS.salvar({"nome": "Totem", "finalidade": "venda", "custo": "100", "preco": "150"})
    A.sair()
    app = abrir()
    entrar(app, "lia")
    j = catalogo.FichaProduto(app, app, C.PRODUTOS, C.PRODUTOS.obter(pid))
    app.update()
    assert not j.w["custo"].winfo_manager() and not j.lb_margem.winfo_manager()
    j.v["preco"].set("180")
    j.confirmar()
    assert (C.PRODUTOS.obter(pid)["custo"], C.PRODUTOS.obter(pid)["preco"]) == (10000, 18000)


def test_primeiro_acesso_cria_a_senha(abrir):
    admin()
    A.salvar({"nome": "Rui Reis", "login": "rui", "perfil_id": 3}, senha="provisoria1", confirmacao="provisoria1")
    app = abrir()
    entrar(app, "rui", "provisoria1")
    assert app.entrada and set(app.entrada.v) == {"nova", "de_novo"}
    for v in app.entrada.v.values():
        v.set(SENHA)
    app.entrada.bt.invoke()
    app.update()
    assert app.entrada is None and A.usuario()["nome"] == "Rui Reis"


def test_tela_de_usuarios_e_perfis(abrir, monkeypatch):
    import estilo as E
    import usuarios
    admin()
    pessoa("rui", 3, "Rui Reis")
    A.sair()
    app = abrir()
    entrar(app, "ana")
    app.mostrar("usuarios")
    app.update()
    t = app.tela("usuarios")
    assert len(t.usuarios.tv.get_children()) == 2
    t.usuarios.tv.selection_set("2")
    app.update()
    monkeypatch.setattr(E, "confirmar", lambda *a: True)
    t.usuarios.mudar_situacao()
    assert not A.obter(2)["ativo"] and len(t.usuarios.tv.get_children()) == 1
    j = usuarios.FichaUsuario(t)
    for c, valor in (("nome", "Lia Lima"), ("login", "lia"), ("perfil", "Operador"), ("senha", "provisoria1"), ("confirmacao", "provisoria1")):
        j.v[c].set(valor)
    j.confirmar()
    assert A.obter(j.salvo_id)["perfil"] == "Operador"
    p = t.perfis
    p.tv.selection_set("3")
    app.update()
    assert p.v_nome.get() == "Vendedor" and p.v["leads.usar"].get() and not p.v["valores.custo"].get()
    app.mostrar("usuarios")
    t.nb.select(1)
    for _ in range(20):
        app.update()
        app.after(10)
    assert all(w.winfo_viewable() for w in (*p.campos, p.bt_salvar, app.nav["sair"], app.mascote)) and app.mascote.tamanho
    p.v["valores.custo"].set(True)
    monkeypatch.setattr(E.messagebox, "askyesnocancel", lambda *a, **k: None)
    p.tv.selection_set("2")
    app.update()
    assert p._id == 3 and p.tv.selection() == ("3",)                    # desistiu de trocar
    assert p.salvar() and "valores.custo" in A.obter_perfil(3)["permissoes"]
    p.duplicar()
    assert p._id is None and p.v_nome.get() == "Vendedor (cópia)" and p.salvar() and len(A.perfis()) == 5
    p.excluir()
    assert len(A.perfis()) == 4
