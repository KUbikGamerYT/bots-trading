"""
Bot de PAPER TRADING "Agente IA · 30 acciones con stops" (experimento), valorado en euros.

Solo acciones (nada de criptos), con sus propios 10.000 € simulados.  Lo importante es cuidar las pérdidas.

0. Lista de 30: cada mes la IA (Gemini, lista_30.py) elige, entre unas 100 empresas muy grandes de
   EE. UU. y Europa, las 30 con mejores perspectivas a 1-3 años (crecimiento, márgenes, deuda, precio,
   sector), con un motivo para cada una (lista_30.json).  Si una que tiene sale de la lista, no la vende
   por eso: sigue con sus stops y reglas, pero no la recompra mientras no vuelva a la lista.

1. Filtro sencillo (no gasta IA): de esas 30, solo mira las que van en tendencia alcista
   (precio sobre su media de 50 días y esta sobre la de 200).  Las ordena por lo que han subido en 6 meses.
2. Análisis antes de entrar: cada día de bolsa, antes de abrir, la IA analiza hasta 3 candidatas
   (gráfico, noticias y redes).  Solo con Buy u Overweight se compra; si no, espera.
   (3 análisis ≈ 75 llamadas a Gemini; con los otros bots se queda por debajo de las 500 gratis.)
   La compra se hace en la primera pasada con la bolsa de esa empresa abierta, al precio de ese momento;
   si ha abierto más de un 3 % por encima del precio analizado, no la persigue y la descarta por hoy.
3. Cada empresa con su propio riesgo: todo se mide con el ATR de 14 días de ESA empresa (lo que se mueve
   en un día normal), así lo que es normal para una no saca a otra:
     - Stop inicial a 2,5 ATR (ATR 1,5 %: −3,75 %; ATR 4 %: −10 %).
     - Tamaño: el que haga que, si salta el stop, se pierda ~1 % del capital (0,5 % con Overweight),
       nunca más del 40 % en una empresa (MAX_EMPRESA): solo las muy tranquilas con Buy se acercan a ese tope.  Las tranquilas llevan más dinero y las movidas
       menos.  Hasta 10 a la vez y sin reserva de liquidez: si hay suficientes buenas, lo invierte todo.
4. Asegurar ganancias (solo cuando ya va ganando), también en ATR de cada empresa:
     - al ganar 5 ATR el stop sube a la entrada (+0,5 % para costes): ya no puede perder
       (ATR 2 %: a +10 %; ATR 4 %: a +20 %);
     - al ganar 20 ATR asegura 10 ATR, a 30 asegura 20, y así cada 10 (ATR 2 %: a +40 % asegura +20 %).
5. Lo probado con datos de 2005-2026 (90 empresas europeas, entradas al azar entre las alcistas):
   asegurar muy pronto (stop a +4 % en cuanto gana un 5 %) gana más veces pero pierde dinero (−4 %/año),
   porque el vaivén normal lo saca de las que iban a subir mucho.  Los escalones en ATR dieron más que
   los de % fijo, y el tamaño por riesgo bajó la peor caída de −39 % a −30 % (2015-2026) a cambio de
   ganar algo menos.  (Backtest en la carpeta del proyecto, agente-trading/asegurar_ganancias/.)
6. Salidas: stop (cualquier pasada, cada 15 min con la bolsa europea abierta y cada hora el resto),
   si la empresa cierra por debajo de su media de 200 días (tendencia rota) o si la IA, al repasarla,
   da Underweight o Sell.  Los stops se simulan como una orden stop real en el bróker: si el precio del
   día toca el stop se vende al stop, y si abre por debajo (hueco) se vende al precio de apertura, peor.
7. Reentradas: después de vender, la empresa puede volver a comprarse si vuelve a pasar el filtro y un
   análisis nuevo de la IA (posterior a la venta) da Buy u Overweight.
8. Frenos extra:
     - Si la bolsa de su zona (S&P 500 para EE. UU., Euro Stoxx 50 para Europa) está bajo su media de 200
       días, no compra empresas de esa zona (las que tiene siguen con sus stops).  Probado 2005-2026 con
       las europeas: +9,6 %/año y peor caída −36 %, frente a +8,3 % y −41 % sin freno.  Vender todo al
       saltar el freno salió peor (+7,5 %).
     - No compra si la empresa presenta resultados en los próximos 7 días (riesgo de hueco que se salta el stop).
     - Como mucho 3 empresas del mismo sector a la vez.
     - Apunta en cada operación por qué compró (resumen de la IA) para revisar luego qué razones aciertan.
9. Si no quedan huecos, la IA usa su turno para repasar la que lleva más días sin analizar.
Coste simulado 0,2 % por lado.  Cambio dólar/euro del día.
SIN BACKTEST de la IA posible (recuerda el pasado): solo vale lo que haga de hoy en adelante.
META (la puso Gabriel): ganar a un fondo indexado.  El bot apunta cada día lo que valdrían los mismos
10.000 € metidos el primer día en el fondo iShares Core MSCI World (IWDA, en euros, dividendos incluidos)
y en las ~100 empresas del universo a partes iguales (capital_ia_30.csv, comparar_con en el estado).
Criterio de éxito, fijado antes de empezar: tras 6 meses, más rentabilidad que el fondo, con una peor
caída no mayor que la del fondo y nunca de más del 30 % (3.000 €).  Si no lo cumple, no pasa a dinero real.
Ojo: en la prueba 2005-2026 las reglas sin IA (entradas al azar) quedaron por debajo del fondo en
2015-2026 (+8 % frente a +12 % al año, caídas parecidas, −30 %/−33 %); en 2005-2026 ganaron lo mismo
(+9 % frente a +10 %) con mucha menos caída (−30 % frente a −53 %).  La IA tiene que compensar esa diferencia.

Archivos: estado_bot_ia_30.json, operaciones_ia_30.csv, capital_ia_30.csv, decisiones_ia_30.csv
Uso:  python paper_bot_ia_30.py             (vigilar stops, hacer compras pendientes y valorar)
      python paper_bot_ia_30.py --decidir   (además, la decisión diaria con la IA; --forzar para repetir)
"""
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import pandas as pd
import paper_bot_ia as ia

HERE = ia.HERE
STATE = os.path.join(HERE, "estado_bot_ia_30.json")
TRADES = os.path.join(HERE, "operaciones_ia_30.csv")
EQUITY = os.path.join(HERE, "capital_ia_30.csv")
DECISIONES = os.path.join(HERE, "decisiones_ia_30.csv")
CAPITAL = 10000.0
COST = 0.002
MAX_POS = 10                # hasta 10 a la vez: con buenas oportunidades puede invertirlo todo
RIESGO = {"Buy": 0.006, "Overweight": 0.003}  # parte del capital que se pierde si salta el stop inicial
# (0,6 %: en la prueba 2005-2026 la peor caída se quedó en ~30 %, el límite que pidió Gabriel; con 1 % fue 36 %)
MAX_EMPRESA = 0.40          # tope por empresa (lo eligió Gabriel: hasta el 40 % en una sola)
STOP_ATR = 2.5              # stop inicial, en ATR (movimiento normal de un día de ESA empresa)
SIN_PERDER_ATR = 5          # al ganar 5 ATR el stop sube a la entrada (ATR 2 % -> a +10 %)
MARGEN_SIN_PERDER = 0.005   # (+0,5 % para cubrir costes)
ESCALON_ATR = 10            # al ganar 20 ATR asegura 10 ATR, a 30 asegura 20... (ATR 2 %: +40 % -> +20 %)
ANALISIS_DIA = 3            # análisis de la IA como máximo por día (cuota gratis de Gemini)
REPASO_DIAS = 7             # no repite el análisis de una empresa antes de 7 días
NO_PERSEGUIR = 0.03         # no compra si abrió más de un 3 % por encima del precio analizado
MAX_SECTOR = 3              # como mucho 3 empresas del mismo sector a la vez (suelen caer juntas)
DIAS_RESULTADOS = 7         # no compra si la empresa presenta resultados en los próximos 7 días
INDICE = {"EE. UU.": "SPY", "Europa": "^STOXX50E"}   # freno: si su bolsa está bajo la media de 200, no compra

import lista_30
LISTA = os.path.join(HERE, "lista_30.json")
# Lista fija de reserva (la primera, elegida a mano) por si aún no existe lista_30.json
RESERVA = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "JPM", "V", "JNJ", "UNH", "LLY", "XOM", "PG", "KO",
           "COST", "WMT", "HD", "CAT", "ASML.AS", "SAP.DE", "MC.PA", "SIE.DE", "ALV.DE", "TTE.PA", "SAN.PA",
           "OR.PA", "AIR.PA", "IBE.MC", "ITX.MC", "BBVA.MC"]
EMPRESAS = dict(lista_30.UNIVERSO)


def lista():
    """Las 30 que eligió la IA (lista_30.py, se renueva cada mes) y el sector de cada una."""
    if os.path.exists(LISTA):
        with open(LISTA, encoding="utf-8") as f:
            el = [e for e in json.load(f)["elegidas"] if e["ticker"] in EMPRESAS]
        return [e["ticker"] for e in el], {e["ticker"]: e.get("sector") or e["ticker"] for e in el}
    return RESERVA, {}


TICKERS, SECTOR = lista()
EUROPA = {s for s in EMPRESAS if "." in s}

ia.NOMBRE.update(EMPRESAS)
ia.TIPO.update({s: "stock" for s in EMPRESAS})
ia.TICKERS = list(EMPRESAS)
ia.RESUMEN = ("Último análisis del equipo de IAs por empresa. Cada día de bolsa analiza hasta 3 candidatas "
              "en tendencia alcista (o repasa una que ya tiene); solo compra con Buy u Overweight.")
if os.path.exists(LISTA):
    with open(LISTA, encoding="utf-8") as _f:
        _l = json.load(_f)
    ia.RESUMEN += (f" Lista de {len(_l['elegidas'])} empresas elegida por la IA el {_l['fecha'][:10]}: "
                   + ", ".join(e["empresa"] for e in _l["elegidas"]) + ".")


def datos(tickers):
    """Velas diarias de 1 año (precios reales, sin ajustar, como los ve el bróker) y el cambio EUR/USD."""
    import yfinance as yf
    d = yf.download(list(tickers) + ["EURUSD=X"] + list(INDICE.values()), period="1y", interval="1d", auto_adjust=False,
                    progress=False, threads=False)
    hoy = datetime.now(ia.MADRID).date()
    fx = float(d["Close"]["EURUSD=X"].dropna().iloc[-1])
    out, mercado = {}, {}
    for reg, ix in INDICE.items():           # freno: ¿la bolsa de esa zona está sobre su media de 200 días?
        try:
            c = d["Close"][ix].dropna()
            c = c[c.index.date < hoy]
            mercado[reg] = bool(c.iloc[-1] > c.tail(200).mean())
        except Exception:
            mercado[reg] = True
    for s in tickers:
        try:
            o, h, l, c = (d[k][s] for k in ("Open", "High", "Low", "Close"))
        except KeyError:
            continue
        ok = c.notna()
        o, h, l, c = o[ok], h[ok], l[ok], c[ok]
        if len(c) < 210:
            continue
        sesion = c.index[-1].date() == hoy
        cer = c[c.index.date < hoy]           # solo cierres ya terminados para el filtro y el ATR
        hc, lc = h[h.index.date < hoy], l[l.index.date < hoy]
        tr = pd.concat([hc - lc, (hc - cer.shift()).abs(), (lc - cer.shift()).abs()], axis=1).max(axis=1)
        out[s] = dict(px=float(c.iloc[-1]), sesion=sesion, dia=str(c.index[-1].date()),
                      o=float(o.iloc[-1]), h=float(h.iloc[-1]), l=float(l.iloc[-1]),
                      cierre=float(cer.iloc[-1]), fecha_cierre=str(cer.index[-1].date()),
                      atr=float(tr.tail(14).mean() / cer.iloc[-1]),
                      sma50=float(cer.tail(50).mean()), sma200=float(cer.tail(200).mean()),
                      mom6=float(cer.iloc[-1] / cer.iloc[-127] - 1),
                      fx=1.0 if s in EUROPA else 1.0 / fx)   # multiplica el precio local para pasarlo a €
    return out, mercado


def region(s):
    return "Europa" if s in EUROPA else "EE. UU."


def presenta_resultados(s):
    """Fecha de la próxima presentación de resultados si cae en los próximos DIAS_RESULTADOS días (si no, None)."""
    try:
        import yfinance as yf
        cal = yf.Ticker(s).calendar or {}
        fechas = cal.get("Earnings Date") or []
        hoy = datetime.now(ia.MADRID).date()
        for f in fechas:
            f = getattr(f, "date", lambda: f)()
            if 0 <= (f - hoy).days <= DIAS_RESULTADOS:
                return str(f)
    except Exception:
        pass
    return None


def alcista(m):
    return m["cierre"] > m["sma50"] > m["sma200"]


def load_state():
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return dict(cash=CAPITAL, pos={}, pendientes={}, analizado={}, positions={}, last_bar=None,
                start=datetime.now(timezone.utc).isoformat(), referencia=None)


def ahora():
    return datetime.now(ia.MADRID).strftime("%Y-%m-%d %H:%M")


def equity(st, M):
    tot = st["cash"]
    for s, p in st["pos"].items():
        m = M.get(s)
        tot += p["units"] * (m["px"] * m["fx"] if m else p["valor_eur"] / p["units"])
    return tot


def vender(st, s, precio, motivo, m, log):
    p = st["pos"].pop(s)
    fill = precio * (1 - COST)
    eur = p["units"] * fill * m["fx"]
    st["cash"] += eur
    pnl = eur - p["coste_eur"]
    st.setdefault("vendidas", {})[s] = ahora()
    ia.append_csv(TRADES, dict(simbolo=s, entrada=p["time"], salida=ahora(), precio_entrada=round(p["entry"], 4),
                               precio_salida=round(fill, 4), beneficio=round(pnl, 2),
                               resultado_pct=round((fill / p["entry"] - 1) * 100, 2), motivo=motivo,
                               nota_ia=p.get("nota", ""), por_que_compro=p.get("motivo_ia", "")[:500]))
    log(f"  VENTA  {EMPRESAS[s]:<18} a {fill:.2f} ({motivo})  resultado {pnl:+.2f} € ({(fill / p['entry'] - 1) * 100:+.1f} %)")


def nuevo_stop(p, m):
    """Stop que asegura ganancias según lo máximo que ha llegado a ganar la posición."""
    a = p["atr"]                                   # ATR de la empresa al comprar
    g = (p["max"] / p["entry"] - 1) / a            # lo máximo que ha ganado, en ATR
    st = p["stop"]
    if g >= SIN_PERDER_ATR:
        st = max(st, p["entry"] * (1 + MARGEN_SIN_PERDER))
    if g >= 2 * ESCALON_ATR:
        st = max(st, p["entry"] * (1 + (math.floor(g / ESCALON_ATR + 1e-9) - 1) * ESCALON_ATR * a))
    return st


def vigilar(st, M, log=print):
    """Stops como orden real del bróker y subida del stop cuando va ganando (no gasta IA)."""
    hoy = str(datetime.now(ia.MADRID).date())
    for s in list(st["pos"]):
        p, m = st["pos"][s], M.get(s)
        if not m or not m["sesion"]:
            continue
        # Hoy entera solo si compró antes de hoy y el stop no ha cambiado hoy (si no, el mínimo del día
        # pudo ser antes de comprar o de subir el stop): entonces solo cuenta el precio actual.
        dia_entero = p["time"][:10] < hoy and p.get("stop_dia") != hoy
        bajo, alto = (m["l"], m["h"]) if dia_entero else (m["px"], m["px"])
        if bajo <= p["stop"]:
            fill = min(m["o"], p["stop"]) if dia_entero else min(m["px"], p["stop"])
            g = p["stop"] / p["entry"] - 1
            motivo = ("stop: asegura ganancia" if g > 0.05 else "stop: sin pérdida" if g >= 0
                      else f"stop {STOP_ATR:g} ATR")
            vender(st, s, fill, motivo, m, log)
            continue
        p["max"] = max(p["max"], alto)
        ns = round(nuevo_stop(p, m), 4)
        if ns > p["stop"]:
            log(f"  SUBE STOP {EMPRESAS[s]:<14} de {p['stop']:.2f} a {ns:.2f} (llegó a {(p['max'] / p['entry'] - 1) * 100:+.1f} %)")
            p["stop"], p["stop_dia"] = ns, hoy
        p["valor_eur"] = p["units"] * m["px"] * m["fx"]


def ejecutar_pendientes(st, M, log=print):
    """Compras y ventas que decidió la IA, en cuanto abre la bolsa de cada empresa."""
    hoy = str(datetime.now(ia.MADRID).date())
    for s, q in list(st["pendientes"].items()):
        m = M.get(s)
        if q["tipo"] == "compra" and q["dia"] < hoy:
            log(f"  {EMPRESAS[s]}: la orden de {q['tipo']} del {q['dia']} no se pudo ejecutar; se descarta.")
            st["pendientes"].pop(s)
            continue
        if not m or not m["sesion"]:
            continue
        st["pendientes"].pop(s)
        if q["tipo"] == "venta":
            if s in st["pos"]:
                vender(st, s, m["px"], q["motivo"], m, log)
            continue
        if s in st["pos"] or len(st["pos"]) >= MAX_POS:
            continue
        if m["px"] > q["precio"] * (1 + NO_PERSEGUIR):
            log(f"  {EMPRESAS[s]}: ha abierto un {(m['px'] / q['precio'] - 1) * 100:.1f} % por encima del análisis; no la persigue.")
            continue
        stop = m["px"] * (1 - STOP_ATR * m["atr"])
        eq = equity(st, M)
        # tamaño según lo que se mueve la empresa: si salta el stop, pierde ~1 % del capital (0,5 % con Overweight)
        gasto = min(RIESGO[q["nota"]] * eq / (STOP_ATR * m["atr"] + 2 * COST + 0.003), MAX_EMPRESA * eq, st["cash"])
        if gasto < 1:
            log(f"  {EMPRESAS[s]}: sin liquidez para comprar.")
            continue
        fill = m["px"] * (1 + COST)
        u = gasto / (fill * m["fx"])
        st["cash"] -= gasto
        st["pos"][s] = dict(units=u, entry=fill, stop=round(stop, 4), max=fill, atr=round(m["atr"], 5), nota=q["nota"],
                            motivo_ia=q.get("motivo_ia", ""),
                            time=ahora(), coste_eur=gasto, valor_eur=gasto, stop_dia=hoy)
        log(f"  COMPRA {EMPRESAS[s]:<18} a {fill:.2f} por {gasto:.2f} € ({q['nota']}, se mueve ±{m['atr'] * 100:.1f} % al día); "
            f"stop {stop:.2f} ({-STOP_ATR * m['atr'] * 100:.1f} %), a +{SIN_PERDER_ATR * m['atr'] * 100:.0f} % el stop sube a la entrada")


VETO = """Eres un analista de riesgos escéptico. Un equipo de analistas recomienda COMPRAR {empresa} ({ticker}) con nota {nota}.
Tu único trabajo es buscar motivos serios para NO comprar ahora: problemas graves de la empresa (investigaciones,
fraude, pérdida de un cliente o producto clave, deuda peligrosa), noticias muy negativas recientes, una subida
exagerada sin respaldo, o que el análisis se contradiga.  No vetes por riesgos normales de cualquier acción.
Datos: precio {px:.2f}, se mueve ±{atr:.1f} % al día, {mom:+.0f} % en 6 meses, sector {sector}.
Análisis del equipo:
{texto}

Responde SOLO con JSON: {{"vetar": true o false, "motivo": "una frase en español"}}"""


def segunda_opinion(s, nota, texto, m):
    """Otra consulta a la IA cuyo único trabajo es buscar motivos para NO comprar. Devuelve el motivo o None."""
    try:
        _, r = lista_30.gemini(VETO.format(empresa=EMPRESAS[s], ticker=s, nota=nota, px=m["cierre"], atr=m["atr"] * 100,
                                           mom=m["mom6"] * 100, sector=SECTOR.get(s, "?"), texto=texto[:6000]))
        return str(r.get("motivo") or "sin motivo")[:400] if r.get("vetar") else None
    except Exception as e:
        return f"No se pudo hacer la segunda opinión ({type(e).__name__}); por prudencia no compra hoy."


def preguntar(s, fecha, log):
    for intento in (1, 2):
        try:
            return ia.preguntar_ia(s, fecha)
        except Exception as e:
            err = f"{type(e).__name__}: {e}"[:300]
            if intento == 1:
                log(f"  {EMPRESAS[s]}: fallo de la IA, reintento en 2 min: {err[:120]}")
                time.sleep(120)
    return "ERROR", err


def decidir(st, M, mercado, forzar=False, log=print):
    hoy = str(datetime.now(ia.MADRID).date())
    if datetime.now(ia.MADRID).weekday() >= 5:
        print("Fin de semana: la IA no decide.")
        return
    if st.get("decidido_dia") == hoy and not forzar:
        print("La IA ya decidió hoy. Nada que hacer.")
        return
    # 1. Tendencia rota en las que tiene: venta al abrir (no gasta IA)
    for s, p in st["pos"].items():
        m = M.get(s)
        if m and m["cierre"] < m["sma200"] and s not in st["pendientes"]:
            st["pendientes"][s] = dict(tipo="venta", dia=hoy, motivo="tendencia rota (bajo su media de 200 días)")
            log(f"  {EMPRESAS[s]} cerró bajo su media de 200 días: se venderá al abrir.")
    # 2. Candidatas: en tendencia alcista, sin analizar en 7 días (o vendidas después de su último análisis)
    huecos = MAX_POS - len(st["pos"]) - sum(1 for q in st["pendientes"].values() if q["tipo"] == "compra")
    an = st.setdefault("analizado", {})

    def libre(s):
        ult = an.get(s, {}).get("dia", "")
        if not ult:
            return True
        dias = (pd.Timestamp(hoy) - pd.Timestamp(ult)).days
        return dias >= REPASO_DIAS or st.get("vendidas", {}).get(s, "")[:10] > ult
    cand = sorted([s for s, m in M.items() if s in TICKERS and s not in st["pos"] and s not in st["pendientes"] and alcista(m) and libre(s)],
                  key=lambda s: -M[s]["mom6"])
    for reg, ok in mercado.items():
        if not ok:
            log(f"  FRENO: la bolsa de {reg} está bajo su media de 200 días: no compra empresas de allí hasta que se recupere.")
    sectores = [SECTOR.get(x, x) for x in list(st["pos"]) + [x for x, q in st["pendientes"].items() if q["tipo"] == "compra"]]
    tareas = []
    for s in cand:
        if len(tareas) >= min(ANALISIS_DIA, max(0, huecos)):
            break
        if not mercado.get(region(s), True):
            continue
        sec = SECTOR.get(s, s)
        if sectores.count(sec) >= MAX_SECTOR:
            log(f"  {EMPRESAS[s]}: ya tiene {MAX_SECTOR} de {sec}; no la analiza para no repetir la misma apuesta.")
            continue
        fr = presenta_resultados(s)
        if fr:
            log(f"  {EMPRESAS[s]}: presenta resultados el {fr}; no compra justo antes (puede abrir con un hueco y saltarse el stop).")
            continue
        tareas.append(("entrada", s))
        sectores.append(sec)
    # 3. Si sobra turno, repasa la posición que lleva más tiempo sin analizar
    if len(tareas) < ANALISIS_DIA:
        rep = sorted((an.get(s, {}).get("dia", ""), s) for s in st["pos"] if s not in st["pendientes"])
        tareas += [("repaso", s) for d, s in rep[:ANALISIS_DIA - len(tareas)]
                   if not d or (pd.Timestamp(hoy) - pd.Timestamp(d)).days >= REPASO_DIAS]
    print(f"En tendencia alcista: {sum(alcista(m) for m in M.values())} de {len(M)} empresas. Huecos libres: {max(0, huecos)}.")
    if not tareas:
        print("Nada que analizar hoy.")
    fallos = 0
    for i, (tipo, s) in enumerate(tareas):
        m = M[s]
        if i:
            time.sleep(60)   # respiro para el límite por minuto de Gemini
        log(f"  Analiza {EMPRESAS[s]} ({'posible entrada' if tipo == 'entrada' else 'repaso de una que tiene'}), "
            f"cierre del {m['fecha_cierre']}, 6 meses {m['mom6'] * 100:+.0f} %")
        nota, texto = preguntar(s, m["fecha_cierre"], log)
        log(f"  {EMPRESAS[s]:<18} nota de la IA: {nota}")
        if texto:
            log(f"           {' '.join(texto.split())[:250]}")
        ia.append_csv(DECISIONES, dict(fecha=m["fecha_cierre"], simbolo=s, tipo=tipo, nota=nota,
                                       resumen=" ".join(texto.split())[:400]))
        st["positions"] = st["pos"]          # guardar_analisis marca "cartera" si la tiene
        ia.guardar_analisis(st, s, nota, texto, m["fecha_cierre"])
        if nota in ("ERROR", "REVIEW"):
            fallos += 1
            continue
        an[s] = dict(dia=hoy, nota=nota)
        if tipo == "entrada" and nota in RIESGO:
            veto = segunda_opinion(s, nota, texto, m)
            ia.append_csv(DECISIONES, dict(fecha=m["fecha_cierre"], simbolo=s, tipo="segunda opinión",
                                           nota="VETO" if veto else "OK", resumen=(veto or "")[:400]))
            if veto:
                log(f"  -> NO compra {EMPRESAS[s]}: la segunda opinión encontró un motivo serio: {veto[:250]}")
                if veto.startswith("No se pudo"):
                    an.pop(s, None)          # se volverá a intentar otro día
                continue
            log(f"  Segunda opinión: sin motivos serios para no comprar {EMPRESAS[s]}.")
            st["pendientes"][s] = dict(tipo="compra", nota=nota, dia=hoy, precio=m["cierre"],
                                       motivo_ia=" ".join(texto.split())[:500])
            log(f"  -> comprará {EMPRESAS[s]} al abrir su bolsa (arriesgando el {RIESGO[nota] * 100:g} % del capital).")
        elif tipo == "repaso" and nota in ia.VENDER:
            st["pendientes"][s] = dict(tipo="venta", dia=hoy, motivo=f"IA: {nota}")
            log(f"  -> venderá {EMPRESAS[s]} al abrir su bolsa.")
    if fallos:
        log(f"  {fallos} análisis fallaron: se reintentarán en la pasada de la tarde.")
    else:
        st["decidido_dia"] = hoy
    st["ultima_decision"] = datetime.now(timezone.utc).isoformat(timespec="seconds")


def posiciones(st, M):
    """Para el panel: en euros (entrada, stop y precio) para que se puedan comparar."""
    out = {}
    for s, p in st["pos"].items():
        fx = M[s]["fx"] if s in M else 1.0
        out[EMPRESAS[s]] = dict(units=p["units"], entry=p["entry"] * fx, stop=p["stop"] * fx, time=p["time"])
    return out


FONDO = "IWDA.AS"   # iShares Core MSCI World (acumulación, en euros): ~1.400 empresas de países ricos, dividendos dentro


def referencia(st):
    """Lo que hay que superar, empezando el primer día con el mismo capital y sin tocar nada después:
      - fondo: el fondo indexado MSCI World (la meta que puso Gabriel: ganar a un fondo);
      - las 100: comprar a partes iguales las ~100 empresas del universo (¿aporta algo elegir con IA?).
    Se calcula una vez al día."""
    import yfinance as yf
    d = yf.download(list(EMPRESAS) + ["EURUSD=X", FONDO], period="5d", interval="1d", auto_adjust=False,
                    progress=False, threads=False)["Close"].ffill().iloc[-1]
    px = {s: float(d[s]) / (1.0 if s in EUROPA else float(d["EURUSD=X"])) for s in EMPRESAS
          if s in d and d[s] == d[s]}
    if not st.get("referencia"):
        st["referencia"] = {s: CAPITAL / len(px) / p for s, p in px.items()}
    if not st.get("referencia_fondo"):
        st["referencia_fondo"] = CAPITAL / float(d[FONDO])
    return dict(fondo_mundial=round(st["referencia_fondo"] * float(d[FONDO]), 2),
                comprar_las_100=round(sum(u * px.get(s, 0) for s, u in st["referencia"].items()), 2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--decidir", action="store_true")
    ap.add_argument("--forzar", action="store_true")
    a = ap.parse_args()
    st = load_state()
    try:
        M, mercado = datos(dict.fromkeys(TICKERS + list(st["pos"])))
    except Exception as e:
        sys.exit(f"Error al descargar precios: {e}")

    vigilar(st, M)
    if a.decidir:
        if not os.environ.get("GOOGLE_API_KEY"):
            print("Falta la clave GOOGLE_API_KEY (secret de GitHub). No se consulta a la IA.")
        else:
            decidir(st, M, mercado, a.forzar)
    ejecutar_pendientes(st, M)

    hoy = str(datetime.now(ia.MADRID).date())
    eq = equity(st, M)
    if st.get("last_bar") != hoy:
        try:
            st["comparar_con"] = dict(referencia(st), fecha=hoy)
        except Exception as e:
            print(f"No se pudo calcular la referencia: {e}")
        cc = st.get("comparar_con", {})
        ia.append_csv(EQUITY, dict(fecha=hoy, capital=round(eq, 2), liquidez=round(st["cash"], 2),
                                   posiciones=len(st["pos"]), fondo_mundial=cc.get("fondo_mundial"),
                                   comprar_las_100=cc.get("comprar_las_100")))
        st["last_bar"] = hoy
    ref = st.get("comparar_con", {}).get("fondo_mundial")
    st["positions"] = posiciones(st, M)
    st["prices"] = {EMPRESAS[s]: M[s]["px"] * M[s]["fx"] for s in st["pos"] if s in M}
    st["actualizado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(STATE, "w") as f:
        json.dump(st, f, indent=2, default=str)
    print(f"Capital simulado (agente IA 30 acciones): {eq:.2f} €  | fondo MSCI World con el mismo dinero: {ref} €")
    for s, p in st["pos"].items():
        if s not in TICKERS:
            print(f"  ({EMPRESAS[s]} ya no está en la lista de la IA: se queda con sus stops, sin recompras)")
        m = M.get(s)
        if m:
            print(f"  {EMPRESAS[s]:<18} {(m['px'] / p['entry'] - 1) * 100:+.1f} %  stop {p['stop']:.2f} "
                  f"({(p['stop'] / p['entry'] - 1) * 100:+.1f} % desde la entrada)")


if __name__ == "__main__":
    main()
