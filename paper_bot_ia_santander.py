"""
Bot de PAPER TRADING "Agente IA · Santander" (experimento), en euros.

El mismo equipo de IAs que el "Agente IA" (TradingAgents con Gemini, ver paper_bot_ia.py), con sus
propios 1.000 € simulados y una sola acción: Banco Santander (SAN.MC, Bolsa de Madrid).

Cuándo decide la IA (cada día laborable, dos veces, y una más si pasa algo raro):
  - Por la mañana (7:30, antes de abrir) con el cierre del día anterior.
  - Por la tarde (16:30, con la bolsa abierta) con el precio del día.
  - Aviso: si Santander cae en el día más de 2 veces lo que se mueve normalmente (2 ATR),
    la IA lo analiza en ese momento (máximo una vez al día) para ver si hay algo detrás.
  Unas 50-75 llamadas a Gemini al día de 500 gratis.

"Lo normal" de Santander = su ATR de 14 días (lo que se mueve un día típico, en %; suele ser 1,5-2,5 %).
Las distancias de los tramos y del stop se miden en ATR, no en un % fijo: si Santander está
tranquilo quedan más cerca, si está movido más lejos, para que un vaivén normal no lo saque.

Qué hace con la nota:
  - Buy -> abre una operación arriesgando el 3 % del capital (30 € con 1.000 €).
    Overweight -> igual pero arriesgando la mitad (1,5 %): menos convicción, menos dinero.
  - Cada operación compra en hasta 3 tramos iguales: el primero al precio de entrada y, para
    promediar, otro si cae 1,5 ATR y otro si cae 3 ATR, solo si la última nota de la IA sigue
    siendo Buy u Overweight.  Stop de toda la operación a 4,5 ATR del primer precio (con ATR 2 %:
    tramos a -3 % y -6 %, stop a -9 %).  El tamaño de los tramos se calcula para que, con los 3
    comprados, tocar el stop nunca cueste más de ese 3 % (o 1,5 %) del capital.
  - Más de una operación a la vez: si ya hay una abierta y la IA vuelve a dar Buy/Overweight
    cuando el precio está al menos un 3 % por encima de la última entrada (la anterior va ganando),
    abre otra con su propio stop.  Puede llegar a tener todo el capital invertido.
  - Underweight o Sell -> vende todo.  Hold -> no abre nada nuevo ni promedia, pero los stops siguen.
  - Stops y tramos se vigilan en cada pasada del bot (cada 15 min con la bolsa abierta).
  - Coste simulado 0,2 % por lado (horquilla + impuesto español del 0,2 % al comprar).
SIN BACKTEST: la IA "recuerda" el pasado, así que solo vale probarla de hoy en adelante.

Archivos: estado_bot_ia_santander.json, operaciones_ia_santander.csv, capital_ia_santander.csv,
          decisiones_ia_santander.csv
Uso:  python paper_bot_ia_santander.py             (vigilar stops/tramos y valorar)
      python paper_bot_ia_santander.py --decidir   (además, pregunta a la IA si toca; --forzar para repetir)
"""
import argparse, json, os, sys, time
from datetime import datetime, timezone
import pandas as pd
import paper_bot_ia as ia

SAN = "SAN.MC"
HERE = ia.HERE
STATE = os.path.join(HERE, "estado_bot_ia_santander.json")
TRADES = os.path.join(HERE, "operaciones_ia_santander.csv")
EQUITY = os.path.join(HERE, "capital_ia_santander.csv")
DECISIONES = os.path.join(HERE, "decisiones_ia_santander.csv")
CAPITAL = 1000.0
COST = 0.002
RIESGO = {"Buy": 0.03, "Overweight": 0.015}   # parte del capital que se puede perder por operación
TRAMOS_ATR = [0.0, -1.5, -3.0]                  # caída (en ATR) desde el primer precio a la que compra cada tramo
STOP_ATR = -4.5                                 # stop de toda la operación, en ATR desde el primer precio
AVISO_ATR = 2.0                                 # caída en el día que se considera fuera de lo normal
MAX_TRAMO = 0.25                                # ningún tramo de más del 25 % del capital
NUEVA_SI_SUBE = 0.03                            # otra operación solo si el precio está un 3 % sobre la última entrada
MAX_INVERTIDO = 1.00                            # puede invertirlo todo si hay varias operaciones buenas

ia.NOMBRE[SAN] = "Santander"
ia.TIPO[SAN] = "stock"
ia.TICKERS = [SAN]
ia.RESUMEN = ("Último análisis del equipo de IAs sobre Banco Santander (dos veces cada día de bolsa: "
              "antes de abrir y por la tarde).")


def precios():
    """Precio actual (ya en euros), datos del último cierre terminado y si hoy hay sesión."""
    import yfinance as yf
    d = yf.download(SAN, period="3mo", interval="1d", auto_adjust=True, progress=False, threads=False)

    def col(n):
        x = d[n]
        return (x[SAN] if SAN in x.columns else x.iloc[:, 0]) if isinstance(x, pd.DataFrame) else x
    h, l, c = col("High"), col("Low"), col("Close").dropna()
    hoy = datetime.now(ia.MADRID).date()
    cerradas = c[c.index.date < hoy]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    tr = tr[tr.index.date < hoy].dropna()
    atr = float(tr.tail(14).mean() / cerradas.iloc[-1])      # en tanto por uno del precio
    return dict(px=float(c.iloc[-1]), cierre=str(cerradas.index[-1].date()), cierre_px=float(cerradas.iloc[-1]),
                atr=atr, hay_sesion=c.index[-1].date() == hoy)


def tamano_tramo(riesgo_eur, atr):
    """€ por tramo para que, con los 3 tramos comprados, tocar el stop cueste riesgo_eur."""
    stop = STOP_ATR * atr
    perdida_por_euro = sum((1 - (1 + stop) / (1 + t * atr)) + 2 * COST for t in TRAMOS_ATR)
    return riesgo_eur / perdida_por_euro


def load_state():
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return dict(cash=CAPITAL, ops=[], positions={}, last_bar=None, ultima_nota=None,
                start=datetime.now(timezone.utc).isoformat())


def equity(st, px):
    return st["cash"] + sum(o["units"] for o in st["ops"]) * px


def invertido(st):
    return sum(o["coste"] for o in st["ops"])


def comprar(st, o, k, px, log):
    gasto = min(o["tramo_eur"], st["cash"], max(0.0, MAX_INVERTIDO * equity(st, px) - invertido(st)))
    if gasto < 1:
        return False
    fill = px * (1 + COST)
    o["units"] += gasto / fill
    o["coste"] += gasto
    o["tramos"][k] = round(fill, 4)
    st["cash"] -= gasto
    log(f"  COMPRA tramo {k + 1}/3 (op. {o['id']}) a {fill:.3f} € por {gasto:.2f} €")
    return True


def vender(st, o, px, motivo, log):
    fill = px * (1 - COST)
    st["cash"] += o["units"] * fill
    pnl = o["units"] * fill - o["coste"]
    st["ops"].remove(o)
    n = sum(1 for t in o["tramos"] if t)
    ia.append_csv(TRADES, dict(simbolo=SAN, entrada=o["time"], salida=datetime.now(ia.MADRID).strftime("%Y-%m-%d %H:%M"),
                               precio_entrada=round(o["coste"] / o["units"], 4), precio_salida=round(fill, 4),
                               beneficio=round(pnl, 2), motivo=f"{motivo} ({n} tramo{'s' if n > 1 else ''})"))
    log(f"  VENTA  op. {o['id']} a {fill:.3f} € ({motivo})  resultado {pnl:+.2f} €")


def vigilar(st, px, log=print):
    """Stops y tramos de promedio con el precio actual (no gasta IA)."""
    for o in list(st["ops"]):
        if px <= o["stop"]:
            vender(st, o, px, f"stop {STOP_ATR:g} ATR", log)
    if st.get("ultima_nota") not in RIESGO:
        return
    for o in st["ops"]:
        for k, nivel in enumerate(o["niveles"]):
            if not o["tramos"][k] and px <= nivel:
                comprar(st, o, k, px, log)


def aviso(st, m, log=print):
    """Si hoy cae más de lo normal (2 ATR desde el cierre de ayer), pide a la IA que lo mire ya."""
    hoy = str(datetime.now(ia.MADRID).date())
    caida = m["px"] / m["cierre_px"] - 1
    if m["hay_sesion"] and caida <= -AVISO_ATR * m["atr"] and st.get("aviso") != hoy:
        st["aviso"] = hoy
        st["pedir_ia"] = True
        log(f"  AVISO: Santander cae {caida * 100:.1f} % hoy, más de lo normal ({AVISO_ATR:g} ATR = "
            f"{AVISO_ATR * m['atr'] * 100:.1f} %). Se pide a la IA un análisis urgente.")


def aplicar_nota(st, nota, px, atr, log=print):
    st["ultima_nota"] = nota
    if nota in ia.VENDER:
        for o in list(st["ops"]):
            vender(st, o, px, f"IA: {nota}", log)
    elif nota in RIESGO:
        ultima = max((o["p0"] for o in st["ops"]), default=None) if st["ops"] else None
        if ultima is None or px >= ultima * (1 + NUEVA_SI_SUBE):
            st["n_ops"] = st.get("n_ops", 0) + 1
            eq = equity(st, px)
            o = dict(id=st["n_ops"], p0=px, atr=round(atr, 5), stop=round(px * (1 + STOP_ATR * atr), 4), units=0.0, coste=0.0,
                     niveles=[round(px * (1 + t * atr), 4) for t in TRAMOS_ATR],
                     tramo_eur=round(min(tamano_tramo(RIESGO[nota] * eq, atr), MAX_TRAMO * eq), 2),
                     tramos=[None] * len(TRAMOS_ATR), nota=nota, time=datetime.now(ia.MADRID).strftime("%Y-%m-%d %H:%M"))
            st["ops"].append(o)
            log(f"  NUEVA operación {o['id']} ({nota}): riesgo {RIESGO[nota] * 100:.1f} % del capital, ATR {atr * 100:.1f} %, "
                f"tramos de {o['tramo_eur']:.0f} € a {', '.join(f'{x:.3f}' for x in o['niveles'])} €, stop {o['stop']:.3f} €")
            comprar(st, o, 0, px, log)
            if not o["units"]:
                st["ops"].remove(o)
        else:
            log("  Ya hay una operación abierta cerca de este precio: no abre otra (los tramos de promedio siguen activos).")
        vigilar(st, px, log)


def turno_pendiente(st, cierre, hay_sesion, forzar):
    """Qué análisis toca ahora: ('aviso', hoy), ('mañana', cierre de ayer) o ('tarde', hoy), o None."""
    ahora = datetime.now(ia.MADRID)
    hoy = str(ahora.date())
    if st.pop("pedir_ia", False) and hay_sesion:
        return "aviso", hoy, f"{hoy} aviso"
    if ahora.weekday() >= 5:
        return None
    if ahora.hour >= 12 and hay_sesion:
        turno, fecha = "tarde", hoy
    else:
        turno, fecha = "mañana", cierre
    clave = f"{hoy} {turno}"
    if not forzar and clave in st.get("turnos_hechos", []):
        return None
    return turno, fecha, clave


def decidir(st, m, forzar, log=print):
    px = m["px"]
    t = turno_pendiente(st, m["cierre"], m["hay_sesion"], forzar)
    if not t:
        print("La IA ya analizó Santander en este turno (o no es día de bolsa). Nada que hacer.")
        return
    turno, fecha, clave = t
    print(f"Análisis ({turno}): Santander con datos hasta el {fecha}")
    for intento in (1, 2):
        try:
            nota, texto = ia.preguntar_ia(SAN, fecha)
            break
        except Exception as e:
            nota, texto = "ERROR", f"{type(e).__name__}: {e}"[:300]
            if intento == 1:
                log(f"  fallo de la IA, reintento en 2 min: {texto[:120]}")
                time.sleep(120)
    log(f"  nota de la IA: {nota}")
    if texto:
        log(f"           {' '.join(texto.split())[:250]}")
    ia.append_csv(DECISIONES, dict(fecha=fecha, turno=turno, simbolo=SAN, nota=nota, resumen=" ".join(texto.split())[:400]))
    st["positions"] = posiciones(st)
    ia.guardar_analisis(st, SAN, nota, texto, f"{fecha} ({turno})")
    if nota in ("ERROR", "REVIEW"):
        log("           (se reintentará en la próxima pasada)")
        return
    st["turnos_hechos"] = (st.get("turnos_hechos", []) + [clave])[-20:]
    st["ultima_decision"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    aplicar_nota(st, nota, px, m["atr"], log)


def posiciones(st):
    """Resumen para el panel: todas las operaciones juntas como una sola posición."""
    u = sum(o["units"] for o in st["ops"])
    if not u:
        return {}
    return {SAN: dict(units=u, entry=sum(o["coste"] for o in st["ops"]) / u, time=st["ops"][0]["time"],
                      stop=min(o["stop"] for o in st["ops"]))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--decidir", action="store_true")
    ap.add_argument("--forzar", action="store_true")
    a = ap.parse_args()
    try:
        m = precios()
    except Exception as e:
        sys.exit(f"Error al descargar precios: {e}")
    px = m["px"]
    st = load_state()

    vigilar(st, px)
    aviso(st, m)
    if a.decidir:
        if not os.environ.get("GOOGLE_API_KEY"):
            print("Falta la clave GOOGLE_API_KEY (secret de GitHub). No se consulta a la IA.")
            st.pop("pedir_ia", None)
        else:
            decidir(st, m, a.forzar)

    hoy = str(datetime.now(ia.MADRID).date())
    eq = equity(st, px)
    if st.get("last_bar") != hoy:
        ia.append_csv(EQUITY, dict(fecha=hoy, capital=round(eq, 2), liquidez=round(st["cash"], 2),
                                   posiciones=len(st["ops"])))
        st["last_bar"] = hoy
    st["positions"] = posiciones(st)
    st["prices"] = {SAN: px} if st["positions"] else {}
    st["actualizado"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with open(STATE, "w") as f:
        json.dump(st, f, indent=2, default=str)
    st["atr"] = round(m["atr"], 5)
    print(f"Capital simulado (agente IA Santander): {eq:.2f} €  (precio {px:.3f} €, hoy {(px / m['cierre_px'] - 1) * 100:+.1f} %, "
          f"lo normal ±{m['atr'] * 100:.1f} %)")
    for o in st["ops"]:
        n = sum(1 for t in o["tramos"] if t)
        print(f"  op. {o['id']}: {n}/3 tramos, invertido {o['coste']:.2f} €, valor {o['units'] * px:.2f} €, stop {o['stop']:.3f} €")


if __name__ == "__main__":
    main()
