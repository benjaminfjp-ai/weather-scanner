import requests
import time
from datetime import datetime
import pandas as pd
import json
from dotenv import load_dotenv
import os

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

def send_telegram(message):
    if TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID:
        try:
            url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
            requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"})
        except:
            pass

def get_all_active_markets():
    markets = []
    offset = 0
    while True:
        resp = requests.get("https://gamma-api.polymarket.com/markets", params={
            "active": "true",
            "closed": "false",
            "limit": 200,
            "offset": offset,
            "order": "volume",
            "ascending": "false"
        })
        data = resp.json()
        if not data or not isinstance(data, list):
            break
        markets.extend(data)
        if len(data) < 200:
            break
        offset += 200
        time.sleep(0.4)
    return markets

def is_weather_market(market):
    title = (market.get("question") or market.get("title") or "").lower()
    keywords = ["temperature", "high temp", "low temp", "°f", "°c", "tomorrow", "today's high"]
    cities = ["new york", "chicago", "london", "los angeles", "houston", "miami", "dallas", "phoenix", "san francisco", "seattle"]
    return any(k in title for k in keywords) and any(c in title for c in cities)

def get_orderbook_liquidity(token_id):
    try:
        resp = requests.get("https://clob.polymarket.com/book", params={"token_id": token_id})
        data = resp.json()
        asks = data.get("asks", [])
        total = sum(float(a["size"]) * float(a["price"]) for a in asks)
        return round(total, 2)
    except:
        return 0

def safe_get_prices(market):
    """修复后的价格解析函数"""
    outcome_prices = market.get("outcomePrices")
    if isinstance(outcome_prices, str):
        try:
            outcome_prices = json.loads(outcome_prices)
        except:
            outcome_prices = None
    if isinstance(outcome_prices, list):
        return [float(p) for p in outcome_prices]
    return [0.0] * len(market.get("outcomes", []))

def analyze_market(market):
    question = market.get("question", "")
    outcomes = market.get("outcomes", []) or []
    prices = safe_get_prices(market)
    clob_tokens = market.get("clobTokenIds", []) or []
    
    if len(prices) < 2 or not clob_tokens:
        return None
    
    max_prob_idx = prices.index(max(prices))
    max_prob = prices[max_prob_idx]
    max_outcome = outcomes[max_prob_idx] if outcomes else f"Outcome {max_prob_idx}"
    
    candidates = []
    for i, prob in enumerate(prices):
        if prob > 0.97 and i != max_prob_idx:
            outcome_text = outcomes[i] if outcomes else f"Outcome {i}"
            token_id = clob_tokens[i] if i < len(clob_tokens) else None
            if token_id:
                liquidity = get_orderbook_liquidity(token_id)
                if liquidity >= 3000:
                    candidates.append({
                        "outcome": outcome_text,
                        "prob": prob,
                        "liquidity_usd": liquidity
                    })
    
    if candidates:
        return {
            "market_title": question,
            "max_prob_outcome": max_outcome,
            "max_prob": max_prob,
            "candidates": candidates,
            "url": f"https://polymarket.com/{market.get('slug', '')}"
        }
    return None

def main_scan():
    print(f"[{datetime.now()}] 开始扫描 Polymarket 天气市场...")
    markets = get_all_active_markets()
    weather_markets = [m for m in markets if is_weather_market(m)]
    
    results = []
    for m in weather_markets:
        analysis = analyze_market(m)
        if analysis:
            results.append(analysis)
    
    if results:
        print(f"\n✅ 找到 {len(results)} 个符合条件的天气机会！")
        for r in results:
            print(f"\n标题: {r['market_title']}")
            print(f"最高概率: {r['max_prob_outcome']} ({r['max_prob']:.1%})")
            for c in r['candidates']:
                print(f"→ No概率 {c['prob']:.1%} | 卖单流动性 ${c['liquidity_usd']} | {r['url']}")
        
        msg = f"🚨 **找到 {len(results)} 个高概率天气机会！**\n请立刻查看并下单。"
        send_telegram(msg)
    else:
        print("本次未找到符合条件的选项。")

if __name__ == "__main__":
    main_scan()