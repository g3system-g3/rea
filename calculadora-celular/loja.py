"""Contas de loja: preço de venda pela margem, desconto e parcelamento.

Margem aqui é sempre **sobre o custo** (markup), na mesma lógica da
porcentagem da calculadora: custo 100 + 30% = preço 130.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from calc_engine import format_number, parse_value

CENT = Decimal("0.01")


def money(value: Decimal) -> Decimal:
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def format_money(value: Decimal) -> str:
    """1250.9 -> 'R$ 1.250,90'."""
    text = format_number(money(value), max_decimals=2)
    sign = ""
    if text.startswith("-"):
        sign, text = "-", text[1:]
    whole, _, frac = text.partition(",")
    return f"{sign}R$ {whole},{(frac + '00')[:2]}"


def format_percent(value: Decimal) -> str:
    return format_number(value.quantize(CENT, rounding=ROUND_HALF_UP), max_decimals=2) + "%"


def read(text: str) -> Decimal | None:
    """Campo de valor ou porcentagem digitado pelo usuário ('%' é ignorado)."""
    return parse_value((text or "").replace("%", ""))


@dataclass
class Preco:
    preco: Decimal
    lucro: Decimal
    margem_sobre_venda: Decimal | None  # % do preço de venda que é lucro


def preco_de_venda(custo: Decimal, margem_pct: Decimal) -> Preco:
    preco = custo * (1 + margem_pct / 100)
    lucro = preco - custo
    sobre_venda = lucro / preco * 100 if preco else None
    return Preco(money(preco), money(lucro), sobre_venda)


@dataclass
class Desconto:
    final: Decimal
    economia: Decimal


def aplicar_desconto(preco: Decimal, desconto_pct: Decimal) -> Desconto:
    economia = preco * desconto_pct / 100
    return Desconto(money(preco - economia), money(economia))


@dataclass
class Parcelamento:
    parcela: Decimal
    total: Decimal
    juros: Decimal


def parcelar(valor: Decimal, parcelas: int, juros_mes_pct: Decimal) -> Parcelamento:
    """Sem juros divide igual; com juros usa a tabela Price (parcelas fixas)."""
    if parcelas < 1:
        raise ValueError("parcelas")
    i = juros_mes_pct / 100
    if i == 0:
        parcela = valor / parcelas
    else:
        parcela = valor * i / (1 - (1 + i) ** -parcelas)
    parcela = money(parcela)
    total = parcela * parcelas
    return Parcelamento(parcela, total, total - money(valor))
