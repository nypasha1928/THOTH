"""Durable selective combined exits; no entry permission is enabled here."""
from .combined_exit_selection import eligible, number
from .portfolio_trailing import new_state

KEY = "selective_basket"
TERMINAL_ENTRY_PHASES = {"protected", "closed", "cancelled", "rejected"}

def blocked(state, now):
    basket = state.get(KEY, {})
    return bool(basket.get("active") or now < basket.get("blocked_until", 0))

def options(cfg):
    return dict(
        mode=cfg.pnl_trailing_close_scope,
        minimum_gain_percent=cfg.pnl_trailing_min_gain_percent,
        fee_bps=cfg.pnl_trailing_fee_bps,
        slippage_bps=cfg.pnl_trailing_slippage_bps,
    )

def pending_entries(root):
    return any(
        not record["payload"].get("reduceOnly")
        and record["phase"] not in TERMINAL_ENTRY_PHASES
        for record in root.journal.records()
    )

def finish(root, basket):
    basket.update(active=False, finished_at=root.clock(),
                  blocked_until=(int(root.clock()) // 60 + 1) * 60)
    root.state["pnl_trailing"] = new_state()
    root.event("Selective combined exit settled; remaining positions retain protection")
    root.save()

def start(root, active, cfg):
    if root.state.get(KEY, {}).get("active"):
        return
    rules = options(cfg)
    if rules["mode"] == "all":
        raise ValueError("Close-all uses the existing flatten workflow")
    targets = {}
    for symbol, position in active.items():
        owner = root.state["owned"].get(symbol)
        if not owner or owner.get("close_link") or owner.get("signal_exit"):
            continue
        if not eligible(position, **rules):
            continue
        if (position["side"] != owner["side"]
                or position.get("positionIdx") != 0
                or number(position["size"]) > number(owner["qty"])):
            root._lock("safety_lock", "Selective basket ownership mismatch")
            return
        targets[symbol] = dict(
            owner_link=owner["link"], side=owner["side"],
            quantity=str(position["size"]), phase="selected")
    previous = root.state.get(KEY, {})
    basket = dict(active=True, cycle=previous.get("cycle", 0) + 1,
                  started_at=root.clock(), blocked_until=0,
                  rules=rules, targets=targets)
    root.state[KEY] = basket
    root.state.update(pending_signals={}, reversals={})
    root.save()
    root._cancel_entries()
    root.event("Selective combined exit started: " + str(len(targets)) + " targets")
    root.save()
    if not targets and not pending_entries(root):
        finish(root, basket)

def manage(root, active):
    basket = root.state.get(KEY, {})
    if not basket.get("active"):
        return False
    root._cancel_entries()
    for symbol, target in basket["targets"].items():
        if target["phase"] in ("settled", "released"):
            continue
        owner = root.state["owned"].get(symbol)
        position = active.get(symbol)
        if owner is None:
            if position is not None:
                root._lock("safety_lock", "Unexpected position during selective exit")
                return True
            target["phase"] = "settled"
            root.save()
            continue
        if owner["link"] != target["owner_link"] or owner["side"] != target["side"]:
            root._lock("safety_lock", "Selective exit owner identity changed")
            return True
        if position is None:
            continue
        if (position["side"] != target["side"]
                or position.get("positionIdx") != 0
                or number(position["size"]) > number(target["quantity"])):
            root._lock("safety_lock", "Selective exit position identity changed")
            return True
        if owner.get("close_link") or target["phase"] == "closing":
            root._close(symbol, position, "Selective combined trailing stop")
            continue
        if owner.get("signal_exit"):
            target["phase"] = "released"
            root.save()
            continue
        if not eligible(position, **basket["rules"]):
            target["phase"] = "released"
            root.save()
            continue
        target["phase"] = "closing"
        root.save()
        root._close(symbol, position, "Selective combined trailing stop")
    complete = all(target["phase"] in ("settled", "released")
                   for target in basket["targets"].values())
    if complete and not pending_entries(root):
        finish(root, basket)
    return True
