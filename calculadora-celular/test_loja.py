import unittest
from decimal import Decimal as D

from calc_engine import parse_value
from loja import aplicar_desconto, format_money, parcelar, preco_de_venda, read


class Colar(unittest.TestCase):
    def test_formatos(self):
        casos = {
            "R$ 1.250,90": D("1250.90"), "1.250,90": D("1250.90"), "1250,90": D("1250.90"),
            "1,250.90": D("1250.90"), "1250.90": D("1250.90"), "1.250": D("1250"),
            "1.250.000": D("1250000"), "12.5": D("12.5"), "0.250": D("0.250"),
            "-3,5": D("-3.5"), "R$ -10,00": D("-10.00"), "(1.250,00)": D("-1250.00"),
            " 42 ": D("42"), "R$\u00a099,99": D("99.99"), "\u22127": D("-7"),
        }
        for texto, esperado in casos.items():
            self.assertEqual(parse_value(texto), esperado, texto)

    def test_invalidos(self):
        for texto in ("", "abc", "1,2,3", "R$", "12a", "1.2.3"):
            self.assertIsNone(parse_value(texto), texto)


class Loja(unittest.TestCase):
    def test_preco_pela_margem_sobre_custo(self):
        p = preco_de_venda(D(100), D(30))
        self.assertEqual(p.preco, D("130.00"))
        self.assertEqual(p.lucro, D("30.00"))
        self.assertEqual(round(p.margem_sobre_venda, 2), D("23.08"))

    def test_desconto(self):
        d = aplicar_desconto(D(130), D(10))
        self.assertEqual((d.final, d.economia), (D("117.00"), D("13.00")))

    def test_parcelas_sem_juros(self):
        p = parcelar(D(1000), 3, D(0))
        self.assertEqual((p.parcela, p.total, p.juros), (D("333.33"), D("999.99"), D("-0.01")))

    def test_parcelas_com_juros_price(self):
        p = parcelar(D(1000), 12, D("2"))
        self.assertEqual(p.parcela, D("94.56"))
        self.assertEqual(p.total, D("1134.72"))

    def test_formatacao(self):
        self.assertEqual(format_money(D("1250.9")), "R$ 1.250,90")
        self.assertEqual(format_money(D("-0.5")), "-R$ 0,50")
        self.assertEqual(format_money(D("7")), "R$ 7,00")
        self.assertEqual(read("30%"), D(30))


if __name__ == "__main__":
    unittest.main()
