import creditos


def test_codigo_pix():
    codigo = creditos.pix_copia_e_cola("a@b.com", "José da Conceição Almeida Prado", "Cuiabá")
    assert codigo.startswith("00020126") and "0107a@b.com" in codigo
    assert "5925Jose da Conceicao Almeida" in codigo and "6006Cuiaba" in codigo      # sem acentos, até 25 letras
    # exemplo do manual do Banco Central: confere o CRC
    assert creditos.pix_copia_e_cola("123e4567-e12b-12d1-a456-426655440000", "Fulano de Tal", "BRASILIA") == (
        "00020126580014br.gov.bcb.pix0136123e4567-e12b-12d1-a456-4266554400005204000053039865802BR"
        "5913Fulano de Tal6008BRASILIA62070503***63041D3D")
