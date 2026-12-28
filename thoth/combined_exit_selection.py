"""Select whole positions for a combined trailing exit."""
from decimal import Decimal, InvalidOperation

MODES = ("all", "profitable", "gain_threshold")

def number(value):
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError("Invalid position number")
    if not result.is_finite():
        raise ValueError("Position numbers must be finite")
    return result

def eligible(position, mode="all", minimum_gain_percent=50,
             fee_bps=5.5, slippage_bps=2):
    if mode not in MODES:
        raise ValueError("Unknown combined exit mode")
    quantity = number(position["size"])
    entry = number(position["avgPrice"])
    mark = number(position["markPrice"])
    if min(quantity, entry, mark) <= 0:
        raise ValueError("Position size and prices must be positive")
    side = position["side"]
    if side not in ("Buy", "Sell"):
        raise ValueError("Unknown position side")
    direction = Decimal(1 if side == "Buy" else -1)
    price_profit = (mark - entry) * quantity * direction
    gain_percent = (mark - entry) * direction / entry * 100
    fee = number(fee_bps)
    slip = number(slippage_bps)
    if not (0 <= fee <= 100 and 0 <= slip <= 100):
        raise ValueError("Invalid execution cost assumptions")
    gross = number(position.get("unrealisedPnl", price_profit))
    estimated_net = gross - (
        (entry + mark) * quantity * fee + mark * quantity * slip
    ) / 10000
    threshold = number(minimum_gain_percent)
    if threshold < 0:
        raise ValueError("Gain threshold must be nonnegative")
    if mode == "all":
        return True
    if mode == "profitable":
        return estimated_net > 0
    return gain_percent > threshold
