export interface TickerItem {
  symbol: string;
  name: string;
  price: number;
  change: number;
  change_pct: number;
  high?: number;
  low?: number;
  currency: string;
  formatted: string;
}

export interface MarketFeedData {
  tickers: Record<string, TickerItem>;
  market_status: {
    is_open: boolean;
    session_name: string;
    message: string;
    current_ist: string;
  };
  global_tone: {
    tone: string;
    bias: string;
    gift_nifty_gap: number;
    us_vix: number;
    india_vix: number;
  };
}

export interface Candle {
  time: number | string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export interface ScalperSetup {
  symbol: string;
  timeframe: string;
  current_price: number;
  bias: 'BULLISH' | 'BEARISH' | 'NEUTRAL';
  score: number;
  confidence: string;
  active_signal: {
    action: 'BUY' | 'SELL' | 'WAIT' | 'IN_TRADE';
    is_in_trade?: boolean;
    trade_direction?: 'LONG' | 'SHORT';
    reason: string;
    entry_zone: [number, number];
    sl: number;
    tp1: number;
    tp2: number;
    risk_reward: string;
    urgency: string;
  } | null;
  indicators: {
    rsi7: number;
    bb_upper: number;
    bb_middle: number;
    bb_lower: number;
    bb_width_pct: number;
    donchian_high: number;
    donchian_low: number;
    vwap: number;
    ema9: number;
    ema21: number;
    macd_hist?: number;
    atr_1m?: number;
    ema20_5m?: number;
    ema50_5m?: number;
    adx_5m?: number;
  };
  candles: Candle[];
}

export interface NiftyStrategyData {
  spot_price: number;
  vwap: number;
  ema9: number;
  ema21: number;
  supertrend: {
    direction: string;
    value: number;
  };
  cpr: {
    pivot: number;
    bc: number;
    tc: number;
    r1: number;
    s1: number;
    r2: number;
    s2: number;
    range_width_pts: number;
    cpr_type: string;
    intraday_bias: string;
  };
  orb_15m: {
    high: number;
    low: number;
    range_pts: number;
    status: string;
    breakout_type: string | null;
  };
  range_box: {
    is_compressing: boolean;
    bb_bandwidth_pct: number;
    high: number;
    low: number;
    box_height_pts: number;
    tactical_recommendation: string;
  };
  active_setups: Array<{
    type: string;
    action: string;
    strike: string;
    option_type: 'CE' | 'PE';
    estimated_premium: number;
    sl_points: number;
    tp_points: number;
    max_risk_inr: number;
    est_profit_inr: number;
    lot_size: number;
    description: string;
  }>;
  candles: Candle[];
}

export interface SMCZone {
  type: string;
  timeframe: string;
  price_high: number;
  price_low: number;
  quality: string;
  is_tested: boolean;
  notes: string;
}

export interface SMCResponse {
  symbol: string;
  current_price: number;
  structure: {
    trend: string;
    bos: string;
    choch: string;
    liquidity_target: number;
  };
  order_blocks: SMCZone[];
  fvgs: SMCZone[];
  liquidity_pools: SMCZone[];
}

export interface ActiveTrade {
  trade_id: string;
  symbol: string;
  strategy_name: string;
  direction: 'LONG' | 'SHORT';
  quantity: number;
  lot_size?: number;
  entry_price: number;
  current_price: number;
  sl_price: number;
  tp_price: number;
  is_be_trailed: boolean;
  unrealized_pnl: number;
  unrealized_pnl_inr?: number;
  entry_time: string;
}

export interface ClosedTrade {
  trade_id: string;
  symbol: string;
  strategy_name: string;
  direction: string;
  quantity: number;
  entry_price: number;
  exit_price: number;
  sl_price: number;
  tp_price: number;
  entry_time: string;
  exit_time: string;
  gross_pnl: number;
  gross_pnl_inr: number;
  charges: {
    brokerage: number;
    stt: number;
    exchange_charges: number;
    gst: number;
    sebi_charges: number;
    stamp_duty: number;
    total_charges: number;
  };
  net_pnl: number;
  net_pnl_inr: number;
  result: 'WIN' | 'LOSS' | 'BREAKEVEN';
  notes: string;
}

export interface LedgerSummary {
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  win_rate_pct: number;
  gross_pnl_inr: number;
  total_charges_inr: number;
  net_pnl_inr: number;
  profit_factor: number;
  expectancy_inr: number;
  max_drawdown_inr: number;
}
