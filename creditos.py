"""Desenvolvedor, contatos, apoio via Pix e licenças. Mesmos dados do AtivaLICITEI, em um só lugar."""
from binascii import crc_hqx
from unicodedata import normalize

DESENVOLVEDOR = "Leomar Soares de Almeida"
EMPRESA = "Ativa Soluções Tech"
WHATSAPP, WHATSAPP_URL = "(65) 99676-0062", "https://wa.me/5565996760062"
EMAIL = "leomarsa@gmail.com"
EMAIL_URL = f"mailto:{EMAIL}?subject=AtivaBuscaLEADs"
GITHUB, GITHUB_URL = "github.com/leomarsa", "https://github.com/leomarsa"
PIX, PIX_CIDADE = EMAIL, "CUIABA"
COPYRIGHT = f"© 2026 {DESENVOLVEDOR}"

DESCRICAO = "Encontra empresas no Google Maps e organiza seus leads, direto no seu computador."
APOIO = ("Se o AtivaBuscaLEADs ajuda no seu trabalho, considere apoiar o projeto. Sua contribuição ajuda a manter o "
         "sistema atualizado e a desenvolver novas funcionalidades.")
APOIO_RODAPE = "Contribuição voluntária, de qualquer valor."

USO = (("Buscas", "Muitas buscas grandes em sequência podem fazer o Google limitar sua conexão por algumas horas."),
       ("LGPD", "Telefones e e-mails podem ser dados pessoais. Tenha uma finalidade legítima, identifique-se no contato e "
                "pare quando a pessoa pedir."))
LICENCAS = (("Este programa", "GNU AGPL versão 3: pode usar, copiar e modificar. Quem distribuir uma versão modificada precisa abrir o código dela. "
                             "Sem garantia. Código: github.com/leomarsa/ativa-buscaleads."),
            ("Motor de busca", "Google Maps Scraper Kit 2.3.2, de Mahan (github.com/Mahanaicoach), licença MIT (arquivo LICENSE da pasta kit)."),
            ("Municípios", "População: IBGE. Coordenadas: GeoNames, licença CC BY 4.0. Municípios sem coordenadas: "
                           "© colaboradores do OpenStreetMap."),
            ("Consultas", "Clima: Open-Meteo. Dólar: AwesomeAPI e Banco Central. CNPJ: BrasilAPI. CEP: ViaCEP."),
            ("WhatsApp", "Evolution API, no servidor configurado por você."),
            ("Fontes", "Barlow e Source Sans 3, licença SIL Open Font 1.1 (textos na pasta assets/fontes)."))


def pix_copia_e_cola(chave=PIX, recebedor=DESENVOLVEDOR, cidade=PIX_CIDADE) -> str:
    """Código Pix estático (BR Code), com o valor definido por quem paga."""
    def campo(codigo, valor):
        return f"{codigo}{len(valor.encode('utf-8')):02d}{valor}"

    def texto(valor, limite):
        return normalize("NFKD", valor).encode("ascii", "ignore").decode()[:limite]

    conta = campo("00", "br.gov.bcb.pix") + campo("01", chave)
    codigo = (campo("00", "01") + campo("26", conta) + campo("52", "0000") + campo("53", "986") + campo("58", "BR")
              + campo("59", texto(recebedor, 25)) + campo("60", texto(cidade, 15)) + campo("62", campo("05", "***")) + "6304")
    return f"{codigo}{crc_hqx(codigo.encode('utf-8'), 0xFFFF):04X}"
