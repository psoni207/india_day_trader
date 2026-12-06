"""
Interactive Candlestick Charting Utilities using Plotly.
Provides rich technical chart overlays for:
1. NSE Intraday Equities (VWAP, EMA20, ORB Range, Entry, Stop, TP1, TP2).
2. Crypto Pairs (BTC & ETH with EMA Ribbon, VWAP, Bollinger Bands, Trade Levels).
Full support for both Light and Dark themes.
"""

import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def create_intraday_equity_chart(
    df: pd.DataFrame,
    symbol: str,
    entry_px: float = None,
    stop_px: float = None,
    target_px: float = None,
    tp1_px: float = None,
    orb_high: float = None,
    orb_low: float = None,
    theme: str = "dark"
) -> go.Figure:
    """Creates a 2-row Plotly chart with Candlesticks + Overlays on top and Volume on bottom."""
    df = df.copy()
    if df.index.tz is not None:
        df.index = df.index.tz_convert("Asia/Kolkata")

    time_labels = df.index.strftime("%H:%M")
    is_light = theme == "light"

    inc_col = "#059669" if is_light else "#00FFA3"
    dec_col = "#DC2626" if is_light else "#FF4976"
    entry_col = "#1E293B" if is_light else "#FFFFFF"
    tpl = "plotly_white" if is_light else "plotly_dark"

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.75, 0.25]
    )

    # 1. Candlestick
    fig.add_trace(
        go.Candlestick(
            x=time_labels,
            open=df["open"] if "open" in df.columns else df["Open"],
            high=df["high"] if "high" in df.columns else df["High"],
            low=df["low"] if "low" in df.columns else df["Low"],
            close=df["close"] if "close" in df.columns else df["Close"],
            name="Price",
            increasing_line_color=inc_col,
            decreasing_line_color=dec_col
        ),
        row=1, col=1
    )

    # 2. VWAP line
    if "vwap" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["vwap"],
                mode="lines", name="VWAP",
                line=dict(color="#D97706" if is_light else "#FFD700", width=1.8)
            ),
            row=1, col=1
        )

    # 3. EMA20 line
    if "ema20" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["ema20"],
                mode="lines", name="20 EMA",
                line=dict(color="#2563EB" if is_light else "#00BFFF", width=1.5, dash="dot")
            ),
            row=1, col=1
        )

    # 4. Opening Range Bands
    if orb_high is not None and orb_low is not None:
        fig.add_hline(y=orb_high, line_dash="dash", line_color="#F59E0B", annotation_text=f"ORB High ₹{orb_high}", row=1, col=1)
        fig.add_hline(y=orb_low, line_dash="dash", line_color="#F59E0B", annotation_text=f"ORB Low ₹{orb_low}", row=1, col=1)

    # 5. Trade Price Levels
    if entry_px is not None:
        fig.add_hline(y=entry_px, line_dash="solid", line_color=entry_col, annotation_text=f"Entry ₹{entry_px:.2f}", row=1, col=1)
    if stop_px is not None:
        fig.add_hline(y=stop_px, line_dash="dash", line_color=dec_col, annotation_text=f"Stop ₹{stop_px:.2f}", row=1, col=1)
    if tp1_px is not None:
        fig.add_hline(y=tp1_px, line_dash="dash", line_color="#D97706" if is_light else "#FFD700", annotation_text=f"TP1 (BE) ₹{tp1_px:.2f}", row=1, col=1)
    if target_px is not None:
        fig.add_hline(y=target_px, line_dash="dash", line_color=inc_col, annotation_text=f"Target ₹{target_px:.2f}", row=1, col=1)

    # 6. Volume Bars
    vol = df["volume"] if "volume" in df.columns else df["Volume"]
    colors = [inc_col if (df["close"].iloc[idx] >= df["open"].iloc[idx]) else dec_col for idx in range(len(df))]
    fig.add_trace(
        go.Bar(
            x=time_labels, y=vol,
            name="Volume",
            marker_color=colors,
            opacity=0.65,
            showlegend=False
        ),
        row=2, col=1
    )

    fig.update_layout(
        title=None,
        template=tpl,
        height=480,
        xaxis_rangeslider_visible=False,
        margin=dict(l=40, r=40, t=32, b=30),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0.0, font=dict(size=11))
    )

    return fig


def create_crypto_candlestick_chart(
    df: pd.DataFrame,
    pair_name: str,
    entry_px: float = None,
    stop_px: float = None,
    target_1: float = None,
    target_2: float = None,
    theme: str = "dark"
) -> go.Figure:
    """Creates an interactive Plotly chart for BTC or ETH with EMA ribbon, VWAP, Bollinger Bands, and Volume."""
    df = df.copy()
    time_labels = df.index.strftime("%d-%b %H:%M")
    is_light = theme == "light"

    inc_col = "#059669" if is_light else "#00FFA3"
    dec_col = "#DC2626" if is_light else "#FF4976"
    entry_col = "#1E293B" if is_light else "#FFFFFF"
    tpl = "plotly_white" if is_light else "plotly_dark"

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.75, 0.25]
    )

    # 1. Candlestick
    fig.add_trace(
        go.Candlestick(
            x=time_labels,
            open=df["open"], high=df["high"], low=df["low"], close=df["close"],
            name="Price",
            increasing_line_color=inc_col,
            decreasing_line_color=dec_col
        ),
        row=1, col=1
    )

    # 2. EMAs
    if "ema9" in df.columns:
        fig.add_trace(
            go.Scatter(x=time_labels, y=df["ema9"], mode="lines", name="9 EMA", line=dict(color="#10B981" if is_light else "#00FF66", width=1.5)),
            row=1, col=1
        )
    if "ema21" in df.columns:
        fig.add_trace(
            go.Scatter(x=time_labels, y=df["ema21"], mode="lines", name="21 EMA", line=dict(color="#F59E0B" if is_light else "#FFA500", width=1.5)),
            row=1, col=1
        )
    elif "ema20" in df.columns:
        fig.add_trace(
            go.Scatter(x=time_labels, y=df["ema20"], mode="lines", name="20 EMA", line=dict(color="#0284C7" if is_light else "#00E5FF", width=1.5)),
            row=1, col=1
        )
    if "ema50" in df.columns:
        fig.add_trace(
            go.Scatter(x=time_labels, y=df["ema50"], mode="lines", name="50 EMA", line=dict(color="#D97706" if is_light else "#FFD700", width=1.5)),
            row=1, col=1
        )
    if "ema200" in df.columns:
        fig.add_trace(
            go.Scatter(x=time_labels, y=df["ema200"], mode="lines", name="200 EMA", line=dict(color="#7C3AED" if is_light else "#FF007F", width=2.0)),
            row=1, col=1
        )

    # 3. VWAP
    if "vwap" in df.columns:
        fig.add_trace(
            go.Scatter(x=time_labels, y=df["vwap"], mode="lines", name="VWAP", line=dict(color="#4F46E5" if is_light else "#B388FF", width=1.5, dash="dash")),
            row=1, col=1
        )

    # 4. Bollinger Bands
    if "bb_upper" in df.columns and "bb_lower" in df.columns:
        bb_line = "rgba(100,116,139,0.3)" if is_light else "rgba(255,255,255,0.2)"
        bb_fill = "rgba(100,116,139,0.06)" if is_light else "rgba(255,255,255,0.03)"
        fig.add_trace(
            go.Scatter(x=time_labels, y=df["bb_upper"], mode="lines", name="Bollinger Bands", line=dict(color=bb_line, width=1)),
            row=1, col=1
        )
        fig.add_trace(
            go.Scatter(x=time_labels, y=df["bb_lower"], mode="lines", name="BB Lower", line=dict(color=bb_line, width=1), fill="tonexty", fillcolor=bb_fill, showlegend=False),
            row=1, col=1
        )

    # 5. Levels
    if entry_px is not None:
        fig.add_hline(y=entry_px, line_dash="solid", line_color=entry_col, annotation_text=f"Entry ${entry_px:,.2f}", row=1, col=1)
    if stop_px is not None:
        fig.add_hline(y=stop_px, line_dash="dash", line_color=dec_col, annotation_text=f"Stop ${stop_px:,.2f}", row=1, col=1)
    if target_1 is not None:
        fig.add_hline(y=target_1, line_dash="dash", line_color="#D97706" if is_light else "#FFD700", annotation_text=f"TP1 ${target_1:,.2f}", row=1, col=1)
    if target_2 is not None:
        fig.add_hline(y=target_2, line_dash="dash", line_color=inc_col, annotation_text=f"TP2 ${target_2:,.2f}", row=1, col=1)

    # 6. Volume
    colors = [inc_col if (df["close"].iloc[idx] >= df["open"].iloc[idx]) else dec_col for idx in range(len(df))]
    fig.add_trace(
        go.Bar(x=time_labels, y=df["volume"], name="Volume", marker_color=colors, opacity=0.6, showlegend=False),
        row=2, col=1
    )

    fig.update_layout(
        title=None,
        template=tpl,
        height=520,
        xaxis_rangeslider_visible=False,
        margin=dict(l=40, r=40, t=32, b=25),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.01,
            xanchor="left",
            x=0.0,
            font=dict(size=11)
        )
    )

    return fig


def create_order_block_candlestick_chart(
    df: pd.DataFrame,
    symbol: str,
    order_blocks: list = None,
    fvgs: list = None,
    liquidity_pools: dict = None,
    theme: str = "dark"
) -> go.Figure:
    """
    Renders an institutional Smart Money Concepts (SMC) candlestick chart
    with automated Order Block zones, Fair Value Gaps, and Liquidity Pools.
    """
    if df is None or len(df) == 0:
        # Fallback empty figure
        fig = go.Figure()
        fig.update_layout(title="No chart data available", template="plotly_dark")
        return fig

    df = df.copy()
    if df.index.tz is not None:
        try:
            df.index = df.index.tz_convert("Asia/Kolkata")
        except Exception:
            pass

    time_labels = df.index.strftime("%d-%b %H:%M") if hasattr(df.index, "strftime") else [str(x) for x in df.index]
    is_light = theme == "light"

    inc_col = "#059669" if is_light else "#00FFA3"
    dec_col = "#DC2626" if is_light else "#FF4976"
    tpl = "plotly_white" if is_light else "plotly_dark"

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.75, 0.25]
    )

    # 1. Candlestick
    c_open = df["open"] if "open" in df.columns else df["Open"]
    c_high = df["high"] if "high" in df.columns else df["High"]
    c_low = df["low"] if "low" in df.columns else df["Low"]
    c_close = df["close"] if "close" in df.columns else df["Close"]

    fig.add_trace(
        go.Candlestick(
            x=time_labels,
            open=c_open, high=c_high, low=c_low, close=c_close,
            name=f"{symbol} Price",
            increasing_line_color=inc_col,
            decreasing_line_color=dec_col
        ),
        row=1, col=1
    )

    # 2. VWAP if available
    if "vwap" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["vwap"], mode="lines", name="VWAP",
                line=dict(color="#FFD700" if not is_light else "#D97706", width=1.5, dash="dash")
            ),
            row=1, col=1
        )

    # 3. Order Blocks (Zones)
    if order_blocks:
        shapes = []
        annotations = []
        n_bars = len(time_labels)

        for ob in order_blocks[-6:]:  # show up to 6 most relevant OBs
            bar_idx = min(max(ob.get("bar_index", 0), 0), n_bars - 1)
            x0 = time_labels[bar_idx]
            x1 = time_labels[-1]
            y0 = ob["bottom"]
            y1 = ob["top"]
            is_bull = ob["type"] == "BULLISH_OB"
            is_fresh = ob.get("status") == "ACTIVE_FRESH"

            fill_c = "rgba(16, 185, 129, 0.22)" if is_bull else "rgba(239, 68, 68, 0.22)"
            line_c = "#10B981" if is_bull else "#EF4444"
            line_dash = "solid" if is_fresh else "dot"

            shapes.append(dict(
                type="rect",
                xref="x", yref="y",
                x0=x0, x1=x1,
                y0=y0, y1=y1,
                fillcolor=fill_c,
                line=dict(color=line_c, width=1.2, dash=line_dash)
            ))

            lbl = f"{'🟢 Demand OB' if is_bull else '🔴 Supply OB'} ({'Fresh' if is_fresh else 'Tested'})"
            annotations.append(dict(
                x=x1, y=(y0 + y1) / 2.0,
                xref="x", yref="y",
                text=lbl,
                showarrow=False,
                xanchor="right",
                font=dict(size=10, color=line_c),
                bgcolor="rgba(0,0,0,0.5)" if not is_light else "rgba(255,255,255,0.7)"
            ))

        fig.update_layout(shapes=shapes, annotations=annotations)

    # 4. Liquidity Pools (Equal Highs & Lows)
    if liquidity_pools:
        for bsl in liquidity_pools.get("buy_side_liquidity", [])[:2]:
            fig.add_hline(
                y=bsl, line_dash="dashdot", line_color="#F59E0B",
                annotation_text=f"Buy-Side Liquidity (EQH) ₹{bsl:,.2f}",
                annotation_position="top left", row=1, col=1
            )
        for ssl in liquidity_pools.get("sell_side_liquidity", [])[:2]:
            fig.add_hline(
                y=ssl, line_dash="dashdot", line_color="#38BDF8",
                annotation_text=f"Sell-Side Liquidity (EQL) ₹{ssl:,.2f}",
                annotation_position="bottom left", row=1, col=1
            )

    # 5. Volume Subplot
    c_vol = df["volume"] if "volume" in df.columns else df.get("Volume", None)
    if c_vol is not None:
        colors = [inc_col if (c_close.iloc[idx] >= c_open.iloc[idx]) else dec_col for idx in range(len(df))]
        fig.add_trace(
            go.Bar(x=time_labels, y=c_vol, name="Volume", marker_color=colors, opacity=0.55, showlegend=False),
            row=2, col=1
        )

    fig.update_layout(
        template=tpl,
        height=540,
        xaxis_rangeslider_visible=False,
        margin=dict(l=40, r=40, t=25, b=25),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0.0, font=dict(size=11))
    )

    return fig


def create_fo_market_breadth_dot_terminal(
    heatmap_data: list,
    theme: str = "dark"
) -> go.Figure:
    """
    Renders the signature order-block.com 'Market X-Ray / Dot Terminal' Heatmap.
    Plots all F&O stocks across sectors mapped relative to 0% baseline,
    sized by RVOL and colored by SMC Order Block momentum.
    """
    if not heatmap_data:
        fig = go.Figure()
        fig.update_layout(title="No F&O heatmap data available", template="plotly_dark")
        return fig

    is_light = theme == "light"
    tpl = "plotly_white" if is_light else "plotly_dark"

    symbols = [r["symbol"] for r in heatmap_data]
    sectors = [r["sector"] for r in heatmap_data]
    p_changes = [r["pChange"] for r in heatmap_data]
    rvols = [r.get("rvol", 1.0) for r in heatmap_data]
    ltps = [r["ltp"] for r in heatmap_data]
    biases = [r.get("bias", "NEUTRAL") for r in heatmap_data]
    setups = [r.get("active_setup", "-") for r in heatmap_data]
    rrs = [r.get("risk_reward", 1.0) for r in heatmap_data]

    # Assign distinct colors based on SMC bias and momentum
    colors = []
    for pchg, bias in zip(p_changes, biases):
        if "BULLISH" in bias or bias == "AT_DEMAND_ORDER_BLOCK":
            colors.append("#10B981" if pchg >= 0 else "#34D399")
        elif "BEARISH" in bias or bias == "AT_SUPPLY_ORDER_BLOCK":
            colors.append("#EF4444" if pchg < 0 else "#F87171")
        elif pchg > 0:
            colors.append("#059669")
        else:
            colors.append("#DC2626")

    # Scale bubble sizes nicely between 10 and 26
    bubble_sizes = [min(max(r * 11, 10), 28) for r in rvols]

    hover_texts = [
        f"<b>{sym}</b> ({sec})<br>"
        f"LTP: ₹{ltp:,.2f} | Change: {pchg:+.2f}%<br>"
        f"RVOL: {rv:.2f}x | Bias: {b}<br>"
        f"SMC Setup: <b>{st}</b> | R:R: {rr:.1f}x"
        for sym, sec, ltp, pchg, rv, b, st, rr in zip(symbols, sectors, ltps, p_changes, rvols, biases, setups, rrs)
    ]

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=sectors,
        y=p_changes,
        mode="markers+text",
        text=symbols,
        textposition="top center",
        textfont=dict(size=9, color="#94A3B8" if not is_light else "#475569"),
        marker=dict(
            size=bubble_sizes,
            color=colors,
            opacity=0.85,
            line=dict(width=1.5, color="#FFFFFF" if not is_light else "#1E293B")
        ),
        hovertext=hover_texts,
        hoverinfo="text",
        showlegend=False
    ))

    # Add 0% Neutral Baseline (order-block.com signature baseline)
    fig.add_hline(
        y=0.0,
        line_dash="dash",
        line_color="#E2E8F0" if not is_light else "#64748B",
        line_width=1.5,
        annotation_text="0.00% Session Baseline",
        annotation_position="bottom right"
    )

    fig.update_layout(
        template=tpl,
        height=520,
        margin=dict(l=40, r=40, t=30, b=40),
        xaxis=dict(
            title="NSE F&O Sectors",
            tickangle=-25,
            showgrid=True,
            gridcolor="rgba(255,255,255,0.06)" if not is_light else "rgba(0,0,0,0.06)"
        ),
        yaxis=dict(
            title="Intraday Momentum (% Change)",
            zeroline=False,
            showgrid=True,
            gridcolor="rgba(255,255,255,0.06)" if not is_light else "rgba(0,0,0,0.06)"
        )
    )

    return fig


def create_options_liquidity_heatmap(
    opt_chain_data: dict,
    theme: str = "dark"
) -> go.Figure:
    """
    Renders an institutional Open Interest (OI) & Liquidity depth chart
    highlighting Call Walls (Resistance) vs Put Walls (Support) across strikes.
    """
    if not opt_chain_data or "strikes" not in opt_chain_data:
        fig = go.Figure()
        fig.update_layout(title="No option chain data available", template="plotly_dark")
        return fig

    is_light = theme == "light"
    tpl = "plotly_white" if is_light else "plotly_dark"

    strikes_data = opt_chain_data.get("strikes", [])
    if not strikes_data:
        fig = go.Figure()
        fig.update_layout(title="No strike data", template=tpl)
        return fig

    strikes = [s["strike"] for s in strikes_data]
    call_ois = [s.get("call_oi", 0) for s in strikes_data]
    put_ois = [s.get("put_oi", 0) for s in strikes_data]

    fig = go.Figure()

    # Call Open Interest (Resistance / Supply)
    fig.add_trace(go.Bar(
        x=strikes,
        y=call_ois,
        name="Call OI (Institutional Resistance)",
        marker_color="#EF4444",
        opacity=0.8
    ))

    # Put Open Interest (Support / Demand)
    fig.add_trace(go.Bar(
        x=strikes,
        y=put_ois,
        name="Put OI (Institutional Support)",
        marker_color="#10B981",
        opacity=0.8
    ))

    # Mark ATM, Call Wall, Put Wall, Max Pain
    atm_strike = opt_chain_data.get("atm_strike")
    call_wall = opt_chain_data.get("major_call_wall")
    put_wall = opt_chain_data.get("major_put_wall")
    max_pain = opt_chain_data.get("max_pain_strike")

    if atm_strike:
        fig.add_vline(x=atm_strike, line_dash="solid", line_color="#38BDF8", annotation_text=f"ATM {atm_strike}")
    if call_wall:
        fig.add_vline(x=call_wall, line_dash="dash", line_color="#F87171", annotation_text=f"Call Wall {call_wall}")
    if put_wall:
        fig.add_vline(x=put_wall, line_dash="dash", line_color="#34D399", annotation_text=f"Put Wall {put_wall}")
    if max_pain:
        fig.add_vline(x=max_pain, line_dash="dot", line_color="#F59E0B", annotation_text=f"Max Pain {max_pain}")

    fig.update_layout(
        template=tpl,
        barmode="group",
        height=480,
        margin=dict(l=40, r=40, t=30, b=30),
        xaxis=dict(title="Strike Price", type="category", tickangle=-45),
        yaxis=dict(title="Open Interest (Contracts)"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0.0)
    )

    return fig


def create_nifty_intraday_scalper_chart(
    df: pd.DataFrame,
    symbol: str = "NIFTY 50",
    or_high: float = None,
    or_low: float = None,
    cpr_data: dict = None,
    entry_px: float = None,
    stop_px: float = None,
    tp1_px: float = None,
    tp2_px: float = None,
    theme: str = "dark"
) -> go.Figure:
    """
    Professional 2-row multi-indicator intraday chart for NIFTY 50 options scalping.
    Overlays: VWAP, EMA9, EMA20, Supertrend, CPR (TC/Pivot/BC), 15m ORB High/Low, and Trade Levels.
    Bottom row: Volume with color-coded bars + RSI secondary overlay.
    """
    if df is None or df.empty:
        fig = go.Figure()
        fig.update_layout(title="Awaiting live intraday feed...", template="plotly_dark")
        return fig

    df = df.copy()
    if df.index.tz is not None:
        try:
            df.index = df.index.tz_convert("Asia/Kolkata")
        except Exception:
            pass

    time_labels = df.index.strftime("%H:%M") if hasattr(df.index, "strftime") else [str(x) for x in df.index]
    is_light = theme == "light"

    inc_col = "#059669" if is_light else "#00FFA3"
    dec_col = "#DC2626" if is_light else "#FF4976"
    tpl = "plotly_white" if is_light else "plotly_dark"

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.04,
        row_heights=[0.75, 0.25]
    )

    # 1. Candlesticks
    c_open = df["open"] if "open" in df.columns else df["Open"]
    c_high = df["high"] if "high" in df.columns else df["High"]
    c_low = df["low"] if "low" in df.columns else df["Low"]
    c_close = df["close"] if "close" in df.columns else df["Close"]

    fig.add_trace(
        go.Candlestick(
            x=time_labels,
            open=c_open, high=c_high, low=c_low, close=c_close,
            name=f"{symbol}",
            increasing_line_color=inc_col,
            decreasing_line_color=dec_col
        ),
        row=1, col=1
    )

    # 2. VWAP
    if "vwap" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["vwap"], mode="lines", name="VWAP",
                line=dict(color="#FFD700" if not is_light else "#D97706", width=2.0)
            ),
            row=1, col=1
        )

    # 3. EMA 9
    if "ema9" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["ema9"], mode="lines", name="EMA 9",
                line=dict(color="#38BDF8" if not is_light else "#0284C7", width=1.4)
            ),
            row=1, col=1
        )

    # 4. EMA 20
    if "ema20" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["ema20"], mode="lines", name="EMA 20",
                line=dict(color="#E879F9" if not is_light else "#9333EA", width=1.4, dash="dot")
            ),
            row=1, col=1
        )

    # 5. Supertrend
    if "supertrend" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["supertrend"], mode="lines", name="Supertrend",
                line=dict(color="#10B981" if df.get("st_direction", pd.Series([1]*len(df))).iloc[-1] == 1 else "#EF4444", width=1.5, dash="dash")
            ),
            row=1, col=1
        )

    # 6. Central Pivot Range (CPR)
    if cpr_data:
        p_val = cpr_data.get("pivot")
        tc_val = cpr_data.get("tc")
        bc_val = cpr_data.get("bc")
        cpr_col = "rgba(56, 189, 248, 0.7)" if not is_light else "rgba(14, 116, 144, 0.7)"
        if p_val:
            fig.add_hline(y=p_val, line_dash="dash", line_color=cpr_col, line_width=1.2, annotation_text=f"Pivot {p_val:.0f}", row=1, col=1)
        if tc_val:
            fig.add_hline(y=tc_val, line_dash="dot", line_color=cpr_col, line_width=1.0, annotation_text=f"TC {tc_val:.0f}", row=1, col=1)
        if bc_val:
            fig.add_hline(y=bc_val, line_dash="dot", line_color=cpr_col, line_width=1.0, annotation_text=f"BC {bc_val:.0f}", row=1, col=1)

    # 7. Opening Range Bands (15m ORB)
    if or_high is not None and or_low is not None:
        fig.add_hline(y=or_high, line_dash="solid", line_color="#F59E0B", line_width=1.6, annotation_text=f"ORB High {or_high:.0f}", row=1, col=1)
        fig.add_hline(y=or_low, line_dash="solid", line_color="#F59E0B", line_width=1.6, annotation_text=f"ORB Low {or_low:.0f}", row=1, col=1)

    # 8. Active Trade Execution Levels
    if entry_px is not None:
        fig.add_hline(y=entry_px, line_dash="solid", line_color="#38BDF8", line_width=1.8, annotation_text=f"Entry {entry_px:,.1f}", row=1, col=1)
    if stop_px is not None:
        fig.add_hline(y=stop_px, line_dash="dash", line_color="#EF4444", line_width=1.6, annotation_text=f"SL {stop_px:,.1f}", row=1, col=1)
    if tp1_px is not None:
        fig.add_hline(y=tp1_px, line_dash="dash", line_color="#10B981", line_width=1.4, annotation_text=f"TP1 {tp1_px:,.1f}", row=1, col=1)
    if tp2_px is not None:
        fig.add_hline(y=tp2_px, line_dash="dash", line_color="#34D399", line_width=1.6, annotation_text=f"TP2 {tp2_px:,.1f}", row=1, col=1)

    # 9. Volume Subplot
    c_vol = df["volume"] if "volume" in df.columns else df.get("Volume", None)
    if c_vol is not None:
        colors = [inc_col if (c_close.iloc[idx] >= c_open.iloc[idx]) else dec_col for idx in range(len(df))]
        fig.add_trace(
            go.Bar(x=time_labels, y=c_vol, name="Volume", marker_color=colors, opacity=0.6, showlegend=False),
            row=2, col=1
        )

    fig.update_layout(
        template=tpl,
        height=540,
        xaxis_rangeslider_visible=False,
        margin=dict(l=40, r=40, t=28, b=25),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0.0, font=dict(size=11))
    )

    return fig


def create_micro_scalp_chart(
    df: pd.DataFrame,
    asset_name: str = "ASSET",
    entry_px: float = None,
    stop_px: float = None,
    tp1_px: float = None,
    tp2_px: float = None,
    range_high: float = None,
    range_low: float = None,
    theme: str = "dark",
    symbol: str = None,
    **kwargs
) -> go.Figure:
    """
    Precision multi-indicator micro-scalper chart for Gold, Bitcoin, or NIFTY.
    Overlays: Bollinger Band Shaded Range Channel, Donchian High/Low Ceiling & Floor,
    VWAP, and Active Trade Scalp Levels.
    Bottom Subplot: Fast RSI (7) with 70/30 exhaustion zones.
    """
    if symbol is not None:
        asset_name = symbol
    if df is None or df.empty:
        fig = go.Figure()
        fig.update_layout(title=f"Awaiting live {asset_name} micro-tape...", template="plotly_dark")
        return fig

    df = df.copy()
    if df.index.tz is not None:
        try:
            df.index = df.index.tz_convert("Asia/Kolkata")
        except Exception:
            pass

    time_labels = df.index.strftime("%H:%M") if hasattr(df.index, "strftime") else [str(x) for x in df.index]
    is_light = theme == "light"

    inc_col = "#059669" if is_light else "#00FFA3"
    dec_col = "#DC2626" if is_light else "#FF4976"
    tpl = "plotly_white" if is_light else "plotly_dark"

    fig = make_subplots(
        rows=2, cols=1,
        shared_xaxes=True,
        vertical_spacing=0.05,
        row_heights=[0.72, 0.28]
    )

    # 1. Candlesticks
    c_open = df["open"] if "open" in df.columns else df["Open"]
    c_high = df["high"] if "high" in df.columns else df["High"]
    c_low = df["low"] if "low" in df.columns else df["Low"]
    c_close = df["close"] if "close" in df.columns else df["Close"]

    fig.add_trace(
        go.Candlestick(
            x=time_labels,
            open=c_open, high=c_high, low=c_low, close=c_close,
            name=f"{asset_name} Price",
            increasing_line_color=inc_col,
            decreasing_line_color=dec_col
        ),
        row=1, col=1
    )

    # 2. Bollinger Bands Shaded Range Channel
    if "bb_upper" in df.columns and "bb_lower" in df.columns:
        bb_line = "rgba(100, 116, 139, 0.35)" if is_light else "rgba(148, 163, 184, 0.3)"
        bb_fill = "rgba(56, 189, 248, 0.07)" if not is_light else "rgba(14, 116, 144, 0.05)"
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["bb_upper"], mode="lines", name="BB Upper (Ceiling)",
                line=dict(color=bb_line, width=1.1, dash="dot")
            ),
            row=1, col=1
        )
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["bb_lower"], mode="lines", name="BB Lower (Floor)",
                line=dict(color=bb_line, width=1.1, dash="dot"),
                fill="tonexty", fillcolor=bb_fill
            ),
            row=1, col=1
        )
    if "sma20" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["sma20"], mode="lines", name="BB Mean (20 SMA)",
                line=dict(color="#A855F7" if not is_light else "#7E22CE", width=1.0, dash="dash")
            ),
            row=1, col=1
        )

    # 3. VWAP
    if "vwap" in df.columns:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=df["vwap"], mode="lines", name="VWAP",
                line=dict(color="#FFD700" if not is_light else "#D97706", width=1.8)
            ),
            row=1, col=1
        )

    # 4. Donchian Range Floor & Ceiling
    if range_high is not None and range_low is not None:
        fig.add_hline(y=range_high, line_dash="solid", line_color="#38BDF8", line_width=1.3, annotation_text=f"Range High {range_high:,.1f}", row=1, col=1)
        fig.add_hline(y=range_low, line_dash="solid", line_color="#38BDF8", line_width=1.3, annotation_text=f"Range Low {range_low:,.1f}", row=1, col=1)

    # 5. Active Scalp Levels
    if entry_px is not None:
        fig.add_hline(y=entry_px, line_dash="solid", line_color="#FFFFFF" if not is_light else "#1E293B", line_width=1.8, annotation_text=f"Entry {entry_px:,.2f}", row=1, col=1)
    if stop_px is not None:
        fig.add_hline(y=stop_px, line_dash="dash", line_color="#EF4444", line_width=1.6, annotation_text=f"SL {stop_px:,.2f}", row=1, col=1)
    if tp1_px is not None:
        fig.add_hline(y=tp1_px, line_dash="dash", line_color="#F59E0B", line_width=1.4, annotation_text=f"TP1 (BE) {tp1_px:,.2f}", row=1, col=1)
    if tp2_px is not None:
        fig.add_hline(y=tp2_px, line_dash="dash", line_color="#10B981", line_width=1.6, annotation_text=f"TP2 {tp2_px:,.2f}", row=1, col=1)

    # 6. Bottom Row: Fast RSI (7)
    rsi_col = df["rsi7"] if "rsi7" in df.columns else (df["rsi"] if "rsi" in df.columns else None)
    if rsi_col is not None:
        fig.add_trace(
            go.Scatter(
                x=time_labels, y=rsi_col, mode="lines", name="RSI (7)",
                line=dict(color="#00FFA3" if not is_light else "#059669", width=1.5)
            ),
            row=2, col=1
        )
        # Add 70/30 and 50 horizontal lines
        fig.add_hline(y=70, line_dash="dot", line_color="rgba(239, 68, 68, 0.6)", row=2, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color="rgba(16, 185, 129, 0.6)", row=2, col=1)
        fig.add_hline(y=50, line_dash="dash", line_color="rgba(148, 163, 184, 0.3)", row=2, col=1)

    fig.update_layout(
        template=tpl,
        height=520,
        xaxis_rangeslider_visible=False,
        margin=dict(l=40, r=40, t=25, b=25),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0.0, font=dict(size=10))
    )

    return fig



