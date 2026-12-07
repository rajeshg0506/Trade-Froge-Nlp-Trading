import numpy as np
import pandas as pd


class QuantitativeMetricsCalculator:
    """
    TradeForge Quantitative Performance Metrics Calculator
    Calculates 25+ institutional-grade metrics strictly from actual executed trades
    and portfolio equity curve. Zero dummy values.
    """

    def calculate_all(self, trades, curve, initial_capital, commission_pct=0.0, slippage_pts=0.0, bars_to_days=1.0):
        initial = float(initial_capital)
        final_val = float(curve[-1]["equity"]) if curve else initial
        net_pnl = final_val - initial
        total_return = ((final_val - initial) / initial) * 100.0 if initial > 0 else 0.0

        wins = [t for t in trades if float(t.get("profit_pct", 0)) > 0]
        losses = [t for t in trades if float(t.get("profit_pct", 0)) <= 0]

        total_trades = len(trades)
        winning_trades = len(wins)
        losing_trades = len(losses)
        win_rate = (winning_trades / total_trades * 100.0) if total_trades > 0 else 0.0

        gross_profit = sum([float(t.get("pnl_amount", 0)) for t in wins]) if wins else 0.0
        gross_loss = sum([abs(float(t.get("pnl_amount", 0))) for t in losses]) if losses else 0.0

        if gross_loss > 0:
            profit_factor = round(gross_profit / gross_loss, 2)
        elif gross_profit > 0:
            profit_factor = round(gross_profit, 2)
        else:
            profit_factor = 0.0

        win_pcts = [float(t.get("profit_pct", 0)) for t in wins]
        loss_pcts = [float(t.get("profit_pct", 0)) for t in losses]

        avg_win = round(float(np.mean(win_pcts)), 2) if wins else 0.0
        avg_loss = round(float(np.mean(loss_pcts)), 2) if losses else 0.0

        if abs(avg_loss) > 0:
            risk_reward_ratio = round(abs(avg_win / avg_loss), 2)
        elif avg_win > 0:
            risk_reward_ratio = round(avg_win, 2)
        else:
            risk_reward_ratio = 0.0

        # Mathematical Expectancy
        prob_win = win_rate / 100.0
        prob_loss = 1.0 - prob_win
        expectancy = round((prob_win * avg_win) - (prob_loss * abs(avg_loss)), 2)

        # Equity Curve Analytics & Drawdown
        eq_arr = np.array([float(c["equity"]) for c in curve]) if curve else np.array([initial])
        peak = np.maximum.accumulate(eq_arr)
        drawdowns_pct = ((eq_arr - peak) / peak * 100.0)
        drawdowns_amt = eq_arr - peak

        max_dd = float(np.min(drawdowns_pct)) if len(drawdowns_pct) else 0.0
        max_dd_amt = abs(float(np.min(drawdowns_amt))) if len(drawdowns_amt) else 0.0

        # Ratios (Sharpe, Sortino, Calmar)
        ret = pd.Series(eq_arr).pct_change().dropna()
        if len(ret) > 1 and ret.std() > 0:
            sharpe_ratio = round(float((ret.mean() / ret.std()) * np.sqrt(252)), 2)
            downside_ret = ret[ret < 0]
            if len(downside_ret) and downside_ret.std() > 0:
                sortino_ratio = round(float((ret.mean() / downside_ret.std()) * np.sqrt(252)), 2)
            else:
                sortino_ratio = sharpe_ratio
        else:
            sharpe_ratio = 0.0
            sortino_ratio = 0.0

        if abs(max_dd) > 0:
            calmar_ratio = round(float(total_return / abs(max_dd)), 2)
        else:
            calmar_ratio = round(total_return, 2) if total_return > 0 else 0.0

        # Recovery Factor
        if max_dd_amt > 0:
            recovery_factor = round(float(net_pnl / max_dd_amt), 2)
        else:
            recovery_factor = round(float(net_pnl), 2) if net_pnl > 0 else 0.0

        # Streaks
        win_streak = 0
        loss_streak = 0
        curr_win = 0
        curr_loss = 0

        for t in trades:
            if float(t.get("profit_pct", 0)) > 0:
                curr_win += 1
                curr_loss = 0
                win_streak = max(win_streak, curr_win)
            else:
                curr_loss += 1
                curr_win = 0
                loss_streak = max(loss_streak, curr_loss)

        # Holding Duration
        holding_bars = [int(t.get("holding_bars", 1)) for t in trades]
        avg_holding_bars = round(float(np.mean(holding_bars)), 1) if holding_bars else 0
        avg_holding_days = round(avg_holding_bars * float(bars_to_days or 1.0), 1)

        total_comm_cost = sum([float(t.get("commission_paid", 0)) for t in trades])
        total_slip_cost = sum([float(t.get("slippage_paid", 0)) for t in trades])

        return {
            "total_return": round(total_return, 2),
            "final_value": round(final_val, 2),
            "initial_capital": round(initial, 2),
            "net_profit": round(net_pnl, 2),
            "gross_profit": round(gross_profit, 2),
            "gross_loss": round(gross_loss, 2),
            "total_trades": total_trades,
            "winning_trades": winning_trades,
            "losing_trades": losing_trades,
            "win_rate": round(win_rate, 2),
            "profit_factor": profit_factor,
            "expectancy": expectancy,
            "avg_win": avg_win,
            "average_win": avg_win,
            "avg_loss": avg_loss,
            "average_loss": avg_loss,
            "risk_reward_ratio": risk_reward_ratio,
            "max_drawdown": round(max_dd, 2),
            "max_drawdown_amount": round(max_dd_amt, 2),
            "sharpe_ratio": sharpe_ratio,
            "sortino_ratio": sortino_ratio,
            "calmar_ratio": calmar_ratio,
            "longest_win_streak": win_streak,
            "longest_loss_streak": loss_streak,
            "avg_holding_bars": avg_holding_bars,
            "avg_holding_days": avg_holding_days,
            "recovery_factor": recovery_factor,
            "total_commission": round(total_comm_cost, 2),
            "total_slippage": round(total_slip_cost, 2),
        }