import urllib.request
import urllib.parse
import ssl
import re
import json
import time
import os
import socket
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

# Set global socket timeout to 5.0s to prevent network requests from hanging indefinitely
socket.setdefaulttimeout(5.0)

JS_FILE = "prices.js"
JSON_FILE = "prices.json"

# Default fallback values matching the dashboard defaults
DEFAULT_PRICES = {
    "gold": 4509.0,
    "silver": 76.11,
    "platinum": 1973.0,
    "palladium": 1387.0,
    "copper": 6.0,          # USD/lb
    "nickel": 19143.0,
    "zinc": 3100.0,
    "lithium": 176175.0,    # CNY/t
    "uranium": 93.0,
    "cobalt": 34000.0,
    "rareearth": 245.0,
    "antimony": 22500.0,
    "tungsten": 3050.0,
    "vanadium": 10500.0,
    "niobium": 50.0,
    "titanium": 48.5,       # CNY/kg
    "fluorite": 580.0
}

DEFAULT_INDEXES = {
    "dow": {"name": "Dow Jones", "price": 50591.52, "change": -52.76, "pct": -0.10, "flag": "🇺🇸", "updated": "13 Jun, 16:07", "hist": [49200, 49350, 49500, 49800, 50100, 50350, 50400, 50200, 50150, 50250, 50450, 50600, 50591.52]},
    "nasdaq": {"name": "Nasdaq", "price": 26674.73, "change": 18.55, "pct": 0.07, "flag": "🇺🇸", "updated": "13 Jun, 01:29"},
    "asx200": {"name": "ASX 200", "price": 8450.20, "change": 45.10, "pct": 0.54, "flag": "🇦🇺", "updated": "13 Jun, 16:10"},
    "asx300": {"name": "ASX 300", "price": 8390.40, "change": 40.20, "pct": 0.48, "flag": "🇦🇺", "updated": "13 Jun, 16:10"},
    "ftse": {"name": "FTSE 100", "price": 10400.07, "change": -104.94, "pct": -1.00, "flag": "🇬🇧", "updated": "13 Jun, 16:07"}
}

INDEX_TICKERS = {
    "dow": {"name": "Dow Jones", "ticker": "^DJI", "flag": "🇺🇸"},
    "nasdaq": {"name": "Nasdaq", "ticker": "^IXIC", "flag": "🇺🇸"},
    "asx200": {"name": "ASX 200", "ticker": "^AXJO", "flag": "🇦🇺"},
    "asx300": {"name": "ASX 300", "ticker": "^AXKO", "flag": "🇦🇺"},
    "ftse": {"name": "FTSE 100", "ticker": "^FTSE", "flag": "🇬🇧"}
}

COMMODITY_FUTURES = {
    "gold": {"ticker": "GC=F", "name": "Gold"},
    "silver": {"ticker": "SI=F", "name": "Silver"},
    "platinum": {"ticker": "PL=F", "name": "Platinum"},
    "palladium": {"ticker": "PA=F", "name": "Palladium"},
    "copper": {"ticker": "HG=F", "name": "Copper"},
    "zinc": {"ticker": "ZNC=F", "name": "Zinc"},
}

SELECTED_ASX_COMPANIES = {
    # Column 1
    "PC2": "PC Gold", "TM1": "Terra Metals", "FRS": "Forrestania Resources",
    "BNZ": "BENZ Mining Corp", "MM1": "Midas Minerals", "BCN": "Beacon Minerals",
    "SLS": "Solstice Minerals", "MM8": "Medallion Metals", "WTM": "Waratah Minerals Ltd",
    "LRV": "Larvotto Resources", "TVN": "Tivan Ltd", "TGN": "Tungsten Mining",
    "EQR": "EQ Resources Ltd", "ENR": "Encounter Resources", "MI6": "Minerals 260",
    "OBM": "Ora Banda Mining Ltd", "DVP": "Develop Global", "CYL": "Catalyst Metals",
    "SPD": "Southern Palladium", "BGD": "Barton Gold Holdings",
    "STN": "Saturn Metals Ltd", "MKR": "Manuka Resources", "CRS": "Caprice Resources",
    "TNC": "True North Copper", "GML": "Gateway Mining Ltd", "SGC": "Sinclair Gold Ltd",
    "GA8": "Goldarc Resources", "SKY": "SKY Metals Ltd",
    
    # Column 2
    "BCA": "Black Canyon Ltd", "CBE": "Cobre Ltd", "USL": "Unico Silver Ltd",
    "BM1": "Ballard Mining Ltd", "LIN": "Lindian Resources Ltd", "CYM": "Cyprium Metals",
    "SGQ": "ST George Mining", "BPM": "BPM Minerals", "BMR": "Ballymore Resources",
    "FML": "Focus Minerals", "TTM": "Titan Minerals", "NMR": "Native Mineral Resources",
    "LSA": "Lachlan Star Ltd", "SKS": "SKS Technologies Group Ltd", "MP1": "Megaport Ltd",
    "EDU": "EDU Holdings Ltd", "GNP": "Genusplus Group Ltd", "4DX": "4DMEDICAL Ltd",
    "PME": "Pro Medicus Ltd", "NEU": "Neuren Pharmaceuticals Ltd",
    "AYA": "ARTRYA Ltd", "LTR": "Liontown Ltd", "PLS": "PLS Group Ltd",
    "WC8": "Wildcat Resources Ltd", "POD": "Podium Minerals",
    
    # Newly Added
    "KLI": "Killi Resources Ltd", "OMA": "Omega Oil & Gas Ltd",
    "AAR": "Astral Resources NL", "KAN": "Kantra Copper Ltd", "KRR": "King River Resources Ltd",
    "BTR": "Brightstar Resources Ltd", "MLX": "Metals X Ltd", "EMR": "Emerald Resources NL",
    "SRL": "Sunrise Energy Metals Ltd", "MEK": "Meeka Metals Ltd", "GHM": "Golden Horse Minerals Ltd"
}

WATCHLIST_B_COMPANIES = {
    "M24": "Mamba Exploration Ltd",
    "TCG": "Turaco Gold Ltd",
    "GG8": "Gorilla Gold Mines Ltd",
    "SMI": "Santana Minerals Ltd",
}

def load_stored_prices():
    prices = None
    if os.path.exists(JSON_FILE):
        try:
            with open(JSON_FILE, "r", encoding="utf-8") as f:
                prices = json.load(f)
        except Exception as e:
            print(f"Error reading prices.json: {e}")
            
    if not prices and os.path.exists(JS_FILE):
        try:
            with open(JS_FILE, "r", encoding="utf-8") as f:
                content = f.read()
                match = re.search(r'window\.LIVE_COMMODITY_PRICES\s*=\s*(\{.*?\});', content, re.DOTALL)
                if match:
                    prices = json.loads(match.group(1))
        except Exception as e:
            print(f"Error parsing prices.js: {e}")
            
    if not prices:
        prices = DEFAULT_PRICES.copy()
        
    if "indexes" not in prices:
        prices["indexes"] = DEFAULT_INDEXES.copy()
        
    return prices


def save_stored_prices(prices):
    # Save to JSON
    try:
        with open(JSON_FILE, "w", encoding="utf-8") as f:
            json.dump(prices, f, indent=2)
        print(f"Successfully saved to {JSON_FILE}")
    except Exception as e:
        print(f"Error writing to {JSON_FILE}: {e}")
        
    # Save to JS
    try:
        with open(JS_FILE, "w", encoding="utf-8") as f:
            f.write(f"window.LIVE_COMMODITY_PRICES = {json.dumps(prices, indent=2)};")
        print(f"Successfully saved to {JS_FILE}")
    except Exception as e:
        print(f"Error writing to {JS_FILE}: {e}")

# SSL context to bypass verification issues on local/GitHub runners
ctx = ssl.create_default_context()
ctx.check_hostname = False
ctx.verify_mode = ssl.CERT_NONE

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8'
}

def fetch_usd_cny():
    url = "https://query1.finance.yahoo.com/v8/finance/chart/CNY=X?interval=1d&range=1d"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=5.0) as response:
            data = json.loads(response.read().decode())
            meta = data['chart']['result'][0]['meta']
            rate = float(meta['regularMarketPrice'])
            if rate > 5.0 and rate < 10.0:
                print(f"Live USD/CNY rate fetched: {rate}")
                return rate
    except Exception as e:
        print(f"Error fetching live USD/CNY rate, using fallback 7.25: {e}")
    return 7.25

def fetch_index_price(ticker):
    encoded_ticker = ticker.replace('^', '%5E').replace('&', '%26')
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded_ticker}?interval=1d&range=1d"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=5.0) as response:
            data = json.loads(response.read().decode())
            meta = data['chart']['result'][0]['meta']
            price = float(meta['regularMarketPrice'])
            prev_close = float(meta['chartPreviousClose'])
            change = price - prev_close
            pct = (change / prev_close) * 100
            return {
                "price": round(price, 2),
                "change": round(change, 2),
                "pct": round(pct, 2),
                "updated": time.strftime("%d %b, %H:%M")
            }
    except Exception as e:
        print(f"Error fetching index {ticker}: {e}")
        return None

def fetch_index_history(ticker):
    encoded_ticker = ticker.replace('^', '%5E').replace('&', '%26')
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{encoded_ticker}?interval=1d&range=1y"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=5.0) as response:
            data = json.loads(response.read().decode())
            result = data['chart']['result'][0]
            quotes = result.get('indicators', {}).get('quote', [{}])[0]
            close_prices = quotes.get('close', [])
            return [round(c, 2) for c in close_prices if c is not None]
    except Exception as e:
        print(f"Error fetching history for {ticker}: {e}")
        return None

def fetch_single_stock_quote(code, name):
    ticker = f"{code}.AX"
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=1mo"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=5.0) as response:
            data = json.loads(response.read().decode())
            result = data['chart']['result'][0]
            meta = result['meta']
            
            price = float(meta.get('regularMarketPrice', 0))
            
            # Volume surge calculation
            current_vol = float(meta.get('regularMarketVolume', 0))
            
            timestamps = result.get('timestamp', [])
            indicators = result.get('indicators', {}).get('quote', [{}])[0]
            close = indicators.get('close', [])
            
            # Deduplicate close prices by unique trading date using exchange timezone
            gmt_offset = meta.get('gmtoffset', 36000)
            daily_closes = {}
            for t, c in zip(timestamps, close):
                if c is not None:
                    d = datetime.fromtimestamp(t + gmt_offset, timezone.utc).strftime('%Y-%m-%d')
                    daily_closes[d] = float(c)
            sorted_dates = sorted(daily_closes.keys())
            
            # Calculate daily price change and percent
            change = meta.get('fulldayChange')
            pct = meta.get('fulldayChangePercent')
            if pct is None:
                pct = meta.get('regularMarketChangePercent')
                
            if change is None or pct is None:
                if len(sorted_dates) >= 2:
                    prev_close = daily_closes[sorted_dates[-2]]
                    change = price - prev_close
                    pct = (change / prev_close) * 100 if prev_close else 0.0
                else:
                    change = 0.0
                    pct = 0.0
            else:
                change = float(change)
                pct = float(pct)
            
            # Deduplicate volumes by unique trading date
            daily_volumes = {}
            for t, v in zip(timestamps, indicators.get('volume', [])):
                if v is not None:
                    d = datetime.fromtimestamp(t + gmt_offset, timezone.utc).strftime('%Y-%m-%d')
                    daily_volumes[d] = int(v)
            sorted_vol_dates = sorted(daily_volumes.keys())
            
            volumes = list(daily_volumes.values())
            avg_vol_30d = 0.0
            volume_surge_pct = 0.0
            if volumes:
                avg_vol_30d = sum(volumes) / len(volumes)
                if avg_vol_30d > 0:
                    volume_surge_pct = ((current_vol - avg_vol_30d) / avg_vol_30d) * 100
            
            # 3-Day Price Jump calculation: checks 1-day, 2-day, and 3-day spans within the 3-day window
            price_3d_start = 0.0
            price_3d_jump_pct = 0.0
            best_jump = -999.0
            best_start = price
            
            for lookback in [1, 2, 3]:
                idx = -(lookback + 1)
                if len(sorted_dates) >= abs(idx):
                    p_start = float(daily_closes[sorted_dates[idx]])
                    if p_start > 0:
                        j = ((price - p_start) / p_start) * 100
                        if j > best_jump:
                            best_jump = j
                            best_start = p_start
                            
            if best_jump > -900:
                price_3d_jump_pct = best_jump
                price_3d_start = best_start
            else:
                price_3d_jump_pct = pct
                price_3d_start = price - change
                    
            # 3-Day Sustained Volume calculation using distinct trading sessions
            vol_3d_trend = []
            vol_3d_surge_pct = 0.0
            is_vol_sustained = False
            if len(sorted_vol_dates) >= 3:
                v1 = int(daily_volumes[sorted_vol_dates[-3]])
                v2 = int(daily_volumes[sorted_vol_dates[-2]])
                v3 = int(daily_volumes[sorted_vol_dates[-1]])
                vol_3d_trend = [v1, v2, v3]
                if avg_vol_30d > 0:
                    surge_v1 = ((v1 - avg_vol_30d) / avg_vol_30d) * 100
                    surge_v2 = ((v2 - avg_vol_30d) / avg_vol_30d) * 100
                    surge_v3 = ((v3 - avg_vol_30d) / avg_vol_30d) * 100
                    vol_3d_surge_pct = surge_v3
                    if (v3 >= v2 >= v1 or (surge_v3 >= 50.0 and v3 >= v2)) and (surge_v1 >= 30.0 or surge_v2 >= 30.0 or surge_v3 >= 50.0):
                        is_vol_sustained = True
            elif len(sorted_vol_dates) >= 1:
                vol_3d_trend = [int(daily_volumes[d]) for d in sorted_vol_dates]
            
            return code, {
                "name": name,
                "code": code,
                "price": round(price, 3),
                "change": round(change, 3),
                "pct": round(pct, 2),
                "volume": int(current_vol),
                "avg_volume": round(avg_vol_30d, 2),
                "volume_surge": round(volume_surge_pct, 2),
                "price_3d_start": round(price_3d_start, 3),
                "price_3d_jump": round(price_3d_jump_pct, 2),
                "vol_3d_trend": vol_3d_trend,
                "vol_3d_surge": round(vol_3d_surge_pct, 2),
                "vol_3d_sustained": is_vol_sustained
            }
    except Exception:
        return code, None

def fetch_watchlist_prices(companies=None, label="ASX watchlist"):
    """Fetch quotes for a dictionary of ASX companies in parallel."""
    if companies is None:
        companies = SELECTED_ASX_COMPANIES
    print(f"Fetching quotes for {len(companies)} {label} companies...")
    watchlist = {}
    with ThreadPoolExecutor(max_workers=15) as executor:
        futures = [executor.submit(fetch_single_stock_quote, code, name) for code, name in companies.items()]
        for future in futures:
            try:
                code, res = future.result(timeout=6.0)
                if res:
                    watchlist[code] = res
            except Exception:
                pass
    print(f"{label} fetch completed: {len(watchlist)} / {len(companies)} stocks updated.")
    return watchlist

def compile_watchlist_alerts(watchlist_data):
    """Compile volume surges/drops, 3-day price jumps (>=13%), and 3-day volume accumulation alerts."""
    volume_surges = []
    volume_drops = []
    price_jump_alerts = []
    volume_growth_alerts = []

    for code, stock in watchlist_data.items():
        surge = stock.get("volume_surge", 0.0)
        item_data = {
            "code": code,
            "name": stock.get("name"),
            "volume": stock.get("volume"),
            "avg_volume": stock.get("avg_volume"),
            "volume_surge": surge
        }
        if surge >= 50.0:
            volume_surges.append(item_data)
        elif surge <= -30.0:
            volume_drops.append(item_data)

        # Check 3-Day Price Jump (>= 13%)
        jump = stock.get("price_3d_jump", 0.0)
        if jump >= 13.0:
            price_jump_alerts.append({
                "code": code,
                "name": stock.get("name"),
                "start_price": stock.get("price_3d_start", 0.0),
                "current_price": stock.get("price", 0.0),
                "jump_pct": jump
            })

        # Check 3-Day Sustained Volume Surge
        if stock.get("vol_3d_sustained"):
            volume_growth_alerts.append({
                "code": code,
                "name": stock.get("name"),
                "vol_trend": stock.get("vol_3d_trend", []),
                "avg_volume": stock.get("avg_volume", 0.0),
                "surge_pct": stock.get("vol_3d_surge", 0.0)
            })

    volume_surges.sort(key=lambda x: x["volume_surge"], reverse=True)
    volume_drops.sort(key=lambda x: x["volume_surge"])
    price_jump_alerts.sort(key=lambda x: x["jump_pct"], reverse=True)
    volume_growth_alerts.sort(key=lambda x: x["surge_pct"], reverse=True)

    return volume_surges, volume_drops, price_jump_alerts, volume_growth_alerts

def fetch_asx_announcements():
    import datetime
    from concurrent.futures import ThreadPoolExecutor
    
    now = datetime.datetime.now()
    today_day_str = now.strftime("%d")            # e.g., "20"
    today_mon_str = now.strftime("%b")            # e.g., "Jul"
    today_year_str = now.strftime("%Y")          # e.g., "2026"
    today_full_date = f"{today_day_str} {today_mon_str} {today_year_str}"
    
    MEDIA_COMMENTARY_EXCLUSIONS = [
        "why is", "turning heads", "back in focus", "share price in focus", "retreats", "slips",
        "shares jump", "shares fall", "shares slide", "facing a", "under pressure",
        "caught in the", "takes a breather", "is the exploration story", "what today",
        "dips alongside", "surges to the top", "whats behind", "breakdown risk",
        "leading the ai", "fair value debate", "is it a buy", "head & shoulders",
        "latest gain"
    ]
    
    print(f"Fetching genuine official ASX company announcements released TODAY ({today_full_date})...")
    
    def check_company_today(item):
        code, name = item
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(f'\"ASX:{code}\" OR \"{code}.AX\"')}&hl=en-AU&gl=AU&ceid=AU:en"
        req = urllib.request.Request(url, headers=headers)
        found = []
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=4.0) as response:
                xml_data = response.read().decode('utf-8', errors='ignore')
                root = ET.fromstring(xml_data)
                items = root.findall('./channel/item')
                for it in items:
                    raw_title = it.findtext('title') or ""
                    pubDate = it.findtext('pubDate') or ""
                    title_lower = raw_title.lower()
                    
                    # STRICT DATE CHECK: Must match exact current day & month
                    is_exact_today = (today_full_date in pubDate) or (f"{today_day_str} {today_mon_str}" in pubDate)
                    if not is_exact_today:
                        continue
                        
                    # Filter out media commentary
                    if any(ex in title_lower for ex in MEDIA_COMMENTARY_EXCLUSIONS):
                        continue
                        
                    clean_title = re.sub(r'\s*-\s*[^-]+$', '', raw_title).strip()
                    found.append({
                        "code": code,
                        "name": name,
                        "title": clean_title,
                        "link": f"https://www.marketindex.com.au/asx/{code.lower()}/announcements",
                        "date": today_full_date
                    })
        except Exception as e:
            pass
        return found
        
    all_announcements = []
    seen_codes = set()
    
    with ThreadPoolExecutor(max_workers=20) as executor:
        results = executor.map(check_company_today, list(SELECTED_ASX_COMPANIES.items()))
        for res in results:
            for item in res:
                code = item["code"]
                if code not in seen_codes:
                    seen_codes.add(code)
                    all_announcements.append(item)
                    
    print(f"Announcements fetch completed: {len(all_announcements)} companies released official announcements TODAY ({today_full_date}).")
    return all_announcements

def run_scraper():
    print("Scraping latest commodities data from Trading Economics...")
    prices = load_stored_prices()
    
    usd_cny = fetch_usd_cny()
    
    # Scrape Watchlist A (64 ASX companies) stock quotes
    try:
        prices["watchlist"] = fetch_watchlist_prices(SELECTED_ASX_COMPANIES, "Watchlist A")
        volume_surges, volume_drops, price_jump_alerts, volume_growth_alerts = compile_watchlist_alerts(prices["watchlist"])

        prices["volume_surges"] = volume_surges
        prices["volume_drops"] = volume_drops
        prices["volume_alerts"] = volume_surges
        prices["price_jump_alerts"] = price_jump_alerts
        prices["volume_growth_alerts"] = volume_growth_alerts

        print(f"Watchlist A: {len(volume_surges)} volume surges (>=50%), {len(volume_drops)} volume drops (<=-30%).")
        print(f"Watchlist A: {len(price_jump_alerts)} 3-day price jumps (>=13%), {len(volume_growth_alerts)} 3-day sustained volume surges.")
    except Exception as e:
        print(f"Error updating Watchlist A: {e}")

    # Scrape Watchlist B stock quotes and breakout signals
    try:
        prices["watchlist_b"] = fetch_watchlist_prices(WATCHLIST_B_COMPANIES, "Watchlist B")
        _, _, price_jump_alerts_b, volume_growth_alerts_b = compile_watchlist_alerts(prices["watchlist_b"])

        prices["price_jump_alerts_b"] = price_jump_alerts_b
        prices["volume_growth_alerts_b"] = volume_growth_alerts_b

        print(f"Watchlist B: {len(price_jump_alerts_b)} 3-day price jumps (>=13%), {len(volume_growth_alerts_b)} 3-day sustained volume surges.")
    except Exception as e:
        print(f"Error updating Watchlist B: {e}")
        
    try:
        prices["announcements"] = fetch_asx_announcements()
    except Exception as e:
        print(f"Error updating announcements: {e}")
    
    # Clean up any indexes that are no longer in INDEX_TICKERS
    if "indexes" in prices:
        prices["indexes"] = {k: v for k, v in prices["indexes"].items() if k in INDEX_TICKERS}
    else:
        prices["indexes"] = {}

    # Scrape Stock Market Indexes
    print("Fetching stock market indexes from Yahoo Finance...")
    for idx_key, idx_info in INDEX_TICKERS.items():
        res = fetch_index_price(idx_info["ticker"])
        if res:
            if idx_key not in prices["indexes"]:
                prices["indexes"][idx_key] = {}
            prices["indexes"][idx_key].update({
                "name": idx_info["name"],
                "price": res["price"],
                "change": res["change"],
                "pct": res["pct"],
                "flag": idx_info["flag"],
                "updated": res["updated"]
            })
            if idx_key == "dow":
                hist = fetch_index_history(idx_info["ticker"])
                if hist:
                    prices["indexes"][idx_key]["hist"] = hist
            print(f"  {idx_info['name']}: {res['price']} ({res['change']} / {res['pct']}%)")
    
    # Fetch live commodity futures from Yahoo Finance
    print("Fetching commodity futures from Yahoo Finance...")
    for m_id, info in COMMODITY_FUTURES.items():
        res = fetch_index_price(info["ticker"])
        if res and res.get("price") is not None:
            p_val = round(res["price"], 4 if res["price"] < 10 else 2)
            prices[m_id] = p_val
            prices[f"{m_id}_change"] = res.get("change", 0.0)
            prices[f"{m_id}_pct"] = res.get("pct", 0.0)
            print(f"  {info['name']}: {p_val} ({res.get('change', 0.0)} / {res.get('pct', 0.0)}%)")

    # Best-effort attempt to scrape Trading Economics for additional commodity data
    url = "https://tradingeconomics.com/commodities"
    req = urllib.request.Request(url, headers=headers)
    
    try:
        with urllib.request.urlopen(req, context=ctx, timeout=8.0) as response:
            html = response.read().decode('utf-8', errors='ignore')
            
            # Extract name, price, change, and pct change from TE table
            pattern = re.compile(
                r'href="/commodity/([^"]+)"[^>]*>.*?<b>([^<]+)</b>.*?<td id="p" class="datatable-item"[^>]*>\s*([\d,.]+)\s*</td>\s*<td id="nch"[^>]*>.*?([-\d,.]+)\s*</td>\s*<td id="pch"[^>]*>.*?([-\d,.]+)\s*%?\s*</td>',
                re.DOTALL | re.IGNORECASE
            )
            
            matches = pattern.findall(html)
            te_data, te_chg, te_pct = {}, {}, {}
            for path, name, val, chg, pchg in matches:
                c_val = re.sub(r'[^\d.]', '', val.strip())
                c_chg = re.sub(r'[^\d.-]', '', chg.strip())
                c_pct = re.sub(r'[^\d.-]', '', pchg.strip())
                try:
                    p_key = path.lower()
                    te_data[p_key] = float(c_val)
                    te_chg[p_key] = float(c_chg) if c_chg else 0.0
                    te_pct[p_key] = float(c_pct) if c_pct else 0.0
                except ValueError:
                    pass
            
            if not te_data:
                # Fallback simple regex if table structure differs
                pattern_simple = re.compile(
                    r'href="/commodity/([^"]+)"[^>]*>.*?<b>([^<]+)</b>.*?<td id="p" class="datatable-item"[^>]*>\s*([\d,.]+)\s*</td>',
                    re.DOTALL | re.IGNORECASE
                )
                for path, name, val in pattern_simple.findall(html):
                    c_val = re.sub(r'[^\d.]', '', val.strip())
                    try:
                        te_data[path.lower()] = float(c_val)
                    except ValueError:
                        pass
                        
            if te_data:
                metals_keys = [
                    ("gold", "gold"), ("silver", "silver"), ("platinum", "platinum"), ("palladium", "palladium"),
                    ("copper", "copper"), ("nickel", "nickel"), ("zinc", "zinc"), ("lithium", "lithium"),
                    ("uranium", "uranium"), ("cobalt", "cobalt"), ("rareearth", "neodymium"),
                    ("antimony", "antimony"), ("tungsten", "tungsten"), ("vanadium", "vanadium"),
                    ("niobium", "niobium"), ("titanium", "titanium"), ("fluorite", "fluorite")
                ]
                
                for m_id, te_k in metals_keys:
                    if te_k in te_data:
                        # Only update if not already sourced from Yahoo Finance futures
                        if m_id not in COMMODITY_FUTURES:
                            prices[m_id] = te_data[te_k]
                            prices[f"{m_id}_change"] = te_chg.get(te_k, 0.0)
                            prices[f"{m_id}_pct"] = te_pct.get(te_k, 0.0)
                
                if "neodymium" in te_data:
                    prices["rareearth"] = round((te_data["neodymium"] / 945000.0) * 245.0, 1)
                if "titanium" in te_data:
                    prices["titanium"] = te_data["titanium"]
                print(f"Trading Economics update: successfully parsed {len(te_data)} commodities.")
            else:
                print("Trading Economics table unavailable; retained stored/futures commodity prices.")
    except Exception as e:
        print(f"Trading Economics scrape skipped ({e}); retained stored/futures commodity prices.")

    # Ensure all default commodities exist
    for k, v in DEFAULT_PRICES.items():
        if k not in prices or prices[k] is None:
            prices[k] = v

    # Date format: dd MMM yyyy, HH:MM
    prices["_last_updated"] = time.strftime("%d %b %Y, %H:%M")
    print(f"Scrape completed successfully at {prices['_last_updated']}!")
    save_stored_prices(prices)
    return prices

if __name__ == "__main__":
    run_scraper()
