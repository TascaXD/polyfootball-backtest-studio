"""Premissas configuráveis de simulação. Valores em USDC, percentuais em pontos."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


@dataclass(frozen=True)
class Order:
    stake: float
    shares: float
    fee: float
    adjusted: bool


@dataclass(frozen=True)
class Cashout:
    gross: float
    fee: float
    net: float
    pnl: float


def _number(value):
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError("Valor inválido") from error
    if not number.is_finite() or number < 0:
        raise ValueError("Valor inválido")
    return number


def _validate_order(shares, price, order_type):
    if (
        order_type not in ("MAKER", "TAKER")
        or not Decimal(".01") <= price <= Decimal(".99")
        or not shares
    ):
        raise ValueError("Ordem inválida")


def _fee(shares, price, order_type, builder_fee_pct, builder_fee_fixed, exchange_fee_rate):
    qty, p, pct, fixed, rate = map(
        _number, (shares, price, builder_fee_pct, builder_fee_fixed, exchange_fee_rate)
    )
    _validate_order(qty, p, order_type)
    if rate > 1 or pct > 100:
        raise ValueError("Taxa inválida")
    exchange = qty * rate * p * (1 - p) if order_type == "TAKER" else 0
    return exchange + qty * p * pct / 100 + fixed


def trade_fee(
    shares, price, order_type, builder_fee_pct=0, builder_fee_fixed=0, *, exchange_fee_rate=0.05
):
    """Taxa de uma execução, com coeficiente histórico configurável por contrato."""
    return float(
        _fee(shares, price, order_type, builder_fee_pct, builder_fee_fixed, exchange_fee_rate)
    )


def quote_order(
    stake,
    price,
    order_type,
    policy="REJECT",
    builder_fee_pct=0,
    builder_fee_fixed=0,
    *,
    exchange_fee_rate=0.05,
):
    """Cotação de compra: stake é a responsabilidade, taxa é debitada à parte."""
    amount, p = map(_number, (stake, price))
    if policy not in ("ADJUST", "REJECT"):
        raise ValueError("Política inválida")
    _validate_order(amount, p, order_type)
    minimum = 5 * p if order_type == "MAKER" else Decimal(1)
    adjusted = amount < minimum
    amount = max(amount, minimum)
    fee = _fee(amount / p, p, order_type, builder_fee_pct, builder_fee_fixed, exchange_fee_rate)
    if adjusted and (policy == "REJECT" or order_type == "TAKER"):
        return None
    return Order(float(amount), float(amount / p), float(fee), adjusted)


def cashout(
    shares,
    cost_basis,
    price,
    order_type="TAKER",
    builder_fee_pct=0,
    builder_fee_fixed=0,
    *,
    exchange_fee_rate=0.05,
):
    """Venda hipotética da posição; cost_basis inclui as taxas pagas na entrada."""
    qty, cost, p = map(_number, (shares, cost_basis, price))
    fee = _fee(qty, p, order_type, builder_fee_pct, builder_fee_fixed, exchange_fee_rate)
    gross = qty * p
    net = gross - fee
    return Cashout(float(gross), float(fee), float(net), float(net - cost))
