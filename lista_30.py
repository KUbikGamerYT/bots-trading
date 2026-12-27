"""
Elige con IA las 30 empresas que vigila el bot "Agente IA · 30 acciones" (paper_bot_ia_30.py).

Cada mes (y cuando se lanza a mano):
  1. Parte de unas 100 empresas muy grandes de EE. UU. y Europa (UNIVERSO, abajo).
  2. Descarga de Yahoo sus datos básicos: sector, tamaño, crecimiento de ventas y beneficios, márgenes,
     rentabilidad (ROE), deuda, PER actual y esperado, subida en 12 meses y si está sobre su media de 200 días.
  3. Le pasa la tabla entera a Gemini (una sola consulta, casi no gasta cuota) y le pide que elija las 30
     con mejores perspectivas para los próximos 1-3 años, con un motivo corto para cada una,
     sin más de 6 del mismo sector.
  4. Guarda el resultado en lista_30.json (las 30 + motivos + fecha).  El bot solo busca entradas
     entre esas 30.  Si una que ya tiene en cartera sale de la lista, no la vende por eso: sigue con
     sus stops y sus reglas de venta, pero no vuelve a comprarla mientras no vuelva a la lista.
OJO: esta elección no se puede comprobar con datos pasados (la IA ya sabe qué empresas subieron),
así que el bot se compara con comprar las ~100 del universo a partes iguales y no tocar nada.

Uso:  python lista_30.py            (elige y guarda lista_30.json; necesita GOOGLE_API_KEY)
      python lista_30.py --datos    (solo descarga y enseña la tabla, sin IA)
"""
import argparse, json, os, sys, time, urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SALIDA = os.path.join(HERE, "lista_30.json")
N = 30
MAX_SECTOR = 6
MODELOS = [m for m in os.environ.get("IA_MODELO_LISTA", "gemini-3.8-flash,gemini-3.5-flash,gemini-3.5-flash-lite").split(",") if m]

UNIVERSO = {
    # EE. UU. (dólares)
    "AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "AMZN": "Amazon", "GOOGL": "Google", "META": "Meta",
    "AVGO": "Broadcom", "TSLA": "Tesla", "BRK-B": "Berkshire Hathaway", "JPM": "JPMorgan", "V": "Visa",
    "MA": "Mastercard", "LLY": "Eli Lilly", "UNH": "UnitedHealth", "JNJ": "Johnson & Johnson", "XOM": "ExxonMobil",
    "CVX": "Chevron", "PG": "Procter & Gamble", "KO": "Coca-Cola", "PEP": "PepsiCo", "COST": "Costco",
    "WMT": "Walmart", "HD": "Home Depot", "MCD": "McDonald's", "NKE": "Nike", "DIS": "Disney", "NFLX": "Netflix",
    "ORCL": "Oracle", "CRM": "Salesforce", "ADBE": "Adobe", "AMD": "AMD", "INTC": "Intel", "CSCO": "Cisco",
    "IBM": "IBM", "QCOM": "Qualcomm", "TXN": "Texas Instruments", "NOW": "ServiceNow", "INTU": "Intuit",
    "AMAT": "Applied Materials", "MU": "Micron", "PLTR": "Palantir", "UBER": "Uber", "BAC": "Bank of America",
    "WFC": "Wells Fargo", "GS": "Goldman Sachs", "MS": "Morgan Stanley", "AXP": "American Express",
    "BLK": "BlackRock", "ABBV": "AbbVie", "MRK": "Merck", "PFE": "Pfizer", "TMO": "Thermo Fisher",
    "ABT": "Abbott", "ISRG": "Intuitive Surgical", "AMGN": "Amgen", "CAT": "Caterpillar", "DE": "Deere",
    "GE": "GE Aerospace", "HON": "Honeywell", "RTX": "RTX", "LMT": "Lockheed Martin", "UNP": "Union Pacific",
    "LIN": "Linde", "NEE": "NextEra Energy",
    # Europa (euros)
    "ASML.AS": "ASML", "SAP.DE": "SAP", "MC.PA": "LVMH", "RMS.PA": "Hermès", "OR.PA": "L'Oréal",
    "SIE.DE": "Siemens", "ALV.DE": "Allianz", "MUV2.DE": "Munich Re", "DTE.DE": "Deutsche Telekom",
    "TTE.PA": "TotalEnergies", "SAN.PA": "Sanofi", "AIR.PA": "Airbus", "SAF.PA": "Safran", "SU.PA": "Schneider Electric",
    "AI.PA": "Air Liquide", "BNP.PA": "BNP Paribas", "CS.PA": "AXA", "EL.PA": "EssilorLuxottica", "DG.PA": "Vinci",
    "IBE.MC": "Iberdrola", "ITX.MC": "Inditex", "BBVA.MC": "BBVA", "SAN.MC": "Santander", "RACE.MI": "Ferrari",
    "ISP.MI": "Intesa Sanpaolo", "UCG.MI": "UniCredit", "ENEL.MI": "Enel", "ADYEN.AS": "Adyen", "PRX.AS": "Prosus",
    "INGA.AS": "ING", "IFX.DE": "Infineon", "BMW.DE": "BMW", "MBG.DE": "Mercedes-Benz", "BAS.DE": "BASF",
    "ABI.BR": "AB InBev", "RHM.DE": "Rheinmetall",
}
CAMPOS = [("sector", "sector"), ("marketCap", "tamano_mil_millones"), ("revenueGrowth", "crec_ventas"),
          ("earningsGrowth", "crec_beneficio"), ("profitMargins", "margen"), ("returnOnEquity", "roe"),
          ("debtToEquity", "deuda_sobre_fondos"), ("trailingPE", "per"), ("forwardPE", "per_esperado")]


def datos():
    import yfinance as yf
    precios = yf.download(list(UNIVERSO), period="1y", interval="1d", auto_adjust=True, progress=False,
                          threads=False)["Close"]
    filas = []
    for s, nombre in UNIVERSO.items():
        try:
            info = yf.Ticker(s).info
        except Exception as e:
            print(f"  {s}: sin datos ({type(e).__name__})")
            info = {}
        f = dict(ticker=s, empresa=nombre, region="Europa" if "." in s else "EE. UU.")
        for k, n in CAMPOS:
            v = info.get(k)
            if isinstance(v, (int, float)):
                v = round(v / 1e9) if k == "marketCap" else round(v, 3)
            f[n] = v
        c = precios[s].dropna() if s in precios else None
        if c is not None and len(c) > 200:
            f["subida_12m"] = round(float(c.iloc[-1] / c.iloc[0] - 1), 3)
            f["sobre_media_200"] = bool(c.iloc[-1] > c.tail(200).mean())
        filas.append(f)
        time.sleep(0.3)
    return filas


def gemini(prompt):
    clave = os.environ["GOOGLE_API_KEY"]
    cuerpo = json.dumps(dict(contents=[dict(parts=[dict(text=prompt)])],
                             generationConfig=dict(responseMimeType="application/json", temperature=0.2))).encode()
    ultimo = None
    for m in MODELOS:
        for intento in (1, 2):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={clave}"
            try:
                req = urllib.request.Request(url, cuerpo, {"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=300) as r:
                    res = json.load(r)
                texto = res["candidates"][0]["content"]["parts"][0]["text"]
                return m, json.loads(texto)
            except Exception as e:
                ultimo = f"{m}: {type(e).__name__} {str(e)[:150]}"
                print(f"  fallo con {ultimo}")
                if getattr(e, "code", 0) == 404:
                    break               # ese modelo no existe: prueba el siguiente
                time.sleep(30)
    raise RuntimeError(f"Gemini no respondió ({ultimo})")


PROMPT = """Eres un analista de inversiones a largo plazo. Abajo tienes datos (JSON) de {n_univ} empresas muy grandes
de EE. UU. y Europa. Fecha: {fecha}.

Elige las {n} que creas que serán MEJOR INVERSIÓN en los próximos 1 a 3 años: negocio con ventaja duradera,
crecimiento de ventas y beneficios, buena rentabilidad, deuda controlable, precio razonable para lo que crece y
viento a favor en su sector. Usa también lo que sepas de cada empresa (productos, competencia, riesgos).
Reglas: como mucho {max_sector} empresas del mismo sector; evita empresas con problemas graves conocidos;
no elijas solo por lo que han subido.

Responde SOLO con JSON con esta forma:
{{"elegidas": [{{"ticker": "...", "motivo": "una frase en español, máx. 25 palabras"}}, ...],
  "resumen": "dos frases en español sobre el criterio general"}}
Los tickers deben ser exactamente los de la tabla.

Datos:
{tabla}"""


def elegir(filas):
    m, r = gemini(PROMPT.format(n_univ=len(filas), n=N, max_sector=MAX_SECTOR, fecha=datetime.now().date(),
                                tabla=json.dumps(filas, ensure_ascii=False)))
    sector = {f["ticker"]: f.get("sector") or "?" for f in filas}
    elegidas, por_sector = [], {}
    for e in r.get("elegidas", []):
        s = str(e.get("ticker", "")).strip()
        if s not in UNIVERSO or any(x["ticker"] == s for x in elegidas):
            continue
        if por_sector.get(sector[s], 0) >= MAX_SECTOR:
            continue
        por_sector[sector[s]] = por_sector.get(sector[s], 0) + 1
        elegidas.append(dict(ticker=s, empresa=UNIVERSO[s], sector=sector[s], motivo=str(e.get("motivo", ""))[:300]))
    if len(elegidas) < 20:
        raise RuntimeError(f"La IA solo devolvió {len(elegidas)} empresas válidas; se mantiene la lista anterior.")
    return dict(fecha=datetime.now(timezone.utc).isoformat(timespec="seconds"), modelo=m,
                resumen=str(r.get("resumen", ""))[:600], elegidas=elegidas[:N],
                universo=list(UNIVERSO))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datos", action="store_true")
    a = ap.parse_args()
    filas = datos()
    if a.datos:
        for f in filas:
            print(f)
        return
    if not os.environ.get("GOOGLE_API_KEY"):
        sys.exit("Falta GOOGLE_API_KEY.")
    lista = elegir(filas)
    with open(SALIDA, "w", encoding="utf-8") as f:
        json.dump(lista, f, indent=2, ensure_ascii=False)
    print(f"Lista nueva ({lista['modelo']}): {len(lista['elegidas'])} empresas. {lista['resumen']}")
    for e in lista["elegidas"]:
        print(f"  {e['empresa']:<22} {e['sector']:<24} {e['motivo']}")


if __name__ == "__main__":
    main()
