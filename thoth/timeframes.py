"""Supported Bybit candle intervals shared by charts, strategies and exits."""
INTERVALS={'1':60,'5':300,'15':900,'30':1800,'60':3600,'240':14400,'D':86400}

# Confirmation feeds may use 3m without advertising it as a selectable setup/chart.
INTERNAL_INTERVALS={'3':180}

def interval_seconds(interval):
    try:return (INTERNAL_INTERVALS if interval in INTERNAL_INTERVALS else INTERVALS)[interval]
    except KeyError:raise ValueError('Unsupported candle interval') from None

HOURLY_MINUTE_STRATEGIES=('sr_hourly_intrabar','rsi_hourly_intrabar','sr_rsi_daily','sr_inverse_intrabar')

INTRABAR_STRATEGIES=HOURLY_MINUTE_STRATEGIES+('major_pullback_30m_intrabar','order_block_intrabar','order_block_sr_intrabar','order_block_sr_1h','sma_7_50_intrabar','sr_volume_intrabar','sr_4h_daily_unfiltered','volume_delta_intrabar','volume_delta_1h_midpoint','volume_delta_1h_midpoint_sma7_exit','volume_delta_1h_windows_sma7_14_exit','volume_delta_1h_windows_no_sma_exit','sr_rsi_volume_gate','sr_order_block_gate','order_block_sr_1h_early','ob_sr_hour_gate','ob_sr_windows_two_direction','ob_sr_minute_hourly')

# Closed-bar detection uses a short execution queue too, timed from observation.
SHORT_LIVED_SIGNAL_STRATEGIES=INTRABAR_STRATEGIES+('trend_major_pullback_30m_close','trend_major_breakout_30m_close','ob_sr_30m_close_two_direction','ob_sr_30m_delayed','sr_rsi_30m_delayed','order_block_sr_1h_inverted_close','order_block_sr_1h_close')
