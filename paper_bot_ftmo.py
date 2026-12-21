"""
Bot de PAPER TRADING "Prueba FTMO · Agente IA": simula una prueba de fondeo de FTMO (2 fases) con una
cuenta de 10.000 $, operando con las notas del equipo de IAs (TradingAgents con Gemini).

Activos (8, todos disponibles como CFD en FTMO; para analizarlos y ponerles precio se usan sus ETF):
  Bitcoin (BTC-USD), Ethereum (ETH-USD), S&P 500 (SPY), Nasdaq 100 (QQQ), DAX alemán (EWG),
  oro (GLD), petróleo (USO) y euro/dólar (FXE).
  - Bitcoin, S&P 500 y oro: usa las notas que ya da cada día el bot "Agente IA" (decisiones_ia.csv).
  - Los otros 5: la IA los analiza aquí con --decidir (decisiones_ftmo.csv), unas 120 llamadas a
    Gemini al día de 500 gratis (con los otros dos bots de IA, unas 310).

Qué hace con cada nota (una vez por cada cierre diario nuevo):
  - Buy u Overweight -> compra (si estaba en corto, lo cierra antes).
  - Sell             -> abre un corto (si estaba comprado, lo cierra antes).
  - Underweight      -> cierra lo que tenga en ese activo.
  - Hold             -> no toca nada.
  La orden se ejecuta a la apertura de la primera vela de 1 hora que empieza DESPUÉS de leer la nota
  (las de bolsa, cuando abre el mercado), para no usar precios que la IA no podía conocer.

Gestión del riesgo:
  - Stop en cada operación a 2 ATR(14) diarios del precio de entrada, revisado con velas de 1 hora.
  - Tamaño: si salta el stop se pierde un 1 % de la cuenta (100 $). Como mucho 1 vez la cuenta por
    activo (0,5 veces en cripto).
  - Freno diario: si en el día se pierde un 4 % (400 $), cierra todo y no abre nada más ese día.
  - Freno total: si la cuenta baja a 9.200 $ (-8 %), cierra todo y a partir de ahí arriesga la mitad.
  - Costes: horquilla/comisión 0,1 % por lado en cripto y 0,03 % en el resto; swap (coste por mantener
    abierto) ~15 % al año en cripto, 6 % en índices y petróleo, 4 % en oro y 2 % en euro/dólar.

Reglas FTMO simuladas (2-Step, sin límite de tiempo):
  - Fase 1: ganar +10 % (11.000 $). Fase 2: ganar +5 % (10.500 $). Mínimo 4 días con operaciones por fase.
  - Pérdida diaria máxima: 500 $ desde el valor a medianoche (hora de Madrid), mirando el peor precio
    de cada hora. Pérdida total máxima: nunca por debajo de 9.000 $.
  - Si pasan 25 días sin operar, hace una mini-operación para no caer en la regla de inactividad.
  - Si suspende, "paga" otra prueba (155 € simulados) y empieza de nuevo. Si aprueba las 2 fases pasa a
    cuenta fondeada: cada 30 días cobra el 80 % del beneficio (se devuelve la cuota en el primer cobro).
SIN BACKTEST posible (la IA recuerda el pasado): solo vale lo que haga de hoy en adelante.

Archivos: estado_bot_ftmo.json, operaciones_ftmo.csv, capital_ftmo.csv, decisiones_ftmo.csv
Uso:  python paper_bot_ftmo.py             (cada hora: ejecuta notas nuevas, stops, frenos y reglas FTMO)
      python paper_bot_ftmo.py --decidir   (decisión diaria de la IA para los 5 activos propios; --forzar)
      python paper_bot_ftmo.py --reset
"""
import argparse, json, os, sys, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "estado_bot_ftmo.json")
TRADES = os.path.join(HERE, "operaciones_ftmo.csv")
EQUITY = os.path.join(HERE, "capital_ftmo.csv")
DECISIONES = os.path.join(HERE, "decisiones_ftmo.csv")
DECISIONES_IA = os.path.join(HERE, "decisiones_ia.csv")
MADRID = ZoneInfo("Europe/Madrid")

CUENTA, CUOTA = 10_000.0, 155.0
OBJETIVO = {1: 0.10, 2: 0.05}
PERD_DIA, PERD_MAX, DIAS_MIN = 0.05, 0.10, 4
FRENO_DIA, FRENO_TOTAL = 0.04, 0.08
RIESGO, ATR_STOP = 0.01, 2.0

NOMBRE = {"BTC-USD": "Bitcoin", "ETH-USD": "Ethereum", "SPY": "S&P 500", "QQQ": "Nasdaq 100",
          "EWG": "DAX (Alemania)", "GLD": "Oro", "USO": "Petróleo", "FXE": "Euro/dólar"}
TICKERS = list(NOMBRE)
DE_IA = ["BTC-USD", "SPY", "GLD"]                       # notas del bot Agente IA
PROPIOS = [t for t in TICKERS if t not in DE_IA]         # notas que pide este bot
CRIPTO = {"BTC-USD", "ETH-USD"}
COSTE = {t: (0.001 if t in CRIPTO else 0.0003) for t in TICKERS}
SWAP = {"BTC-USD": 0.15, "ETH-USD": 0.15, "SPY": 0.06, "QQQ": 0.06, "EWG": 0.06, "GLD": 0.04, "USO": 0.06,
        "FXE": 0.02}
MAX_NOCIONAL = {t: (0.5 if t in CRIPTO else 1.0) for t in TICKERS}
COMPRAR = {"Buy", "Overweight"}
NOTAS = {"Buy", "Overweight", "Hold", "Underweight", "Sell"}


def usd(x):
    return f"{x:,.0f}".replace(",", ".")


def hoy_str():
    return datetime.now(MADRID).date().isoformat()


def append_csv(path, row):
    pd.DataFrame([row]).to_csv(path, mode="a", header=not os.path.exists(path), index=False)


# ---------------------------------------------------------------- datos

def descargar():
    """Velas diarias (para el ATR) y de 1 hora (para ejecutar órdenes y stops), en dólares."""
    import yfinance as yf
    d = yf.download(TICKERS, period="3mo", interval="1d", auto_adjust=True, progress=False, threads=False)
    h = yf.download(TICKERS, period="7d", interval="1h", auto_adjust=True, progress=False, threads=False)
    for x in (d, h):
        x.index = pd.to_datetime(x.index, utc=True)
    return d, h


def atr(d, t, n=14):
    hi, lo, cl = d["High"][t], d["Low"][t], d["Close"][t]
    tr = pd.concat([hi - lo, (hi - cl.shift()).abs(), (lo - cl.shift()).abs()], axis=1).max(axis=1).dropna()
    return float(tr.iloc[-n:].mean())


def ultimas_notas():
    """Nota más reciente (sin error) por activo: (fecha del cierre analizado, nota, resumen)."""
    notas = {}
    for path, validos in ((DECISIONES_IA, DE_IA), (DECISIONES, PROPIOS)):
        if not os.path.exists(path):
            continue
        for r in pd.read_csv(path).to_dict("records"):
            t, f = r.get("simbolo"), str(r.get("fecha"))
            if t in validos and r.get("nota") in NOTAS and (t not in notas or f >= notas[t][0]):
                notas[t] = (f, r["nota"], str(r.get("resumen", "")))
    return notas


# ---------------------------------------------------------------- cuenta

def flotante(st, px):
    return sum(p["units"] * (float(px[t]) - p["entry"]) for t, p in st["positions"].items())


def nueva_cuenta(st, fase, motivo, log):
    st.update(fase=fase, balance=CUENTA, positions={}, pendientes={}, inicio_fase=hoy_str(), dias_op=[],
              dia=hoy_str(), inicio_dia=CUENTA, ultima_op=hoy_str(), bloqueo_dia=None, prudente=False)
    if fase == 1:
        st["intentos"] = st.get("intentos", 0) + 1
        st["cuotas"] = st.get("cuotas", 0.0) + CUOTA
    if fase == "fondeada":
        st["proximo_cobro"] = (pd.Timestamp(hoy_str()) + pd.Timedelta(days=30)).date().isoformat()
    log(f"  >>> {motivo}")
    st.setdefault("historial", []).append(dict(fecha=hoy_str(), evento=motivo))


def marcar_op(st):
    st["dias_op"] = sorted(set(st["dias_op"]) | {hoy_str()})
    st["ultima_op"] = hoy_str()


def cerrar(st, t, precio, cuando, motivo, log):
    p = st["positions"].pop(t)
    pnl = p["units"] * (precio - p["entry"]) - abs(p["units"]) * precio * COSTE[t]
    st["balance"] += pnl
    corto = p["units"] < 0
    append_csv(TRADES, dict(simbolo=NOMBRE[t] + (" (corto)" if corto else ""), entrada=p["time"], salida=cuando,
                            precio_entrada=round(p["entry"], 4), precio_salida=round(precio, 4),
                            beneficio=round(pnl, 2), motivo=motivo, fase=st["fase"]))
    log(f"  CIERRA {'CORTO ' if corto else ''}{NOMBRE[t]:<14} a {precio:.2f}  resultado {pnl:+.2f} $ ({motivo})")
    marcar_op(st)


def abrir(st, t, lado, precio, cuando, a, motivo, log):
    distancia = ATR_STOP * a
    if not distancia > 0:
        log(f"  {NOMBRE[t]}: sin datos para calcular el stop; no abre")
        return
    riesgo = RIESGO * (0.5 if st.get("prudente") else 1.0) * CUENTA
    uds = min(riesgo / distancia, MAX_NOCIONAL[t] * CUENTA / precio)
    st["balance"] -= uds * precio * COSTE[t]
    stop = precio - lado * distancia
    st["positions"][t] = dict(units=lado * uds, entry=precio, time=cuando, stop=round(stop, 4), motivo=motivo)
    log(f"  {'COMPRA' if lado > 0 else 'CORTO '} {NOMBRE[t]:<14} a {precio:.2f}  por {usd(uds * precio)} $  "
        f"stop {stop:.2f} ({motivo})")
    marcar_op(st)


# ---------------------------------------------------------------- IA (modo --decidir)

def decidir(st, d, forzar, log=print):
    import paper_bot_ia as ia
    ia.NOMBRE.update(NOMBRE)
    ia.TIPO.update({t: ("crypto" if t in CRIPTO else "stock") for t in TICKERS})
    hoy = datetime.now(MADRID).date()
    cerradas = d["Close"]["SPY"].dropna()
    bolsa = str(cerradas[cerradas.index.date < hoy].index[-1].date())
    ayer_utc = str(datetime.now(timezone.utc).date() - timedelta(days=1))   # la vela diaria cripto cierra a las 0:00 UTC
    fechas = {t: (ayer_utc if t in CRIPTO else bolsa) for t in PROPIOS}
    hechos = st.setdefault("decidido_cierre", {})
    activos = [t for t in PROPIOS if forzar or hechos.get(t, "") < fechas[t]]
    if not activos:
        log(f"La IA ya analizó el último cierre de los {len(PROPIOS)} activos propios. Nada que hacer.")
        return
    log("Decisión diaria: " + ", ".join(f"{NOMBRE[t]} (cierre del {fechas[t]})" for t in activos))
    for i, t in enumerate(activos):
        if i:
            time.sleep(60)      # límite gratis por minuto de Gemini
        for intento in (1, 2):
            try:
                nota, texto = ia.preguntar_ia(t, fechas[t])
                break
            except Exception as e:
                nota, texto = "ERROR", f"{type(e).__name__}: {e}"[:300]
                if intento == 1:
                    log(f"  {NOMBRE[t]:<14} fallo de la IA, reintento en 2 min: {texto[:120]}")
                    time.sleep(120)
        log(f"  {NOMBRE[t]:<14} nota de la IA: {nota}")
        append_csv(DECISIONES, dict(fecha=fechas[t], simbolo=t, nota=nota, resumen=" ".join(texto.split())[:400]))
        st.setdefault("textos", {})[t] = dict(fecha=fechas[t], nota=nota, texto=texto[:2500])
        if nota in NOTAS:
            hechos[t] = fechas[t]


# ---------------------------------------------------------------- ejecución horaria

def ejecutar_notas(st, notas, ahora, log):
    """Convierte cada nota nueva en una orden pendiente (se ejecuta en la próxima vela de 1 hora)."""
    vistas = st.setdefault("vistas", {})
    limite = str((datetime.now(MADRID) - timedelta(days=5)).date())
    for t, (fecha, nota, _) in notas.items():
        clave = f"{fecha} {nota}"
        if vistas.get(t) == clave:
            continue
        vistas[t] = clave
        if fecha < limite or nota == "Hold" or (nota == "Underweight" and t not in st["positions"]):
            st["pendientes"].pop(t, None)   # Hold: nada; Underweight sin posición: no hay nada que cerrar
            continue
        st["pendientes"][t] = dict(nota=nota, fecha=fecha, desde=ahora.isoformat(timespec="seconds"))
        log(f"  Nota nueva de la IA para {NOMBRE[t]}: {nota} (cierre del {fecha}); se ejecuta en la próxima vela de 1 h")


def procesar_velas(st, h, d, ahora, log):
    """Recorre las velas de 1 hora ya terminadas y nuevas: ejecuta órdenes pendientes y stops.
    Devuelve el peor valor que tuvo la cuenta en esas horas (o None)."""
    peor = None
    desde = pd.Timestamp(st.get("ultima_vela") or st["start"])   # sin velas procesadas aún: desde el inicio del bot
    terminadas = h.index[(h.index > desde) & (h.index + pd.Timedelta(hours=1) <= pd.Timestamp(ahora))]
    for ts in terminadas:
        o, hi, lo = h["Open"].loc[ts], h["High"].loc[ts], h["Low"].loc[ts]
        cuando = ts.tz_convert(MADRID).strftime("%Y-%m-%d %H:%M")
        for t in TICKERS:
            if pd.isna(o[t]):
                continue
            # 1) orden pendiente: se llena a la apertura de la primera vela que empieza después de leer la nota
            pend = st["pendientes"].get(t)
            if pend and ts >= pd.Timestamp(pend["desde"]):
                st["pendientes"].pop(t)
                nota, precio, motivo = pend["nota"], float(o[t]), f"IA: {pend['nota']} ({pend['fecha']})"
                p = st["positions"].get(t)
                if p and (nota == "Underweight" or (nota in COMPRAR and p["units"] < 0) or (nota == "Sell" and p["units"] > 0)):
                    cerrar(st, t, precio, cuando, motivo, log)
                if t not in st["positions"] and st.get("bloqueo_dia") != hoy_str():
                    if nota in COMPRAR:
                        abrir(st, t, 1, precio, cuando, atr(d, t), motivo, log)
                    elif nota == "Sell":
                        abrir(st, t, -1, precio, cuando, atr(d, t), motivo, log)
            # 2) stop (si la vela abre más allá del stop, se cierra a la apertura)
            p = st["positions"].get(t)
            if p and p["units"] > 0 and float(lo[t]) <= p["stop"]:
                cerrar(st, t, min(float(o[t]), p["stop"]), cuando, "salta el stop", log)
            elif p and p["units"] < 0 and float(hi[t]) >= p["stop"]:
                cerrar(st, t, max(float(o[t]), p["stop"]), cuando, "salta el stop", log)
        # peor valor de la cuenta dentro de esta hora (para la regla de pérdida diaria de FTMO)
        pe = st["balance"] + sum(p["units"] * (float(lo[t] if p["units"] > 0 else hi[t]) - p["entry"])
                                 for t, p in st["positions"].items() if pd.notna(lo[t]))
        peor = pe if peor is None else min(peor, pe)
    if len(terminadas):
        st["ultima_vela"] = terminadas[-1].isoformat()
    return peor


def cerrar_todo(st, px, motivo, log):
    cuando = datetime.now(MADRID).strftime("%Y-%m-%d %H:%M")
    for t in list(st["positions"]):
        cerrar(st, t, float(px[t]), cuando, motivo, log)
    st["pendientes"] = {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--decidir", action="store_true")
    ap.add_argument("--forzar", action="store_true")
    a = ap.parse_args()
    if a.reset:
        for f in (STATE, TRADES, EQUITY, DECISIONES):
            if os.path.exists(f):
                os.remove(f)
    try:
        d, h = descargar()
    except Exception as e:
        sys.exit(f"Error al descargar precios: {e}")
    log = print
    ahora = datetime.now(timezone.utc)
    if os.path.exists(STATE):
        with open(STATE) as f:
            st = json.load(f)
    else:
        st = dict(start=ahora.isoformat(), cobrado=0.0, cobros=0, ultima_vela=None)
        nueva_cuenta(st, 1, "Empieza la prueba FTMO 10.000 $ con el Agente IA (intento 1, cuota simulada 155 €)", log)

    if a.decidir:
        if not os.environ.get("GOOGLE_API_KEY"):
            print("Falta la clave GOOGLE_API_KEY (secret de GitHub). No se consulta a la IA.")
        else:
            decidir(st, d, a.forzar, log)
        with open(STATE, "w") as f:
            json.dump(st, f, indent=2, default=str)
        return

    ultimo = h["Close"].ffill().iloc[-1].fillna(d["Close"].ffill().iloc[-1])
    hoy = hoy_str()
    # 1) cambio de día: swap de lo que esté abierto y nuevo punto de partida para el límite diario
    if st["dia"] != hoy:
        ndias = (pd.Timestamp(hoy) - pd.Timestamp(st["dia"])).days
        st["balance"] -= sum(abs(p["units"]) * p["entry"] * SWAP[t] for t, p in st["positions"].items()) / 365 * ndias
        st["dia"] = hoy
        st["inicio_dia"] = st["balance"] + flotante(st, ultimo)

    # 2) notas nuevas de la IA -> órdenes; 3) velas de 1 hora: órdenes y stops
    ejecutar_notas(st, ultimas_notas(), ahora, log)
    peor = procesar_velas(st, h, d, ahora, log)
    if (pd.Timestamp(hoy) - pd.Timestamp(st["ultima_op"])).days >= 25:
        marcar_op(st)
        st["balance"] -= 0.5
        log("  Mini-operación (abrir y cerrar 0,01 lotes) para no caer en la regla de inactividad")

    # 4) reglas FTMO (con el peor precio de cada hora) y frenos propios
    eq = st["balance"] + flotante(st, ultimo)
    peor = min(eq, peor) if peor is not None else eq
    if peor <= st["inicio_dia"] - PERD_DIA * CUENTA or peor <= CUENTA * (1 - PERD_MAX):
        motivo = "pérdida diaria de 500 $" if peor <= st["inicio_dia"] - PERD_DIA * CUENTA else "pérdida total del 10 %"
        cerrar_todo(st, ultimo, "suspende la prueba", log)
        fase = st["fase"]
        nueva_cuenta(st, 1, f"SUSPENDIDA ({'cuenta fondeada' if fase == 'fondeada' else 'fase ' + str(fase)}) por {motivo} "
                            f"(llegó a {usd(peor)} $). Nueva prueba: intento {st.get('intentos', 0) + 1}, otra cuota de 155 €", log)
        eq = CUENTA
    else:
        if eq <= st["inicio_dia"] - FRENO_DIA * CUENTA and st.get("bloqueo_dia") != hoy:
            cerrar_todo(st, ultimo, "freno diario -4 %", log)
            st["bloqueo_dia"] = hoy
            log("  FRENO DIARIO: se pierde un 4 % hoy; todo cerrado y sin operar hasta mañana")
        if eq <= CUENTA * (1 - FRENO_TOTAL) and not st.get("prudente"):
            cerrar_todo(st, ultimo, "freno total -8 %", log)
            st["prudente"] = True
            log("  FRENO TOTAL: la cuenta baja a 9.200 $; todo cerrado y a partir de ahora arriesga la mitad")
        eq = st["balance"] + flotante(st, ultimo)
        if st["fase"] in (1, 2) and eq >= CUENTA * (1 + OBJETIVO[st["fase"]]) and len(st["dias_op"]) >= DIAS_MIN:
            dias = (pd.Timestamp(hoy) - pd.Timestamp(st["inicio_fase"])).days
            cerrar_todo(st, ultimo, "objetivo de la fase conseguido", log)
            if st["fase"] == 1:
                nueva_cuenta(st, 2, f"FASE 1 APROBADA en {dias} días con {usd(eq)} $. Empieza la fase 2 (+5 %)", log)
            else:
                nueva_cuenta(st, "fondeada", f"FASE 2 APROBADA en {dias} días. ¡Cuenta fondeada de 10.000 $!", log)
            eq = CUENTA
        elif st["fase"] == "fondeada" and hoy >= st["proximo_cobro"]:
            if eq > CUENTA:
                cobro = 0.8 * (eq - CUENTA) + (CUOTA if st.get("cobros", 0) == 0 else 0)
                st["cobrado"] = st.get("cobrado", 0.0) + cobro
                st["cobros"] = st.get("cobros", 0) + 1
                cerrar_todo(st, ultimo, "cobro (FTMO pide cerrar posiciones)", log)
                st["balance"] = CUENTA
                log(f"  COBRO simulado: {usd(cobro)} $ (80 % del beneficio{' + cuota devuelta' if st['cobros'] == 1 else ''})")
                st.setdefault("historial", []).append(dict(fecha=hoy, evento=f"Cobro de {usd(cobro)} $"))
                eq = CUENTA
            st["proximo_cobro"] = (pd.Timestamp(hoy) + pd.Timedelta(days=30)).date().isoformat()

    append_csv(EQUITY, dict(fecha=ahora.isoformat(timespec="seconds"), capital=round(eq, 2), fase=st["fase"],
                            posiciones=len(st["positions"])))

    # 5) datos para el panel (liquidez + unidades x precio = valor de la cuenta; los cortos tienen unidades negativas)
    st["prices"] = {t: float(ultimo[t]) for t in st["positions"]}
    st["cash"] = eq - sum(p["units"] * st["prices"][t] for t, p in st["positions"].items())
    objetivo = CUENTA * (1 + OBJETIVO[st["fase"]]) if st["fase"] in (1, 2) else None
    fase_txt = {1: "Fase 1 (objetivo +10 %)", 2: "Fase 2 (objetivo +5 %)", "fondeada": "Cuenta fondeada"}[st["fase"]]
    riesgo = RIESGO * (0.5 if st.get("prudente") else 1) * CUENTA
    filas = [
        ["Situación", "cartera" if st["fase"] == "fondeada" else "cerca",
         f"{fase_txt}. Cuenta: {usd(eq)} $"
         + (f", faltan {usd(objetivo - eq)} $ para el objetivo ({usd(objetivo)} $)." if objetivo else
            f". Próximo cobro: {st['proximo_cobro']}. Cobrado en total: {usd(st.get('cobrado', 0))} $.")
         + f" Días con operaciones en esta fase: {len(st['dias_op'])} (mínimo {DIAS_MIN})."],
        ["Límites", "info",
         f"Hoy no puede bajar de {usd(st['inicio_dia'] - PERD_DIA * CUENTA)} $ (el freno cierra todo en "
         f"{usd(st['inicio_dia'] - FRENO_DIA * CUENTA)} $). Nunca de {usd(CUENTA * (1 - PERD_MAX))} $ (freno en "
         f"{usd(CUENTA * (1 - FRENO_TOTAL))} $). Riesgo por operación: {usd(riesgo)} $."
         + (" Hoy no abre más operaciones (freno diario)." if st.get("bloqueo_dia") == hoy else "")],
        ["Intentos", "info", f"Pruebas empezadas: {st.get('intentos', 1)} · cuotas simuladas pagadas: {usd(st.get('cuotas', CUOTA))} €."],
    ]
    notas = ultimas_notas()
    for t in TICKERS:
        p = st["positions"].get(t)
        fecha, nota, resumen = notas.get(t, ("—", "sin nota todavía", ""))
        txt = st.get("textos", {}).get(t) or {}
        texto = txt.get("texto") if txt.get("fecha") == fecha else resumen
        if p:
            estado = "cartera"
            pos = f"{'Corto' if p['units'] < 0 else 'Comprado'} desde {p['time']} a {p['entry']:.2f}, stop {p['stop']:.2f}."
        else:
            estado = "si" if nota in COMPRAR else ("cerca" if nota == "Hold" else "no")
            pos = "Orden pendiente: se ejecuta en la próxima vela de 1 hora." if t in st["pendientes"] else "Sin posición."
        filas.append([NOMBRE[t], estado, f"{pos} Última nota de la IA: {nota} (cierre del {fecha}).\n\n{(texto or '')[:2500]}"])
    st["analisis"] = dict(fecha=ahora.isoformat(timespec="seconds"), filas=filas,
                          resumen="Prueba FTMO de 10.000 $ con las notas del equipo de IAs en 8 activos "
                                  "(compra con Buy/Overweight, corto con Sell, cierra con Underweight). Sin backtest posible.")
    st["last_bar"] = (st.get("ultima_vela") or "")[:16].replace("T", " ") or None
    st["actualizado"] = ahora.isoformat(timespec="seconds")
    with open(STATE, "w") as f:
        json.dump(st, f, indent=2, default=str)
    print(f"Prueba FTMO (Agente IA): {fase_txt}, cuenta {eq:,.2f} $, intento {st.get('intentos', 1)}")


if __name__ == "__main__":
    main()
