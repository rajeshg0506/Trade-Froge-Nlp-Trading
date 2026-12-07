import psutil
import os


def stop_all():
    current = os.getpid()
    for p in psutil.process_iter():
        try:
            if p.pid == current:
                continue
            cmd = " ".join(p.cmdline())
            if (
                "run_strategy" in cmd
                or "paper_strategy_runner" in cmd
                or "strategy_runner" in cmd
                or "generated_strategies" in cmd
                or "python_strategy_" in cmd
                or "EMA_200_" in cmd
                or "RSI_" in cmd
            ):
                p.kill()
        except Exception:
            pass