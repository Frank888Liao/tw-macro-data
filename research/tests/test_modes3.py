"""資金模式 v3 再平衡移轉的單元測試（GPT 第四輪 P1-02）。只測 transfer()，不載入行情。"""
import os, sys, importlib.util, types
HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(os.path.dirname(HERE), "modes3.py"), encoding="utf-8").read()
fn = src[src.index("def transfer("):src.index("def simulate(")]
ns = {}; exec(fn, ns); transfer = ns["transfer"]


def test_gpt4_example_partial_transfer():
    """GPT 例子：台指期 8 萬、個股期 12 萬（可動用現金只有 5,000）、目標各 10 萬 → 只能移 5,000，其餘延後"""
    amt, free = transfer(20_000, 80_000, 10_000, 5_000)
    assert amt == 5_000 and free == 5_000


def test_enough_cash_full_transfer():
    amt, _ = transfer(20_000, 80_000, 10_000, 30_000)
    assert amt == 20_000


def test_tx_keeps_margin():
    """台指期要移出 5 萬，但權益 12 萬、已用保證金 9 萬 → 最多移 3 萬"""
    amt, free = transfer(-50_000, 120_000, 90_000, 0)
    assert amt == -30_000 and free == 30_000


def test_negative_cash_moves_nothing():
    amt, _ = transfer(10_000, 80_000, 0, -300)
    assert amt == 0
