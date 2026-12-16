"""Per-position trailing identities and configuration snapshots (no exchange IO)."""
from pydantic import BaseModel, ConfigDict, Field


def dollar_defaults(config):
    return dict(enabled=config['coin_pnl_trailing_enabled'],activation=config['coin_pnl_trailing_activation_dollars'],drop=config['coin_pnl_trailing_drop_dollars'])


def position_view(position, owner, config):
    return dict(position,strategy=owner.get('strategy'),retained=bool(owner.get('retained_group')),
                management_strategy=(owner.get('management_config') or {}).get('strategy',owner.get('strategy')),
                position_id=owner.get('link'),trailing_revision=owner.get('trailing_revision',0),
                trailing=dict(owner.get('trailing') or position.get('trailing',{})),
                coin_pnl_trailing=dict(owner.get('coin_pnl_trailing') or position.get('coin_pnl_trailing',{})),
                dollar_trailing=dict(owner.get('coin_trailing_config') or dollar_defaults(config)),
                close_pending=bool(owner.get('close_link') or owner.get('signal_exit')))


class PositionIdentity(BaseModel):
    model_config=ConfigDict(extra='forbid')
    position_id: str=Field(min_length=1,max_length=128)


class PositionTrailingEdit(PositionIdentity):
    revision: int=Field(ge=0)
    method: str=Field(pattern=r'^(off|percentage|dollars)$')
    activation_pct: float=Field(default=10,ge=0,le=10000,allow_inf_nan=False)
    distance_pct: float=Field(default=1,gt=0,lt=100,allow_inf_nan=False)
    activation_basis: str=Field(default='price',pattern=r'^(price|margin)$')
    distance_basis: str=Field(default='price',pattern=r'^(price|margin)$')
    activation_dollars: float=Field(default=2,gt=0,le=1000000,allow_inf_nan=False)
    drop_dollars: float=Field(default=.1,gt=0,le=1000000,allow_inf_nan=False)
