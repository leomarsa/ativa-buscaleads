"""Tabela de leads em páginas e janela Sobre. Precisa de tela: sem ela, é ignorado."""
import tkinter as tk

import pytest

import leads
from conftest import EMPRESAS


@pytest.fixture
def app(banco):
    try:
        tk.Tk().destroy()
    except tk.TclError:
        pytest.skip("sem tela")
    import main
    leads.salvar_busca({"tipo": "Farmácias", "uf": "MT", "cidade": "Cuiabá"},
                       [dict(EMPRESAS[0], place_id=f"x{i}", title=f"Loja {i:03d}", phone=f"(65) 3322-{i:04d}") for i in range(130)],
                       "Concluída", "", 1)
    a = main.App()
    a.mostrar("fornecedores")
    a.update()
    yield a
    a.destroy()


def _fixar(lista, linhas):
    lista.paginas.v_tamanho.set(linhas)
    lista._mudou_por_pagina()


def _nomes(lista):
    return [lista.tv.item(i, "values")[0] for i in lista.tv.get_children()]


def test_paginas_filtro_e_ordem_valem_para_todos(app):
    li = app.tela("fornecedores").lista
    _fixar(li, "50")
    assert len(_nomes(li)) == 50 and len(li.visiveis) == 130
    li.ir_para("ultima")
    assert _nomes(li)[-1] == "Loja 129" and len(_nomes(li)) == 30
    li._ordenar("nome")
    assert li.pagina == 0 and _nomes(li)[0] == "Loja 129"
    li.v_texto.set("Loja 12")
    li.atualizar()
    assert len(li.visiveis) == 12 == len(_nomes(li))         # 012, 112 e 120 a 129


def test_selecao_continua_ao_mudar_de_pagina(app):
    li = app.tela("fornecedores").lista
    _fixar(li, "25")
    li.tv.selection_set(li.tv.get_children()[:2])
    li.ir_para("proxima")
    assert len(li.selecionados()) == 2 and "2 de outras páginas" in li.aviso_fora()
    li.ir_para("anterior")
    assert len(li.tv.selection()) == 2 and li.aviso_fora() == ""
    li._selecionar_tudo(None)
    assert len(li.selecionados()) == 130


def test_sobre_abre_por_cima_sem_trocar_de_tela(app):
    app.mostrar("info")
    app.update()
    assert app._sobre.winfo_viewable() and app.tela("fornecedores").winfo_ismapped()
    app._sobre.fechar()
    app.update()
    assert not app._sobre.winfo_viewable()
    janela = app._sobre
    app.mostrar("info")
    assert app._sobre is janela
    janela.fechar()


def test_menu_em_grupos(app):
    import main
    no_menu = [chave for _, chaves in main.GRUPOS for chave in chaves]
    assert sorted(no_menu) == sorted([chave for chave, _, _ in main.MENU] + ["conta", "sair"])       # nenhuma tela fica fora do menu
    app._lateral_recolhida = False
    app._atualizar_lateral()
    app.update()
    assert app.nav["funil"].cget("text").strip() == "Funil"
    app._alternar_lateral()
    app.update()
    assert app.nav["funil"].cget("text") == "" and not any(t.winfo_ismapped() for t, _ in app._titulos)
    app.nav["funil"].invoke()
    assert app.nav["funil"].instate(["selected"]) and not app.nav["fornecedores"].instate(["selected"])
