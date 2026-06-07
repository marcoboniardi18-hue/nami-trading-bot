import requests
import time
from datetime import datetime
import os

# --- CONFIG ---
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT"]

CHECK_HOUR = 20
CHECK_MINUTE = 10

MAX_DAILY_TRADES = 3

last_run_day = None


# --- FUNZIONI BASE ---

def get_klines(symbol):
    url = "https://api.binance.com/api/v3/klines?symbol=" + symbol + "&interval=4h&limit=200"
    data = requests.get(url).json()

    closes = []
    highs = []
    lows = []
    volumes = []

    for candle in data:
        highs.append(float(candle[2]))
        lows.append(float(candle[3]))
        closes.append(float(candle[4]))
        volumes.append(float(candle[5]))

    return closes, highs, lows, volumes


def calculate_ema(prices, period):
    ema = prices[0]
    multiplier = 2 / (period + 1)

    for price in prices:
        ema = (price - ema) * multiplier + ema

    return ema


def send_telegram(message):
    url = "https://api.telegram.org/bot" + TELEGRAM_TOKEN + "/sendMessage"
    params = {"chat_id": CHAT_ID, "text": message}
    requests.get(url, params=params)


# --- LOGICA METODO ---

def trend_filter(closes):
    ema50 = calculate_ema(closes, 50)
    ema200 = calculate_ema(closes, 200)
    price = closes[-1]

    valid = price > ema200 and ema50 >= ema200
    return valid, price, ema50, ema200


def candle_structure(closes, highs, lows):
    body = abs(closes[-1] - closes[-2])
    range_candle = highs[-1] - lows[-1]

    if range_candle == 0:
        return False

    body_ratio = body / range_candle
    return body_ratio >= 0.5


def volume_check(volumes):
    avg_volume = sum(volumes[-20:-1]) / 19
    return volumes[-1] > avg_volume


def pullback_ema(price, ema50):
    distance = (price - ema50) / ema50 * 100
    return -1 <= distance <= 1


def shallow_pullback(price, lows):
    recent_low = min(lows[-5:])
    distance = (price - recent_low) / price * 100
    return 1.5 <= distance <= 3


def breakout(price, highs):
    recent_high = max(highs[-10:])
    return price > recent_high


# --- DECISION ENGINE ---

def evaluate(symbol):
    closes, highs, lows, volumes = get_klines(symbol)

    trend_ok, price, ema50, ema200 = trend_filter(closes)

    if not trend_ok:
        return "NON AGIRE", "-", price, None

    # SETUP A
    if pullback_ema(price, ema50) and candle_structure(closes, highs, lows) and volume_check(volumes):
        return "AGIRE", "SETUP A", price, ema50

    # SETUP C
    if shallow_pullback(price, lows) and candle_structure(closes, highs, lows):
        return "AGIRE", "SETUP C", price, ema50

    # SETUP B
    if breakout(price, highs) and volume_check(volumes):
        return "AGIRE", "SETUP B", price, ema50

    return "NON AGIRE", "-", price, None


# --- MAIN RUN ---

def run():
    global last_run_day

    now = datetime.now()

    # evita doppia esecuzione nello stesso giorno
    if last_run_day == now.date():
        return

    # controllo orario preciso
    if not (now.hour == CHECK_HOUR and now.minute >= CHECK_MINUTE):
        return

    print("=== NAMI V3.5 RUN ===", now)

    message = "📊 NAMI V3.5 REPORT\n\n"

    for symbol in symbols:

        decision, setup, price, ema50 = evaluate(symbol)

        message += symbol + "\n"
        message += "Decisione: " + decision + "\n"
        message += "Setup: " + setup + "\n"

        if decision == "AGIRE":
            entry = price
            stop = round(price * 0.97, 4)
            target1 = round(price * 1.03, 4)
            target2 = round(price * 1.05, 4)

            message += "Entry: " + str(entry) + "\n"
            message += "Stop: " + str(stop) + "\n"
            message += "Target: " + str(target1) + " / " + str(target2) + "\n"

        message += "\n"

    send_telegram(message)

    print(message)
    print("=== END ===")

    last_run_day = now.date()


# --- LOOP CONTINUO ---

while True:
    try:
        print("Worker alive:", datetime.now())
        run()
        time.sleep(60)
    except Exception as e:
        print("ERROR:", e)
        time.sleep(60)
