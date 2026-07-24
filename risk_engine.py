from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class RiskPlan:
    account_size: float
    reserved_cash: float
    tradable_cash: float
    max_risk_dollars: float
    max_contract_cost: float
    max_daily_loss: float
    max_open_trades: int

    def to_dict(self) -> dict:
        return asdict(self)


def build_risk_plan(
    account_size: float,
    reserve_pct: float = 20.0,
    risk_per_trade_pct: float = 2.0,
    daily_loss_pct: float = 5.0,
    max_contract_pct: float = 25.0,
    max_open_trades: int = 1,
) -> RiskPlan:
    account_size = max(0.0, float(account_size))
    reserve_pct = min(max(float(reserve_pct), 0.0), 95.0)
    risk_per_trade_pct = min(max(float(risk_per_trade_pct), 0.1), 20.0)
    daily_loss_pct = min(max(float(daily_loss_pct), 0.1), 30.0)
    max_contract_pct = min(max(float(max_contract_pct), 1.0), 100.0)
    max_open_trades = max(1, int(max_open_trades))

    reserved = account_size * reserve_pct / 100
    tradable = max(0.0, account_size - reserved)
    max_risk = account_size * risk_per_trade_pct / 100
    max_daily_loss = account_size * daily_loss_pct / 100
    max_contract_cost = min(
        tradable / max_open_trades,
        account_size * max_contract_pct / 100,
    )

    return RiskPlan(
        account_size=round(account_size, 2),
        reserved_cash=round(reserved, 2),
        tradable_cash=round(tradable, 2),
        max_risk_dollars=round(max_risk, 2),
        max_contract_cost=round(max_contract_cost, 2),
        max_daily_loss=round(max_daily_loss, 2),
        max_open_trades=max_open_trades,
    )
