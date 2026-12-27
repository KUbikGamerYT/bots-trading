"""
Genera panel.html: el panel profesional de los bots de paper trading.

Lee lo que dejan los bots en esta carpeta (estado_*.json, capital_*.csv, operaciones_*.csv, registro_*.txt)
y escribe panel.html, una página autónoma (no necesita internet) con:
  - la cartera combinada (suma de todos los bots) y su evolución,
  - la tabla "real vs esperado" de cada bot frente a su backtest,
  - una ficha por bot con posiciones, operaciones y registro.

Uso:  python generar_panel.py
"""
from __future__ import annotations
import csv, html, json, os, re
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "panel.html")
MADRID = ZoneInfo("Europe/Madrid")

BOTS = [
    dict(id="diario", nombre="Bot diario · 12 criptos", estado="estado_bot.json",
         capital="capital_diario.csv", ops="operaciones.csv", registro="registro_bot.txt",
         esperado="Backtest 2021–2026: +20 % al año, peor caída −26 %. Puede pasar semanas sin operar.",
         ret_anual=0.20, dd=-0.26),
    dict(id="4h", nombre="Bot 4 horas · BTC", estado="estado_bot_4h.json",
         capital="capital_4h.csv", ops="operaciones_4h.csv", registro="registro_bot_4h.txt",
         esperado="Backtest 2022–2026: +9 % al año, peor caída −16 %. Unas 1–2 operaciones al mes.",
         ret_anual=0.09, dd=-0.16),
    dict(id="acciones", nombre="Bot acciones · España y Europa (€)", estado="estado_bot_acciones.json",
         capital="capital_acciones.csv", ops="operaciones_acciones.csv", registro="registro_bot_acciones.txt",
         esperado="Cada mes se queda con las 5 empresas que más han subido en 12 meses. Backtest 2010–2026: "
                  "+14 a +20 % al año, peor caída −44 %; en 2003–2009 lo hizo peor que comprar todas. "
                  "Números algo inflados (faltan empresas que quebraron). 1–2 cambios al mes.",
         ret_anual=0.15, dd=-0.44, moneda="€", activo="Empresa"),
    dict(id="etf", nombre="Bot ETF · tendencias en 12 mercados (€)", estado="estado_bot_etf.json",
         capital="capital_etf.csv", ops="operaciones_etf.csv", registro="registro_bot_etf.txt",
         esperado="Cada mes se queda con los 3 mercados más fuertes (bolsas, bonos, oro, materias primas...). "
                  "Backtest 2007–2026: +10 a +12 % al año, peor caída −15 a −18 %. Unos 1–2 cambios al mes.",
         ret_anual=0.11, dd=-0.18, moneda="€", activo="ETF"),
    dict(id="oro", nombre="Bot oro 4h · Buy Sell Signal (€)", estado="estado_bot_oro.json",
         capital="capital_oro.csv", ops="operaciones_oro.csv", registro="registro_bot_oro.txt",
         esperado="Tu indicador de TradingView (EMA 5/13, SL 0,5 ATR, TP 1:1, 2:1 y 3:1), compras y cortos, "
                  "arriesgando un 1 % por operación. Backtest jun 2024–nov 2026: +40 % en total, peor caída −7 %, "
                  "unas 7 operaciones al mes. Pocos datos y con el oro muy alcista: hay que confirmarlo.",
         ret_anual=0.15, dd=-0.10, moneda="€", activo="Activo"),
    dict(id="rebotes", nombre="Bot rebotes en índices · RSI 2 (€)", estado="estado_bot_rebotes.json",
         capital="capital_rebotes.csv", ops="operaciones_rebotes.csv", registro="registro_bot_rebotes.txt",
         esperado="Compra caídas fuertes de 2-3 días en 9 índices (S&P 500, Nasdaq, IBEX, Euro Stoxx, oro...) "
                  "que siguen en tendencia alcista y vende en el rebote. Backtest 2010–2026: ~70 % de aciertos, "
                  "+6 a +7 % al año, peor caída −14 %, unas 3–4 operaciones al mes.",
         ret_anual=0.065, dd=-0.15, moneda="€", activo="Índice"),
    dict(id="ftmo", nombre="Prueba FTMO · Agente IA · cuenta 10.000 $ (simulada)", estado="estado_bot_ftmo.json",
         capital="capital_ftmo.csv", ops="operaciones_ftmo.csv", registro="registro_bot_ftmo.txt",
         esperado="EXPERIMENTO: simula la prueba de fondeo de FTMO (fase 1 +10 %, fase 2 +5 %, sin perder 500 $ en un día "
                  "ni bajar de 9.000 $) operando con las notas diarias del equipo de IAs en 8 activos (Bitcoin, Ethereum, "
                  "S&P 500, Nasdaq, DAX, oro, petróleo y euro/dólar): compra con Buy/Overweight, corto con Sell, cierra con "
                  "Underweight. Stop a 2 ATR arriesgando 100 $ por operación, freno a −4 % en el día y −8 % en total. "
                  "SIN BACKTEST posible. Si suspende, empieza otra (155 € simulados). No cuenta en la cartera combinada.",
         ret_anual=0.0, dd=-0.10, experimento=True, moneda="$", activo="Mercado", inicial=10000.0),
    dict(id="ia", nombre="Agente IA · TradingAgents (€)", estado="estado_bot_ia.json",
         capital="capital_ia.csv", ops="operaciones_ia.csv", registro="registro_bot_ia.txt",
         esperado="EXPERIMENTO: un equipo de IAs (Gemini) lee gráficos, noticias y redes cada día (Bitcoin a diario, S&P 500 y oro cada día de bolsa) y da una nota "
                  "a Bitcoin, S&P 500 y oro; si es Buy u Overweight compra 1/3 del capital, si es Underweight o Sell "
                  "vende. SIN BACKTEST posible (la IA recuerda el pasado): solo vale lo que haga de hoy en adelante. "
                  "No cuenta en la cartera combinada hasta tener unos meses de resultados.",
         ret_anual=0.0, dd=-0.30, experimento=True, moneda="€", activo="Activo"),
    dict(id="ia_acc", nombre="Agente IA · acciones (€)", estado="estado_bot_ia_acciones.json",
         capital="capital_ia_acciones.csv", ops="operaciones_ia_acciones.csv", registro="registro_bot_ia_acciones.txt",
         esperado="EXPERIMENTO: el mismo equipo de IAs que el Agente IA, con sus propios 100 €, pero solo para Apple, "
                  "Microsoft, Nvidia, Amazon y Google. Cada día de bolsa lee gráficos, noticias y redes de cada empresa; "
                  "si la nota es Buy u Overweight compra 1/5 del capital (20 €), si es Underweight o Sell vende. "
                  "Coste 0,2 % por lado (como Trading 212). SIN BACKTEST posible: solo vale lo que haga de hoy en "
                  "adelante. No cuenta en la cartera combinada.",
         ret_anual=0.0, dd=-0.30, experimento=True, moneda="€", activo="Empresa"),
    dict(id="ia_san", nombre="Agente IA · Santander · 1.000 € (€)", estado="estado_bot_ia_santander.json",
         capital="capital_ia_santander.csv", ops="operaciones_ia_santander.csv", registro="registro_bot_ia_santander.txt",
         esperado="EXPERIMENTO: el mismo equipo de IAs que el Agente IA, con 1.000 € propios y solo Banco Santander. "
                  "La IA analiza dos veces cada día de bolsa (antes de abrir y por la tarde) y otra vez al momento si "
                  "Santander cae más de lo que suele moverse. Buy abre una operación arriesgando el 3 % del capital y "
                  "Overweight el 1,5 %. Cada operación compra en 3 tramos (al entrar y, para promediar, a 1,5 y 3 veces "
                  "el movimiento normal de un día si la IA sigue en Buy) con stop de todo a 4,5 veces ese movimiento: un "
                  "vaivén normal no lo saca, y nunca pierde más de ese 3 %. Puede tener varias operaciones a la vez "
                  "(hasta todo el capital). Sell o Underweight vende todo. Coste 0,2 % por lado. SIN BACKTEST posible. "
                  "No cuenta en la cartera combinada.",
         ret_anual=0.0, dd=-0.15, experimento=True, moneda="€", activo="Operación", inicial=1000.0),
    dict(id="ia_30", nombre="Agente IA · 30 acciones con stops · 10.000 € (€)", estado="estado_bot_ia_30.json",
         capital="capital_ia_30.csv", ops="operaciones_ia_30.csv", registro="registro_bot_ia_30.txt",
         esperado="EXPERIMENTO, solo acciones. Cada mes la IA elige, entre 100 empresas grandes de EE. UU. y Europa, "
                  "las 30 con mejor futuro. De esas, un filtro deja las que van en tendencia alcista y cada día de bolsa "
                  "la IA analiza hasta 3 antes de entrar: compra solo con Buy u Overweight y si una segunda consulta a la IA no encuentra un motivo serio para no hacerlo; hasta 10 a la vez y puede invertirlo todo. Cada "
                  "empresa con su propio riesgo según lo que se mueve en un día normal (ATR): stop a 2,5 veces ese "
                  "movimiento y tamaño para perder ~0,6 % del capital si salta (máx. 40 % por empresa). Asegura "
                  "ganancias: al ganar 5 veces su movimiento normal el stop sube a la entrada, y luego asegura por "
                  "escalones. No compra si la bolsa de su zona está en tendencia bajista, justo antes de resultados, ni más de 3 del mismo sector. Vende si la tendencia se rompe o la IA lo desaconseja; puede volver a entrar. META: ganar al fondo MSCI World con los mismos 10.000 € y sin caer más de un 30 %."
                  " SIN BACKTEST posible de la IA. No cuenta en la cartera.",
         ret_anual=0.0, dd=-0.40, experimento=True, moneda="€", activo="Empresa", inicial=10000.0),
]


CORTO = {"diario": ("12 criptos", "Cripto · diario"), "4h": ("BTC 4h", "Cripto · 4 horas"),
         "acciones": ("Acciones €", "Bolsa · mensual"), "etf": ("ETF 12 mercados", "Multiactivo · mensual"),
         "oro": ("Oro 4h", "Materias primas · 4 horas"),
         "rebotes": ("Rebotes índices", "Índices · RSI 2 diario"),
         "ftmo": ("Prueba FTMO", "Agente IA en 8 activos · reglas FTMO · no cuenta"),
         "ia": ("Agente IA", "BTC, S&P 500, oro · diario · no cuenta"),
         "ia_acc": ("Agente IA acciones", "Apple, Microsoft, Nvidia, Amazon, Google · no cuenta"),
         "ia_san": ("Agente IA Santander", "Banco Santander · 2 análisis al día · stops · no cuenta"),
         "ia_30": ("Agente IA 30 acciones", "Solo acciones · la IA elige · stops que aseguran ganancias · no cuenta")}
INICIAL = 100.0


def read_csv(name):
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        return []
    with open(p, newline="", encoding="utf-8", errors="replace") as f:
        return list(csv.DictReader(f))


def read_json(name):
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def tail(name, n=14):
    p = os.path.join(HERE, name)
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8", errors="replace") as f:
        lines = [l.rstrip() for l in f if l.strip()]
    return lines[-n:]


def fnum(x, default=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return default


def eur(x):
    return f"{x:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(x, signo=True, dec=1):
    x = round(x * 100, dec) / 100 or 0.0
    s = f"{x * 100:+.{dec}f} %" if signo else f"{x * 100:.{dec}f} %"
    return s.replace(".", ",").replace("-", "−")


def num(x):
    """Precio legible: 40.430 / 1.365,2 / 29,71 / 0,1735"""
    a = abs(x)
    dec = 0 if a >= 10000 else 1 if a >= 1000 else 2 if a >= 1 else 4
    return f"{x:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def esc(x):
    return html.escape(str(x))


def fecha_iso(s):
    """Convierte cualquier fecha de los CSV/JSON a datetime con zona (UTC si no trae)."""
    try:
        d = datetime.fromisoformat(str(s).strip().replace("T", " "))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def resumen(bot, ahora):
    INICIAL = bot.get("inicial", 100.0)
    st = read_json(bot["estado"]) or {}
    cap = read_csv(bot["capital"])
    ops = read_csv(bot["ops"])
    serie = {}
    for r in cap:
        d = fecha_iso(r.get("fecha", ""))
        if d:
            serie[d] = fnum(r.get("capital"), INICIAL)
    puntos = sorted(serie.items())
    actual = puntos[-1][1] if puntos else fnum(st.get("cash"), INICIAL)
    pos_, px_ = st.get("positions") or {}, st.get("prices") or {}
    if st and all(s in px_ for s in pos_):
        actual = fnum(st.get("cash"), INICIAL) + sum(fnum(p.get("units")) * fnum(px_[s]) for s, p in pos_.items())
        upd = fecha_iso(st.get("actualizado", ""))
        if upd and (not puntos or upd > puntos[-1][0]) and (not puntos or abs(actual - puntos[-1][1]) > 0.004):
            puntos.append((upd, round(actual, 2)))
    inicio = fecha_iso(st.get("start", "")) or (puntos[0][0] if puntos else ahora)
    if not puntos or puntos[0][0] > inicio:
        puntos.insert(0, (inicio, INICIAL))
    pico, dd = INICIAL, 0.0
    for _, v in puntos:
        pico = max(pico, v)
        dd = min(dd, v / pico - 1)
    dias = max((ahora - inicio).total_seconds() / 86400, 0.0)
    esperado = (1 + bot["ret_anual"]) ** (dias / 365.25) - 1
    rent = actual / INICIAL - 1
    ganadas = [o for o in ops if fnum(o.get("beneficio")) > 0]
    upd = fecha_iso(st.get("actualizado", ""))
    return dict(bot=bot, st=st, puntos=puntos, ops=ops, actual=actual, rent=rent, dd=dd, dias=dias,
                esperado=esperado, n_ops=len(ops), aciertos=(len(ganadas) / len(ops)) if ops else None,
                posiciones=pos_, precios=px_, inicio=inicio, ultima=st.get("last_bar") or "—",
                actualizado=upd, registro=tail(bot["registro"]))


def estado(r):
    """Semáforo frente al backtest: (clase, icono, texto, explicación)."""
    b = r["bot"]
    if b.get("experimento"):
        return ("neutro", "⚗", "Experimento", "No cuenta en la cartera combinada")
    if r["dd"] < b["dd"] * 1.15:
        return ("crit", "▲", "Revisar", "La caída supera la peor del backtest")
    if r["dias"] < 30:
        return ("neutro", "●", "Muy pronto", "Menos de 30 días: aún no se puede juzgar")
    dif = r["rent"] - r["esperado"]
    margen = 0.5 * abs(b["dd"]) * min(1.0, (r["dias"] / 365.25) ** 0.5) + 0.02
    if dif >= -margen:
        return ("ok", "✓", "En línea", "Dentro de lo normal según el backtest")
    return ("warn", "!", "Por debajo", "Va peor de lo esperado, vigilar")


def tabla_real_vs(rs):
    filas = ""
    for i, r in enumerate(rs):
        b = r["bot"]
        corto, mercado = CORTO.get(b["id"], (b["nombre"], ""))
        cls, ico, txt, expl = estado(r)
        dif = r["rent"] - r["esperado"]
        uso = (r["dd"] / b["dd"]) if b["dd"] else 0
        filas += f"""<tr>
  <td><span class="sw s{i + 1}"></span><b>{esc(corto)}</b><small>{esc(mercado)}</small></td>
  <td class="num">{r["dias"]:.0f}</td>
  <td class="num {'pos' if r['rent'] > 0.0005 else 'neg' if r['rent'] < -0.0005 else ''}">{pct(r["rent"])}</td>
  <td class="num">{pct(r["esperado"])}<small>{pct(b["ret_anual"], False, 0)}/año</small></td>
  <td class="num {'pos' if dif > 0.0005 else 'neg' if dif < -0.0005 else ''}">{pct(dif)}</td>
  <td class="num">{pct(r["dd"]) if r["dd"] < -0.0005 else "0,0 %"}<small>límite {pct(b["dd"], True, 0)}</small>
    <span class="barra" title="{uso * 100:.0f} % del límite"><i style="width:{min(uso, 1) * 100:.0f}%"></i></span></td>
  <td class="num">{r["n_ops"]}<small>{'aciertos ' + pct(r["aciertos"], False, 0) if r["aciertos"] is not None else 'sin cerrar'}</small></td>
  <td><span class="badge {cls}" title="{esc(expl)}"><span aria-hidden="true">{ico}</span> {esc(txt)}</span></td>
</tr>"""
    return f"""<div class="tabla"><table class="rve">
<thead><tr><th>Bot</th><th class="num">Días</th><th class="num">Real</th><th class="num">Esperado</th>
<th class="num">Diferencia</th><th class="num">Peor caída</th><th class="num">Operaciones</th><th>Estado</th></tr></thead>
<tbody>{filas}</tbody></table></div>
<p class="nota">“Esperado” es lo que habría ganado el bot en estos días si rindiera exactamente como en su backtest.
En pocas semanas es normal desviarse mucho: el semáforo tiene en cuenta el tiempo transcurrido y la caída máxima histórica.</p>"""


def serie_json(puntos):
    return [[d.astimezone(MADRID).strftime("%Y-%m-%d %H:%M"), round(v, 2)] for d, v in puntos]


def combinada(rs):
    """Cartera combinada: suma de todos los bots, cada uno valorado con su último dato conocido."""
    eventos = sorted({d for r in rs for d, _ in r["puntos"]})
    out = []
    for t in eventos:
        tot = 0.0
        for r in rs:
            v = INICIAL
            for d, x in r["puntos"]:
                if d <= t:
                    v = x
                else:
                    break
            tot += v
        out.append((t, tot))
    # un punto por hora como mucho (el último de cada hora)
    porhora = {}
    for t, v in out:
        porhora[t.strftime("%Y-%m-%d %H")] = (t, v)
    return sorted(porhora.values())


ETQ = {"si": ("ok", "Señal de compra"), "cartera": ("ok", "En cartera"), "cerca": ("warn", "Cerca"),
       "no": ("neutro", "Sin señal"), "info": ("neutro", "Info")}


def bloque_analisis(st):
    a = st.get("analisis") or {}
    filas = a.get("filas") or []
    if not filas:
        return '<div class="vacio">El análisis aparecerá en la próxima ejecución del bot.</div>'
    html = f'<p class="an-res">{esc(a.get("resumen", ""))}</p><div class="an-lista">'
    for activo, estado, texto in filas:
        cls, txt = ETQ.get(estado, ("neutro", estado))
        texto = re.sub(r"^#+\s*", "", str(texto).replace("**", ""), flags=re.M)
        if len(texto) > 320:
            cuerpo = (f'<details class="an-mas"><summary>{esc(texto[:220].rsplit(" ", 1)[0])}… <b>leer todo</b></summary>'
                      f'<div class="an-txt">{esc(texto)}</div></details>')
        else:
            cuerpo = f'<div class="an-txt">{esc(texto)}</div>'
        html += (f'<div class="an"><div class="an-cab"><b>{esc(activo)}</b>'
                 f'<span class="badge {cls}">{esc(txt)}</span></div>{cuerpo}</div>')
    upd = fecha_iso(a.get("fecha", ""))
    pie = f'<p class="an-pie">Actualizado {esc(upd.astimezone(MADRID).strftime("%d/%m %H:%M"))}</p>' if upd else ""
    return html + "</div>" + pie


CAT = {"diario": "cripto", "4h": "cripto", "acciones": "bolsa", "etf": "bolsa", "oro": "bolsa",
       "rebotes": "bolsa", "ftmo": "exp", "ia": "exp", "ia_acc": "exp"}


def nombre(r):
    b = r["bot"]
    return CORTO.get(b["id"], (b["nombre"], ""))


def clase_rent(x):
    return "pos" if x > 0.0005 else ("neg" if x < -0.0005 else "")


NOMBRE_ACTIVO = {"AAPL": "Apple", "MSFT": "Microsoft", "NVDA": "Nvidia", "AMZN": "Amazon", "GOOGL": "Google",
                 "SPY": "S&P 500", "QQQ": "Nasdaq 100", "GLD": "Oro", "ORO": "Oro", "BTC-USD": "Bitcoin",
                 "ETH-USD": "Ethereum", "SAN.MC": "Santander", "TLT": "Bonos EE.UU. 20+",
                 "EWG": "DAX (Alemania)", "USO": "Petróleo", "FXE": "Euro/dólar"}
LOGO_COL = ["#494fdf", "#e5602a", "#0f9a72", "#c98a00", "#d23f80", "#1f8f3d", "#5b6577", "#a8602a", "#0e8a9a",
            "#7b2cbf", "#0a7cd6", "#c4161c"]
NOTA_IA = {"buy": ("Comprar", "pos"), "overweight": ("Comprar algo más", "pos"), "hold": ("Mantener", "neu"),
           "underweight": ("Reducir", "neg"), "sell": ("Vender", "neg")}
MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def fecha_corta(s):
    d = fecha_iso(s)
    if not d:
        return str(s or "")[:10]
    return f"{d.day} {MESES[d.month - 1]}"


def nota_ia(texto):
    """De la nota larga de un análisis saca (etiqueta, clase, fecha, frase corta) para la fila de la empresa."""
    t = str(texto or "")
    m = re.search(r"Nota de la IA:\s*([A-Za-z]+)", t)
    etq = NOTA_IA.get(m.group(1).lower()) if m else None
    f = re.search(r"del (\d{4}-\d{2}-\d{2})", t)
    limpio = re.sub(r"^#+\s*", "", t.replace("**", ""), flags=re.M)
    e = re.search(r"Executive Summary\s*:\s*(.+)", limpio)
    frase = (e.group(1) if e else (limpio.split("\n\n", 1)[1] if m and "\n\n" in limpio else limpio)).strip()
    corte = re.search(r"^(.{40,240}?[.!?])(\s|$)", frase, flags=re.S)
    frase = corte.group(1) if corte else (frase[:220].rsplit(" ", 1)[0] + "…" if len(frase) > 230 else frase)
    return etq, (fecha_corta(f.group(1)) if f else ""), frase.replace("\n", " ")


def analisis_de(r, simbolo):
    nombre = NOMBRE_ACTIVO.get(simbolo, simbolo)
    for activo, _est, texto in ((r["st"].get("analisis") or {}).get("filas") or []):
        a = str(activo)
        if a in (simbolo, nombre) or a.startswith(simbolo + " "):
            return texto
    return None


def logo_activo(s, n=None):
    letras = re.sub(r"[^A-Za-z0-9]", "", s.split(".")[0].split("-")[0])[:4].upper() or "?"
    col = LOGO_COL[(sum(map(ord, s)) if n is None else n) % len(LOGO_COL)]
    return f'<span class="lg" style="background:{col}" aria-hidden="true">{esc(letras)}</span>', col


def rango(ent, px, stop, mon, corto=False):
    """Barra visual: precio de compra -> precio de ahora, con el stop si lo hay."""
    vals = [ent, px] + ([stop] if stop else [])
    lo, hi = min(vals), max(vals)
    if hi - lo < 1e-9:
        lo, hi = lo * 0.99, hi * 1.01
    ancho = hi - lo
    lo, hi = lo - ancho * 0.12, hi + ancho * 0.12
    X = lambda x: (x - lo) / (hi - lo) * 100
    gana = (px >= ent) != corto
    c = "pos" if gana else "neg"
    a, b = sorted([X(ent), X(px)])
    h = f'<div class="rng" role="img" aria-label="Compró a {num(ent)}, ahora {num(px)}"><span class="rf {c}" style="left:{a:.1f}%;width:{b - a:.1f}%"></span>'
    if stop:
        h += (f'<span class="rd stop" style="left:{X(stop):.1f}%"></span>'
              f'<span class="rm abajo" style="left:{X(stop):.1f}%">Stop {num(stop)}</span>')
    h += (f'<span class="rd ent" style="left:{X(ent):.1f}%"></span><span class="rm" style="left:{X(ent):.1f}%">Compró a {num(ent)}</span>'
          f'<span class="rd {c}" style="left:{X(px):.1f}%"></span>'
          f'<span class="rm abajo {c}" style="left:{X(px):.1f}%"><b>Ahora {num(px)}</b></span></div>')
    return h


def lista_posiciones(r):
    """Lo que tiene el bot, como en una app de bolsa: una fila por posición; al tocarla se abre el detalle."""
    b = r["bot"]
    mon = b.get("moneda", "USDT")
    if not r["posiciones"]:
        return '<div class="vacio">Ahora no tiene nada: todo en liquidez, esperando una señal para comprar.</div>'
    filas = []
    for s, p in r["posiciones"].items():
        ent, stop, uds = fnum(p.get("entry")), fnum(p.get("stop")), fnum(p.get("units"))
        px = fnum(r["precios"].get(s), ent)
        corto = uds < 0
        res = (px / ent - 1) * (-1 if corto else 1) if ent else 0
        valor = abs(uds * px)
        filas.append(dict(s=s, ent=ent, stop=stop, uds=uds, px=px, corto=corto, res=res, valor=valor,
                          gan=abs(uds) * (px - ent) * (-1 if corto else 1), coste=abs(uds * ent), p=p))
    filas.sort(key=lambda f: -f["valor"])
    invertido = sum(f["valor"] for f in filas)
    liq = max(fnum(r["st"].get("cash")), 0.0)
    apalancado = invertido + liq > r["actual"] * 1.02   # cuentas con cortos o apalancamiento (p. ej. FTMO)
    total = max(invertido if apalancado else r["actual"], 1e-9)
    if apalancado:
        liq = 0.0
    barra, leyenda, out = "", "", ""
    for n, f in enumerate(filas):
        s = f["s"]
        nom = NOMBRE_ACTIVO.get(s, s)
        lg, col = logo_activo(s, n)
        peso = f["valor"] / total
        barra += f'<i style="flex:{f["valor"]:.4f};background:{col}" title="{esc(nom)} {pct(peso, False, 0)}"></i>'
        leyenda += f'<span><i style="background:{col}"></i>{esc(nom)} {pct(peso, False, 0)}</span>'
        if f["stop"]:
            asegurado = (f["stop"] >= f["ent"]) != f["corto"]
            sub = "stop asegurado ✓" if asegurado else f"stop {num(f['stop'])}"
        else:
            sub = f"{num(abs(f['uds']))} uds."
        sub += f" · desde {fecha_corta(f['p'].get('time'))}"
        cls = "pos" if f["res"] >= 0 else "neg"
        texto = analisis_de(r, s)
        ia = ""
        if texto or f["p"].get("motivo"):
            etq, cuando, frase = nota_ia(texto) if texto else (None, "", "")
            tag = f'<span class="tag {etq[1]}">{esc(etq[0])}</span>' if etq else ""
            tit = (f"Opinión de la IA{' (' + cuando + ')' if cuando else ''}" if etq else "Por qué la tiene")
            frase = frase or str(f["p"].get("motivo", ""))
            ia = f'<div class="pz-ia"><div class="pz-iat">{tit}{tag}</div>{esc(frase)}</div>'
        out += f"""<details class="pz" data-s="{esc(s)}"><summary>{lg}<span class="pz-n"><b>{esc(nom)}{' <small class="inl">corto</small>' if f["corto"] else ''}</b><small>{esc(sub)}</small></span>
<span class="pz-v"><b>{eur(f["valor"])} {esc(mon)}</b><span class="pl {cls}">{pct(f["res"])}</span></span></summary>
<div class="pz-d">{rango(f["ent"], f["px"], f["stop"], mon, f["corto"])}
<div class="pz-g"><div><span>Invertido</span><b>{eur(f["coste"])} {esc(mon)}</b></div><div><span>{'Ganado' if f["gan"] >= 0 else 'Perdido'}</span><b class="{cls}">{'+' if f["gan"] >= 0 else '−'}{eur(abs(f["gan"]))} {esc(mon)}</b></div><div><span>Peso</span><b>{pct(peso, False, 0)}</b></div></div>{ia}</div></details>"""
    if liq > 0.005:
        barra += f'<i style="flex:{liq:.4f};background:var(--line3)" title="Liquidez {pct(liq / total, False, 0)}"></i>'
        leyenda += f'<span><i style="background:var(--line3)"></i>Liquidez {pct(liq / total, False, 0)} · {eur(liq)} {esc(mon)}</span>'
    nota = '<p class="rep-nota">Reparto de lo que tiene abierto (cuenta con apalancamiento y cortos).</p>' if apalancado else ""
    return (f'{nota}<div class="rep" aria-hidden="true">{barra}</div><div class="rep-ley">{leyenda}</div>'
            f'<div class="pzs">{out}</div><p class="pz-ayuda">Toca una fila para ver a cuánto compró, el precio de ahora y el stop.</p>')


def bloque_fondo(r):
    """Bot frente al fondo indexado (si el bot lo apunta en su capital_*.csv): barras de rentabilidad."""
    filas = read_csv(r["bot"]["capital"])
    if not filas or not filas[-1].get("fondo_mundial"):
        return ""
    ini = r["bot"].get("inicial", INICIAL)

    def ultimo(k):
        v = [fnum(f.get(k)) for f in filas if f.get(k) not in (None, "")]
        return v[-1] if v else None
    datos = [(n, ultimo(k)) for n, k in (("Este bot", "capital"), ("Fondo MSCI World", "fondo_mundial"),
                                         ("Las 100 empresas", "comprar_las_100"))]
    datos = [(n, (r["actual"] if n == "Este bot" else v) / ini - 1) for n, v in datos if v is not None]
    tope = max([abs(x) for _, x in datos] + [0.001])
    bot, fondo = datos[0][1], dict(datos).get("Fondo MSCI World", 0.0)
    if abs(bot - fondo) < 0.0005:
        veredicto = '<span class="neu">Empatados</span>'
    else:
        veredicto = '<span class="pos">Va ganando ✓</span>' if bot > fondo else '<span class="neg">Va por detrás</span>'
    barras = ""
    for i, (n, x) in enumerate(datos):
        barras += (f'<div class="vr"><span>{n}</span><span class="vb"><i class="{"yo" if i == 0 else ""}" '
                   f'style="width:{max(abs(x) / tope * 100, 2):.0f}%"></i></span><b class="{clase_rent(x)}">{pct(x)}</b></div>')
    return f'<div class="vs"><div class="vs-t">Meta: ganar al fondo MSCI World{veredicto}</div>{barras}</div>'


def hoy_cambio(r):
    """Cuánto ha ganado o perdido hoy (desde el último dato de ayer, hora de Madrid)."""
    hoy0 = datetime.now(MADRID).replace(hour=0, minute=0, second=0, microsecond=0)
    antes = [v for d, v in r["puntos"] if d < hoy0]
    return r["actual"] - antes[-1] if antes and len(r["puntos"]) > 1 else None


def ficha(i, r):
    """Detalle de un bot (se muestra el que eliges en las tarjetas, la lista o el buscador)."""
    b = r["bot"]
    corto, mercado = nombre(r)
    mon = b.get("moneda", "USDT")
    cls, ico, txt, expl = estado(r)
    ini = b.get("inicial", INICIAL)
    if r["ops"]:
        filas = ""
        for o in reversed(r["ops"][-12:]):
            bf = fnum(o.get("beneficio"))
            filas += (f"<tr><td><b>{esc(o.get('simbolo', ''))}</b></td><td>{esc(str(o.get('entrada', ''))[:16])}</td>"
                      f"<td>{esc(str(o.get('salida', ''))[:16])}</td><td class='num {'pos' if bf > 0 else 'neg'}'>{bf:+.2f}</td>"
                      f"<td>{esc(o.get('motivo', ''))}</td></tr>")
        ops = (f"<div class='tabla'><table><thead><tr><th>{esc(b.get('activo', 'Moneda'))}</th><th>Entrada</th><th>Salida</th>"
               f"<th class='num'>Resultado</th><th>Motivo</th></tr></thead><tbody>{filas}</tbody></table></div>")
    else:
        ops = '<div class="vacio">Todavía no ha cerrado ninguna operación.</div>'
    reg = esc("\n".join(r["registro"])) or "Sin registro todavía."
    color = clase_rent(r["rent"])
    datos = esc(json.dumps(serie_json(r["puntos"])))
    dif = r["actual"] - ini
    hoy = hoy_cambio(r)
    pills = (f'<span class="pl {color or "neu"}">{pct(r["rent"], True, 2)}</span>'
             f'<span class="pl neu">{"+" if dif >= 0 else "−"}{eur(abs(dif))} {esc(mon)} desde el inicio</span>')
    if hoy is not None:
        pills += f'<span class="pl neu">hoy {"+" if hoy >= 0 else "−"}{eur(abs(hoy))} {esc(mon)}</span>'
    n_pos = len(r["posiciones"])
    return f"""
<section class="det" id="bot-{esc(b['id'])}" data-i="{i}" hidden aria-label="Detalle de {esc(corto)}">
  <button type="button" class="volver">‹ Todos los bots</button>
  <div class="det-cab">
    <div><h3><span class="sw s{i + 1}"></span>{esc(corto)} <small>{esc(mercado)}</small></h3>
      <div class="det-val {color}">{eur(r["actual"])} <small>{esc(mon)}</small></div>
      <div class="pls">{pills}</div></div>
    <div class="det-nav"><span class="badge {cls}" title="{esc(expl)}"><span aria-hidden="true">{ico}</span> {esc(txt)}</span>
      <button type="button" class="ib prev" aria-label="Bot anterior" title="Bot anterior (←)">‹</button>
      <button type="button" class="ib next" aria-label="Bot siguiente" title="Bot siguiente (→)">›</button></div>
  </div>
  <div class="det-grid">
    <div class="det-l">
      <div class="graf" data-pts="{datos}" data-s="{i + 1}" data-m="{esc(mon)}" role="img" aria-label="Evolución del capital de {esc(corto)}"></div>
      <div class="per mini-per" role="group" aria-label="Periodo del gráfico">
        <button type="button" data-d="7">7d</button><button type="button" data-d="30">1M</button><button type="button" data-d="0" aria-pressed="true">Todo</button></div>
      {bloque_fondo(r)}
    </div>
    <div class="det-r">
      <div class="dtabs" role="tablist" aria-label="Secciones del bot">
        <button type="button" role="tab" data-dt="tiene">Cartera{f' <small>{n_pos}</small>' if n_pos else ''}</button>
        <button type="button" role="tab" data-dt="mov">Historial</button>
        <button type="button" role="tab" data-dt="porque">Por qué</button>
        <button type="button" role="tab" data-dt="info">Info</button></div>
      <div class="dtp" data-dt="tiene">{lista_posiciones(r)}</div>
      <div class="dtp" data-dt="mov" hidden>{ops}</div>
      <div class="dtp" data-dt="porque" hidden>{bloque_analisis(r["st"])}</div>
      <div class="dtp" data-dt="info" hidden>
        <p class="desc">{esc(b["esperado"])}</p>
        <div class="kpis">
          <div class="kpi"><span>Peor caída</span><b>{pct(r["dd"]) if r["dd"] < -0.0005 else "0,0 %"}</b><em>límite {pct(b["dd"], True, 0)}</em></div>
          <div class="kpi"><span>Esperado</span><b>{pct(r["esperado"])}</b><em>{pct(b["ret_anual"], False, 0)}/año</em></div>
          <div class="kpi"><span>Operaciones</span><b>{r["n_ops"]}</b><em>aciertos {pct(r["aciertos"], False, 0) if r["aciertos"] is not None else "—"}</em></div>
          <div class="kpi"><span>Liquidez</span><b>{eur(fnum(r["st"].get("cash"), ini))}</b><em>{n_pos} posiciones</em></div>
        </div>
        <details class="log"><summary>Registro del bot · funcionando desde {esc(r["inicio"].astimezone(MADRID).strftime("%d/%m/%Y"))}
          · última vela {esc(r["ultima"])}</summary><pre>{reg}</pre></details>
      </div>
    </div>
  </div>
</section>"""


def tarjeta(i, r):
    b = r["bot"]
    corto, mercado = nombre(r)
    datos = esc(json.dumps(serie_json(r["puntos"])))
    return (f'<button type="button" class="card" data-i="{i}" style="--c:var(--s{i + 1})" aria-label="Ver {esc(corto)}">'
            f'<span class="ct"><span>{esc(corto)}</span><span class="pill">{pct(r["rent"], True, 2)}</span></span>'
            f'<span class="cv">{eur(r["actual"])} <small>{esc(b.get("moneda", "USDT"))}</small></span>'
            f'<span class="cs spark" data-pts="{datos}" data-blanco="1"></span>'
            f'<span class="cf">{esc(mercado)}</span></button>')


ICONO_BOT = {"diario": "₿", "4h": "₿", "acciones": "€", "etf": "◎", "oro": "Au", "rebotes": "↺", "ftmo": "F",
             "ia": "IA", "ia_acc": "IA", "ia_san": "SAN", "ia_30": "30"}


def fila_bot(i, r):
    """Fila de la lista de bots: icono, nombre, posiciones abiertas, mini gráfico, valor y %."""
    b = r["bot"]
    corto, mercado = nombre(r)
    cls, ico, txt, expl = estado(r)
    datos = esc(json.dumps(serie_json(r["puntos"])))
    color = clase_rent(r["rent"])
    mon = b.get("moneda", "USDT")
    n = len(r["posiciones"])
    chips = f'<span class="mini-c">{n} abierta{"s" if n != 1 else ""}</span>' if n else '<span class="mini-c off">en liquidez</span>'
    if not b.get("experimento"):
        chips += f'<span class="badge {cls}" title="{esc(expl)}">{esc(txt)}</span>'
    cat = "exp" if b.get("experimento") else CAT.get(b["id"], "bolsa")
    return (f'<button type="button" class="is" data-i="{i}" data-cat="{cat}" data-verde="{1 if r["rent"] > 0.0005 else 0}" '
            f'aria-label="Ver {esc(corto)}">'
            f'<span class="bi" style="background:var(--s{i + 1})" aria-hidden="true">{esc(ICONO_BOT.get(b["id"], corto[:2]))}</span>'
            f'<span class="nm"><b>{esc(corto)}</b><small>{esc(mercado.replace(" · no cuenta", ""))}</small><span class="chs">{chips}</span></span>'
            f'<span class="spark" data-pts="{datos}" data-c="{color or "neu"}"></span>'
            f'<span class="vv"><b>{eur(r["actual"])} {esc(mon)}</b><span class="pl {color or "neu"}">{pct(r["rent"], True, 2)}</span></span>'
            f'<span class="chev" aria-hidden="true">›</span></button>')


def cuando(s):
    """Fecha de una operación -> (datetime para ordenar, texto en hora de Madrid). Sin hora = cierre de ese día."""
    s = str(s or "").strip()
    d = fecha_iso(s)
    if not d:
        return None, s
    if len(s) <= 10:  # solo fecha (bots diarios/mensuales): opera al cierre de ese día
        return d.replace(hour=22), d.strftime("%d/%m/%Y")
    return d, d.astimezone(MADRID).strftime("%d/%m/%Y %H:%M")


def eventos_bot(i, r):
    """Compras y ventas de un bot: entradas y salidas de las operaciones cerradas y entradas de las abiertas."""
    b = r["bot"]
    mon = b.get("moneda", "USDT")
    ev = []
    for o in r["ops"]:
        sim = str(o.get("simbolo", ""))
        corto = "corto" in sim.lower() or fnum(o.get("units"), 1) < 0
        pe, ps, bf = fnum(o.get("precio_entrada")), fnum(o.get("precio_salida")), fnum(o.get("beneficio"))
        t, txt = cuando(o.get("entrada"))
        if t:
            ev.append(dict(t=t, f=txt, i=i, tipo="Abre corto" if corto else "Compra", cls="compra", activo=sim,
                           precio=pe, det="Señal de entrada", res=None, mon=mon))
        t, txt = cuando(o.get("salida"))
        if t:
            r_pct = ((ps / pe - 1) * (-1 if corto else 1)) if pe and ps else None
            ev.append(dict(t=t, f=txt, i=i, tipo="Cierra corto" if corto else "Venta", cls="venta", activo=sim,
                           precio=ps, det=o.get("motivo", ""), res=bf, rpct=r_pct, mon=mon))
    for s, p in (r["posiciones"] or {}).items():
        t, txt = cuando(p.get("time"))
        if not t:
            continue
        uds, ent = fnum(p.get("units")), fnum(p.get("entry"))
        px = fnum(r["precios"].get(s), ent)
        res = (px / ent - 1) * (1 if uds >= 0 else -1) if ent else 0
        ev.append(dict(t=t, f=txt, i=i, tipo="Abre corto" if uds < 0 else "Compra", cls="compra", activo=s,
                       precio=ent, det=f"Sigue abierta · ahora {num(px)} ({pct(res)}) · valor {eur(abs(uds * px))} {mon}",
                       res=None, mon=mon, abierta=True))
    ev.sort(key=lambda e: e["t"])
    return ev[-40:]




CORTO_TAG = " <small class='inl'>corto</small>"


def historial(todos, ahora):
    """Caja con pestañas: últimos movimientos (con filtro por bot), posiciones abiertas y qué ha cambiado en 24 h."""
    ev = sorted((e for i, r in enumerate(todos) for e in eventos_bot(i, r)), key=lambda e: e["t"], reverse=True)
    # --- qué ha cambiado en las últimas 24 h, bot a bot ---
    hace24 = ahora - timedelta(hours=24)
    cambios = ""
    for i, r in enumerate(todos):
        b = r["bot"]
        corto, _ = nombre(r)
        antes = r["puntos"][0][1] if r["puntos"] else r["actual"]
        for d, v in r["puntos"]:
            if d <= hace24:
                antes = v
        dif = r["actual"] - antes
        recientes = [e for e in ev if e["i"] == i and e["t"] >= hace24]
        if recientes:
            n_c = sum(1 for e in recientes if e["cls"] == "compra")
            n_v = len(recientes) - n_c
            partes = ([f"{n_c} compra{'s' if n_c != 1 else ''}"] if n_c else []) + ([f"{n_v} venta{'s' if n_v != 1 else ''}"] if n_v else [])
            porque = "Ha operado: " + " y ".join(partes) + f" (última: {recientes[0]['tipo'].lower()} de {recientes[0]['activo']})"
        elif r["posiciones"]:
            porque = "No ha operado. Se mueve porque cambia el precio de lo que tiene: " + ", ".join(list(r["posiciones"])[:6])
        else:
            porque = "No ha operado y está en liquidez: no cambia."
        clsd = "pos" if dif > 0.005 else "neg" if dif < -0.005 else ""
        cambios += (f'<div class="tx" data-bot="{i}"><span class="ic" style="--c:var(--s{i + 1})">{esc(corto[:2])}</span>'
                    f'<span><b>{esc(corto)}</b><small>{esc(porque)}</small></span>'
                    f'<span class="am {clsd}">{"+" if dif > 0.005 else "−" if dif < -0.005 else ""}{eur(abs(dif))} '
                    f'<small>{esc(b.get("moneda", "USDT"))}</small></span></div>')
    # --- movimientos ---
    filas = ""
    for e in ev:
        corto, _ = nombre(todos[e["i"]])
        if e["res"] is not None:
            rc = "pos" if e["res"] > 0 else "neg" if e["res"] < 0 else ""
            res = (f'<span class="am {rc}">{e["res"]:+.2f} {esc(e["mon"])}'
                   + (f'<small>{pct(e["rpct"])}</small>' if e.get("rpct") is not None else "") + "</span>")
        else:
            res = f'<span class="am">{num(e["precio"]) if e["precio"] else "—"}<small>{"abierta" if e.get("abierta") else "precio"}</small></span>'
        filas += (f'<div class="tx" data-bot="{e["i"]}" data-q="{esc((corto + " " + e["activo"] + " " + e["tipo"]).lower())}">'
                  f'<span class="ic" style="--c:var(--s{e["i"] + 1})">{esc(e["activo"][:2])}</span>'
                  f'<span><b><span class="op {e["cls"]}">{esc(e["tipo"])}</span> {esc(e["activo"])}</b>'
                  f'<small>{esc(corto)} · {esc(e["f"])} · {esc(e["det"])}</small></span>{res}</div>')
    if not filas:
        filas = '<div class="vacio">Todavía no hay operaciones.</div>'
    filtros = '<button type="button" class="fil" data-f="todos" aria-pressed="true">Todos</button>' + "".join(
        f'<button type="button" class="fil" data-f="{i}" aria-pressed="false"><span class="sw s{i + 1}"></span>'
        f'{esc(nombre(r)[0])}</button>' for i, r in enumerate(todos))
    # --- posiciones abiertas de todos los bots ---
    abiertas = ""
    for i, r in enumerate(todos):
        corto, _ = nombre(r)
        mon = r["bot"].get("moneda", "USDT")
        for s, p in (r["posiciones"] or {}).items():
            uds, ent = fnum(p.get("units")), fnum(p.get("entry"))
            px = fnum(r["precios"].get(s), ent)
            res = (px / ent - 1) * (1 if uds >= 0 else -1) if ent else 0
            abiertas += (f'<div class="tx" data-bot="{i}"><span class="ic" style="--c:var(--s{i + 1})">{esc(s[:2])}</span>'
                         f'<span><b>{esc(s)}{CORTO_TAG if uds < 0 else ""}</b>'
                         f'<small>{esc(corto)} · desde {esc(str(p.get("time", ""))[:16])} · entrada {num(ent)} · ahora {num(px)}</small></span>'
                         f'<span class="am {"pos" if res >= 0 else "neg"}">{pct(res)}<small>{eur(abs(uds * px))} {esc(mon)}</small></span></div>')
    if not abiertas:
        abiertas = '<div class="vacio">Ningún bot tiene posiciones abiertas.</div>'
    return f"""<section class="box hist" id="historial" aria-label="Operaciones">
  <div class="bh" role="tablist">
    <button type="button" role="tab" data-tab="mov" aria-selected="true">Últimos movimientos</button>
    <button type="button" role="tab" data-tab="abi" aria-selected="false">Abiertas</button>
    <button type="button" role="tab" data-tab="cam" aria-selected="false">Cambios 24 h</button></div>
  <div class="tabp" data-tab="mov">
    <div class="filtros" role="group" aria-label="Filtrar por bot">{filtros}</div>
    <div class="feed">{filas}</div>
    <button type="button" class="chip mas" id="ver-mas">Ver más</button>
    <p class="nota">“Compra” y “Venta” son entradas y salidas del bot; una venta muestra lo ganado o perdido. Hora de España.</p>
  </div>
  <div class="tabp" data-tab="abi" hidden><div class="feed">{abiertas}</div></div>
  <div class="tabp" data-tab="cam" hidden><div class="feed">{cambios}</div>
    <p class="nota">Si el valor de un bot cambia sin operaciones nuevas, es porque se mueve el precio de lo que tiene comprado.</p></div>
</section>"""


CSS = """
/* Diseño: mezcla de tres DESIGN.md de github.com/VoltAgent/awesome-design-md
   - Revolut: número grande, tarjetas con degradado, botones píldora, morado #494fdf
   - Binance: cinta de precios, verde/rojo de trading, gráfico de detalle con pestañas
   - Linear:  menú lateral, lista densa con etiquetas, buscador Ctrl+K y atajos de teclado */
:root{color-scheme:dark;
--bg:#000;--side:#08090a;--card:#0f1011;--card2:#141516;--card3:#1b1c1f;--ink:#f7f8f8;--ink2:#d0d6e0;--ink3:#8a8f98;--ink4:#62666d;
--line:#1d1f23;--line2:#23252a;--line3:#34343a;--chip:#16181a;
--s1:#6f74f5;--s2:#ff7a45;--s3:#19b98a;--s4:#f0b400;--s5:#ec5f9c;--s6:#2fb551;--s7:#8f9bb3;--s8:#d9894a;--s9:#2bb3c4;--s10:#b07cff;--s11:#ff5d73;--tot:#8f94ff;
--pos:#0ecb81;--neg:#f6465d;--ok-bg:rgba(14,203,129,.14);--ok:#4fe0a6;--warn-bg:rgba(240,180,0,.14);--warn:#f2c661;
--crit-bg:rgba(246,70,93,.15);--crit:#ff8a98;--neu-bg:rgba(138,143,152,.14);--neu:#c3c8d0;--accent:#7f84ff;--accent-bg:rgba(127,132,255,.16);
--white:#fff;--on-white:#000;--shadow:0 14px 30px rgba(0,0,0,.5);--card-ink:#fff}
@media (prefers-color-scheme:light){:root:not([data-theme="dark"]){color-scheme:light;
--bg:#f4f4f6;--side:#fbfbfc;--card:#fff;--card2:#f6f7f8;--card3:#eef0f2;--ink:#0d0e10;--ink2:#3a3d44;--ink3:#61656e;--ink4:#8a8f98;
--line:#e4e5e9;--line2:#e9eaee;--line3:#d3d5db;--chip:#ececf0;
--s1:#494fdf;--s2:#e5602a;--s3:#0f9a72;--s4:#c98a00;--s5:#d23f80;--s6:#1f8f3d;--s7:#5b6577;--s8:#a8602a;--s9:#0e8a9a;--s10:#7b2cbf;--s11:#c4162a;--tot:#494fdf;
--pos:#078a55;--neg:#d6283f;--ok-bg:#e1f5ec;--ok:#05663f;--warn-bg:#fff2d2;--warn:#7a5200;--crit-bg:#fde3e6;--crit:#a3182b;
--neu-bg:#ececf0;--neu:#3a3d44;--accent:#494fdf;--accent-bg:rgba(73,79,223,.12);--white:#0d0e10;--on-white:#fff;--shadow:0 10px 24px rgba(20,22,40,.14)}}
:root[data-theme="light"]{color-scheme:light;
--bg:#f4f4f6;--side:#fbfbfc;--card:#fff;--card2:#f6f7f8;--card3:#eef0f2;--ink:#0d0e10;--ink2:#3a3d44;--ink3:#61656e;--ink4:#8a8f98;
--line:#e4e5e9;--line2:#e9eaee;--line3:#d3d5db;--chip:#ececf0;
--s1:#494fdf;--s2:#e5602a;--s3:#0f9a72;--s4:#c98a00;--s5:#d23f80;--s6:#1f8f3d;--s7:#5b6577;--s8:#a8602a;--s9:#0e8a9a;--s10:#7b2cbf;--s11:#c4162a;--tot:#494fdf;
--pos:#078a55;--neg:#d6283f;--ok-bg:#e1f5ec;--ok:#05663f;--warn-bg:#fff2d2;--warn:#7a5200;--crit-bg:#fde3e6;--crit:#a3182b;
--neu-bg:#ececf0;--neu:#3a3d44;--accent:#494fdf;--accent-bg:rgba(73,79,223,.12);--white:#0d0e10;--on-white:#fff;--shadow:0 10px 24px rgba(20,22,40,.14)}
*{box-sizing:border-box}
html{background:var(--bg);-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 Inter,"Segoe UI",system-ui,-apple-system,Roboto,sans-serif;
  font-feature-settings:"ss03","cv11";-webkit-font-smoothing:antialiased}
button{font:inherit;color:inherit}
.app{display:grid;grid-template-columns:236px minmax(0,1fr);min-height:100vh}
.num,.kpi b,.am,.pc,.cv,.grande,td.num{font-variant-numeric:tabular-nums}
/* ---- menú lateral (Linear) ---- */
.sb{background:var(--side);border-right:1px solid var(--line);padding:14px 10px}
.sb-in{position:sticky;top:14px}
.ws{display:flex;gap:9px;align-items:center;font-weight:700;font-size:16px;padding:4px 8px 14px}
.logo{width:26px;height:26px;border-radius:8px;background:linear-gradient(135deg,#494fdf,#8a3ffc);display:grid;place-items:center;flex:none}
.logo svg{width:16px;height:16px}
.srch{width:100%;border:1px solid var(--line2);background:transparent;border-radius:8px;padding:7px 10px;color:var(--ink3);display:flex;
  justify-content:space-between;align-items:center;margin-bottom:10px;font-size:13px;cursor:pointer;text-align:left}
.srch:hover{border-color:var(--line3);color:var(--ink2)}
kbd,.k{font-family:inherit;font-size:11px;color:var(--ink3);border:1px solid var(--line3);border-radius:4px;padding:0 5px;white-space:nowrap}
.lab{color:var(--ink4);font-size:11.5px;font-weight:600;padding:12px 8px 4px}
.ni{display:flex;width:100%;align-items:center;gap:9px;padding:5px 8px;border-radius:6px;color:var(--ink2);font-size:13px;
  border:0;background:transparent;cursor:pointer;text-align:left;text-decoration:none}
.ni:hover{background:var(--card2);color:var(--ink)}.ni.on{background:var(--card3);color:var(--ink)}
.ni .k{margin-left:auto}.ni .v{margin-left:auto;font-weight:600;font-size:12px}
.ni.atajo{cursor:default;color:var(--ink3)}.ni.atajo:hover{background:transparent;color:var(--ink3)}
/* ---- barra superior y cinta (Binance) ---- */
.top{display:flex;align-items:center;gap:8px;padding:12px 32px;flex-wrap:wrap}
.miga{color:var(--ink3)}.miga b{color:var(--ink);font-weight:600}
.top .r{margin-left:auto;display:flex;gap:8px;flex-wrap:wrap}
.chip{display:inline-flex;align-items:center;border:0;border-radius:999px;padding:6px 13px;background:var(--chip);color:var(--ink2);font-size:13px;cursor:default}
button.chip{cursor:pointer}button.chip:hover{color:var(--ink)}
.chip.w{background:var(--white);color:var(--on-white);font-weight:700}
.chip.solo-movil{display:none}
.vivo{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--pos);margin-right:7px;box-shadow:0 0 0 3px color-mix(in srgb,var(--pos) 25%,transparent)}
.cinta{overflow:hidden;white-space:nowrap;border-top:1px solid var(--line);border-bottom:1px solid var(--line);padding:9px 0;font-size:13px;color:var(--ink3)}
.cinta-in{display:inline-block;animation:cinta 60s linear infinite}
.cinta:hover .cinta-in{animation-play-state:paused}
@keyframes cinta{to{transform:translateX(-50%)}}
@media (prefers-reduced-motion:reduce){.cinta-in{animation:none}}
.cinta button{all:unset;cursor:pointer;margin:0 20px;display:inline-flex;align-items:center;gap:7px}
.cinta b{color:var(--ink);font-weight:600}.cinta em{font-style:normal;font-weight:600}
.cinta button:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
main{min-width:0;overflow-x:clip}
.aviso{margin:14px 32px 0;padding:10px 14px;border-radius:12px;background:var(--warn-bg);color:var(--warn)}
/* ---- cabecera con el número grande (Revolut) ---- */
.hero{display:grid;grid-template-columns:minmax(300px,360px) minmax(0,1fr);gap:24px;padding:24px 32px 6px;align-items:start}
.hero .lab2{color:var(--ink3);font-size:15px}
.grande{font-family:"DM Sans",Inter,sans-serif;font-size:84px;font-weight:700;letter-spacing:-4px;margin:2px 0 8px;line-height:1;white-space:nowrap}
.grande span{font-size:36px;letter-spacing:-1px;color:var(--ink3)}
.delta{display:inline-block;border-radius:999px;padding:5px 13px;font-weight:700;font-size:14px;background:var(--neu-bg);color:var(--neu)}
.delta.pos{background:var(--ok-bg);color:var(--pos)}.delta.neg{background:var(--crit-bg);color:var(--neg)}
.mini{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:16px}
.mini div{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:9px 12px}
.mini span{display:block;color:var(--ink3);font-size:12px}.mini b{font-size:18px}
.graf-cab{display:flex;justify-content:space-between;gap:10px;align-items:flex-start;flex-wrap:wrap;margin-bottom:4px}
.per{display:flex;gap:6px;flex:none}
.per button{border:0;border-radius:999px;padding:5px 13px;background:var(--chip);color:var(--ink3);font-size:13px;cursor:pointer}
.per button[aria-pressed="true"]{background:var(--white);color:var(--on-white);font-weight:600}
.leyenda{display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:var(--ink2)}
.leyenda button{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:6px;padding:2px 4px;border-radius:6px}
.leyenda button[aria-pressed="false"]{opacity:.35}
.leyenda button:focus-visible{outline:2px solid var(--accent)}
.sw{display:inline-block;width:10px;height:10px;border-radius:3px;flex:none;vertical-align:middle;margin-right:8px}
.sw.s1{background:var(--s1)}.sw.s2{background:var(--s2)}.sw.s3{background:var(--s3)}.sw.s4{background:var(--s4)}.sw.s5{background:var(--s5)}.sw.s6{background:var(--s6)}.sw.s7{background:var(--s7)}.sw.s8{background:var(--s8)}.sw.s9{background:var(--s9)}.sw.s10{background:var(--s10)}.sw.s11{background:var(--s11)}
.sw.tot{background:var(--tot);height:3px;width:14px;border-radius:2px}
.leyenda .sw{margin:0}
/* ---- secciones ---- */
.sec{padding:22px 32px 0}
h2{font-family:"DM Sans",Inter,sans-serif;font-size:24px;letter-spacing:-.8px;margin:0 0 12px;display:flex;justify-content:space-between;align-items:baseline;gap:8px;flex-wrap:wrap}
h2 small{font-family:Inter,sans-serif;font-size:12.5px;color:var(--ink3);font-weight:500;letter-spacing:0}
/* ---- tarjetas de bots (Revolut) ---- */
.cards{display:flex;gap:14px;overflow-x:auto;padding:6px 4px 14px;scroll-snap-type:x mandatory;scrollbar-width:thin}
.card{flex:none;width:224px;height:152px;border:0;border-radius:20px;padding:15px;display:flex;flex-direction:column;text-align:left;cursor:pointer;
  color:var(--card-ink,#fff);background:linear-gradient(135deg,var(--c),color-mix(in srgb,var(--c) 40%,#120f2e));box-shadow:var(--shadow);
  opacity:.8;transition:transform .15s,opacity .15s;scroll-snap-align:start}
.card:hover{opacity:1;transform:translateY(-2px)}
.card.on{opacity:1;outline:3px solid var(--white);outline-offset:3px;transform:translateY(-3px)}
.card:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.ct{display:flex;justify-content:space-between;gap:6px;font-weight:700;font-size:14px;color:#fff}
.pill{background:rgba(255,255,255,.22);border-radius:999px;padding:1px 8px;font-size:12px;white-space:nowrap}
.cv{font-family:"DM Sans",Inter,sans-serif;font-size:26px;font-weight:700;letter-spacing:-1px;margin-top:4px;color:#fff}
.cv small{font-size:13px;letter-spacing:0;opacity:.75}
.cs{margin-top:auto;height:36px;display:block}.cs svg{width:100%;height:36px;display:block}
.cf{font-size:12px;color:rgba(255,255,255,.85);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
/* ---- detalle del bot (Binance) ---- */
.det{margin:6px 32px 0;background:var(--card);border:1px solid var(--line);border-radius:16px;padding:18px 20px}
.det-cab{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;flex-wrap:wrap}
.det h3{margin:0;font-size:17px;display:flex;align-items:center;flex-wrap:wrap;gap:0 8px}
.det h3 small{color:var(--ink3);font-weight:400;font-size:13px}
.det-val{font-family:"DM Sans",Inter,sans-serif;font-size:32px;font-weight:700;letter-spacing:-1px}
.det-val small{font-size:15px;color:var(--ink3);letter-spacing:0}.det-val em{font-style:normal;font-size:16px;letter-spacing:0}
.det-val.pos em{color:var(--pos)}.det-val.neg em{color:var(--neg)}
.det-nav{display:flex;gap:8px;align-items:center}
.ib{width:34px;height:34px;border-radius:10px;border:1px solid var(--line3);background:var(--card2);cursor:pointer;font-size:18px;line-height:1}
.ib:hover{border-color:var(--accent)}
.desc{color:var(--ink2);font-size:13px;margin:8px 0 12px}
.det-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:22px;margin-top:8px}
.det-l .per{justify-content:flex-end;margin-bottom:4px}
.det-l .per button{padding:3px 11px;border-radius:7px}
h4{font-size:14px;font-weight:600;margin:16px 0 8px}.det-r h4:first-child{margin-top:0}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:10px}
.kpi{background:var(--card2);border:1px solid var(--line2);border-radius:12px;padding:8px 10px}
.kpi span{display:block;color:var(--ink3);font-size:12px}.kpi b{font-size:16px}
.kpi em{display:block;font-style:normal;font-size:11.5px;color:var(--ink3)}
.an-res{color:var(--ink2);font-size:13px;margin:0 0 10px}
.an-lista{display:flex;flex-direction:column;gap:8px}
.det-r .an-lista{max-height:none}
.an{border:1px solid var(--line2);border-radius:10px;padding:9px 12px;background:var(--card2)}
.an-cab{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:4px;font-size:14px}
.an-txt{font-size:13px;color:var(--ink2);white-space:pre-line;overflow-wrap:anywhere}
.pls{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.pl{display:inline-block;border-radius:999px;padding:2px 9px;font-weight:700;font-size:12.5px;white-space:nowrap}
.pl.pos{background:var(--ok-bg)}.pl.neg{background:var(--crit-bg)}.pl.neu{background:var(--chip);color:var(--ink2);font-weight:600}
.det-l .graf{margin-top:6px}.det-l .per{justify-content:center;margin:6px 0 0}
.dtabs{display:flex;background:var(--chip);border-radius:12px;padding:3px;gap:2px;margin-bottom:12px}
.dtabs button{flex:1;min-width:0;border:0;background:none;color:var(--ink3);font:600 13px/1.2 inherit;padding:8px 4px;border-radius:9px;cursor:pointer;white-space:nowrap}
.dtabs button small{font-weight:700;font-size:11px;background:var(--line3);color:var(--ink);border-radius:999px;padding:0 6px;margin-left:2px}
.dtabs button[aria-selected="true"]{background:var(--card);color:var(--ink);box-shadow:0 1px 3px rgba(0,0,0,.15)}
.rep{display:flex;height:10px;border-radius:5px;overflow:hidden;gap:2px;margin:2px 0 6px}.rep i{min-width:3px}
.rep-ley{display:flex;flex-wrap:wrap;gap:3px 12px;font-size:11.5px;color:var(--ink3);margin-bottom:10px}
.rep-ley i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:5px}
.pzs{border:1px solid var(--line2);border-radius:14px;overflow:hidden;background:var(--card)}
.pz{border-bottom:1px solid var(--line2)}.pz:last-child{border-bottom:0}
.pz summary{display:flex;align-items:center;gap:11px;padding:11px 12px;cursor:pointer;list-style:none}
.pz summary::-webkit-details-marker{display:none}.pz summary:hover{background:var(--card2)}
.pz[open] summary{background:var(--card2)}
.lg{width:38px;height:38px;border-radius:50%;color:#fff;font-weight:700;font-size:10.5px;display:grid;place-items:center;flex:none;letter-spacing:-.2px}
.pz-n{flex:1;min-width:0}.pz-n b{display:block;font-size:15px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pz-n small{color:var(--ink3);font-size:12px}.pz-n small.inl{display:inline;font-weight:500}
.pz-v{text-align:right;flex:none}.pz-v b{display:block;font-size:15px;white-space:nowrap}.pz-v .pl{margin-top:2px;font-size:12px;padding:1px 8px}
.pz-d{background:var(--card2);padding:4px 12px 14px}
.rng{position:relative;height:6px;background:var(--line3);border-radius:3px;margin:26px 6px 30px}
.rf{position:absolute;top:0;height:6px;border-radius:3px}.rf.pos{background:var(--pos)}.rf.neg{background:var(--neg)}
.rd{position:absolute;top:-4px;width:14px;height:14px;border-radius:50%;transform:translateX(-50%);border:3px solid var(--card2)}
.rd.ent{background:var(--ink3)}.rd.stop{background:var(--neg);opacity:.75}.rd.pos{background:var(--pos)}.rd.neg{background:var(--neg)}
.rm{position:absolute;top:-21px;transform:translateX(-50%);font-size:11px;color:var(--ink3);white-space:nowrap}.rm.abajo{top:12px}
.pz-g{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:6px}
.pz-g div{background:var(--card);border-radius:10px;padding:7px 9px}.pz-g span{display:block;font-size:11px;color:var(--ink3)}.pz-g b{font-size:14px}
.pz-ia{margin-top:8px;background:var(--card);border-radius:10px;padding:9px 11px;font-size:12.5px;color:var(--ink2)}
.pz-iat{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:3px;font-size:12px;color:var(--ink3)}
.tag{border-radius:6px;padding:2px 8px;font-weight:700;font-size:12px;white-space:nowrap}.tag.pos{background:var(--ok-bg)}.tag.neg{background:var(--crit-bg)}.tag.neu{background:var(--chip);color:var(--ink2)}
.rep-nota{font-size:11.5px;color:var(--ink3);margin:0 0 6px}
@media (max-width:640px){.dtabs button{font-size:12.5px;padding:8px 2px}.pz-g b{font-size:13px}.pz summary{gap:9px;padding:10px}}
.grid2.solo{grid-template-columns:minmax(0,1fr)}
#bots .gh{border:0;padding:0 0 4px;gap:6px}
#bots .gh button{border-radius:999px;padding:5px 12px;background:var(--card);border:1px solid var(--line2);color:var(--ink2);font-weight:500}
#bots .gh button[aria-pressed="true"]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.grp{display:flex;justify-content:space-between;gap:8px;font-size:12px;font-weight:700;color:var(--ink3);text-transform:uppercase;letter-spacing:.04em;margin:14px 4px 6px}
.grp em{font-style:normal;text-transform:none;letter-spacing:0;font-weight:500}
.blist{background:var(--card);border:1px solid var(--line);border-radius:16px;overflow:hidden;display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,420px),1fr))}
.blist .is{display:flex;align-items:center;gap:10px;width:100%;padding:10px 12px;border:0;border-bottom:1px solid var(--line2);background:none;color:inherit;font:inherit;text-align:left;cursor:pointer}
.blist .is:hover{background:var(--card2)}.blist .is.on{background:var(--card3);box-shadow:inset 3px 0 0 var(--accent)}
.bi{width:40px;height:40px;border-radius:12px;color:#fff;font-weight:800;font-size:13px;display:grid;place-items:center;flex:none}
.blist .nm{flex:1;min-width:0;display:block}.blist .nm b{display:block;font-size:14.5px;line-height:1.25}
.blist .nm small{display:block;color:var(--ink3);font-size:12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chs{display:flex;gap:4px;margin-top:3px;flex-wrap:nowrap;overflow:hidden;align-items:center}.chs>*{flex:none}.chs .badge{font-size:10.5px;padding:1px 6px}
.mini-c{font-size:10.5px;font-weight:600;background:var(--chip);color:var(--ink2);border-radius:5px;padding:1px 6px}.mini-c.off{color:var(--ink4)}
.blist .is .spark{display:block;flex:none;width:64px}.blist .is .spark svg{width:64px;height:26px;display:block}
.blist .vv{text-align:right;flex:none}.blist .vv b{display:block;font-size:14.5px;white-space:nowrap}.blist .vv .pl{margin-top:2px;font-size:12px;padding:1px 8px}
.chev{color:var(--ink4);font-size:20px;flex:none}
.ln.neu{stroke:var(--ink4)}
.volver{display:none}
.blist .is[hidden],.grp[hidden],.blist[hidden]{display:none}
@media (max-width:900px){
  body.abierto{overflow:hidden}
  body.abierto .det:not([hidden]){position:fixed;inset:0;z-index:60;margin:0;border:0;border-radius:0;overflow-y:auto;-webkit-overflow-scrolling:touch;padding:10px 14px 30px;background:var(--bg)}
  body.abierto .volver{display:inline-flex;align-items:center;border:0;background:none;color:var(--accent);font:600 15px inherit;padding:6px 0 10px;cursor:pointer}
  .blist .is .spark,.blist .is .spark svg{width:44px}
}
.pz-ayuda{font-size:11.5px;color:var(--ink4);text-align:center;margin:8px 0 0}
.vs{border:1px solid var(--line2);border-radius:14px;padding:11px 13px;margin-top:12px;background:var(--card2)}
.vs-t{display:flex;justify-content:space-between;gap:8px;font-size:13px;color:var(--ink3);font-weight:600;margin-bottom:6px}
.vs-t .neu{color:var(--ink2)}
.vr{display:flex;align-items:center;gap:8px;margin:5px 0;font-size:13px}.vr>span:first-child{width:118px;flex:none}
.vb{flex:1;height:10px;border-radius:5px;background:var(--line2);position:relative;overflow:hidden}
.vb i{position:absolute;left:0;top:0;bottom:0;border-radius:5px;background:var(--ink4)}.vb i.yo{background:var(--tot)}
.vr b{width:62px;text-align:right;flex:none}
.dtp .desc{margin-top:0}.dtp .kpis{margin-top:0}.dtp details.log{margin-top:12px}
.an-mas>summary{font-size:13px;color:var(--ink2);cursor:pointer;list-style:none}
.an-mas>summary::-webkit-details-marker{display:none}
.an-mas>summary b{color:var(--accent);font-weight:600}
.an-mas[open]>summary{display:none}
.an-pie{color:var(--ink3);font-size:12px;margin:6px 0 0}
.vacio{color:var(--ink3);font-size:13px;padding:12px;border:1px dashed var(--line3);border-radius:10px}
details.log{margin-top:14px}details.log summary{cursor:pointer;color:var(--ink3);font-size:12px}
pre{white-space:pre-wrap;font:12px/1.5 ui-monospace,Consolas,monospace;background:var(--card2);border:1px solid var(--line2);padding:12px;border-radius:10px;
  color:var(--ink2);max-height:280px;overflow:auto;margin:8px 0 0}
/* ---- tablas ---- */
.tabla{overflow-x:auto;-webkit-overflow-scrolling:touch}
table{width:100%;border-collapse:collapse;font-size:13px}
th{text-align:left;color:var(--ink3);font-weight:600;font-size:11px;text-transform:uppercase;letter-spacing:.05em;border-bottom:1px solid var(--line2);padding:8px 10px;white-space:nowrap}
td{border-bottom:1px solid var(--line);padding:9px 10px;vertical-align:middle}
tbody tr:last-child td{border-bottom:0}
th.num,td.num{text-align:right;white-space:nowrap}
td small{display:block;color:var(--ink3);font-size:11px;font-weight:400}
.rve td:first-child{white-space:nowrap}.rve td:first-child small{margin-left:18px}
.barra{display:block;height:4px;border-radius:2px;background:var(--line3);margin-top:4px;margin-left:auto;width:72px;overflow:hidden}
.barra i{display:block;height:100%;background:var(--ink3);border-radius:2px}
.badge{display:inline-flex;align-items:center;gap:5px;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
.badge.ok{background:var(--ok-bg);color:var(--ok)}.badge.warn{background:var(--warn-bg);color:var(--warn)}
.badge.crit{background:var(--crit-bg);color:var(--crit)}.badge.neutro{background:var(--neu-bg);color:var(--neu)}
.nota{color:var(--ink3);font-size:12px;margin:10px 2px 0}
.pos{color:var(--pos)!important}.neg{color:var(--neg)!important}
/* ---- lista de bots (Linear) y movimientos ---- */
.grid2{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:16px;padding:22px 32px 0;align-items:start}
.box{background:var(--card);border:1px solid var(--line);border-radius:16px;overflow:hidden}
.gh{padding:10px 14px;color:var(--ink3);display:flex;gap:6px;align-items:center;border-bottom:1px solid var(--line);font-size:13px;flex-wrap:wrap}
.gh button,.fil{border:1px solid transparent;background:transparent;border-radius:6px;padding:3px 9px;color:var(--ink3);cursor:pointer;font-size:13px;display:inline-flex;align-items:center}
.gh button[aria-pressed="true"],.fil[aria-pressed="true"]{border-color:var(--line3);color:var(--ink);background:var(--card2)}
.gh .o{margin-left:auto}
.is{display:grid;grid-template-columns:14px 52px minmax(0,1fr) auto auto 96px 70px;gap:11px;align-items:center;padding:9px 14px;
  border:0;border-bottom:1px solid var(--line);background:transparent;width:100%;text-align:left;cursor:pointer;font-size:13px;color:var(--ink)}
.is:hover{background:var(--card2)}.is.on{background:var(--card3);box-shadow:inset 2px 0 0 var(--accent)}
.is:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.st{width:12px;height:12px;border-radius:50%;border:2px solid var(--ink3)}.st.pos{border-color:var(--pos)}.st.neg{border-color:var(--neg)}
.id{color:var(--ink4);font-size:12px}.nm b{display:block;font-weight:600}.nm small{display:block;color:var(--ink3);font-size:11.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lb{color:var(--ink3);border:1px solid var(--line2);border-radius:999px;padding:1px 8px;font-size:11.5px;white-space:nowrap}
.is .spark svg{width:96px;height:24px;display:block}.pc{text-align:right;font-weight:600}
.pista{padding:9px 14px;color:var(--ink4);font-size:12px;display:flex;gap:16px;flex-wrap:wrap}
.bh{display:flex;gap:16px;padding:12px 18px 0;border-bottom:1px solid var(--line);overflow-x:auto}
.bh button{border:0;background:transparent;padding:0 0 9px;color:var(--ink3);font-size:13px;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}
.bh button[aria-selected="true"]{color:var(--ink);border-bottom-color:var(--accent);font-weight:600}
.tabp{padding:10px 0 14px}
.filtros{display:flex;flex-wrap:wrap;gap:4px;padding:0 14px 6px}
.fil .sw{margin-right:6px;width:8px;height:8px}
.feed{display:flex;flex-direction:column}
.tx{display:grid;grid-template-columns:36px minmax(0,1fr) auto;gap:11px;align-items:center;padding:8px 18px}
.tx:hover{background:var(--card2)}
.ic{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:11.5px;color:#fff;
  background:linear-gradient(135deg,var(--c),color-mix(in srgb,var(--c) 45%,#120f2e))}
.tx b{font-weight:600}.tx small{display:block;color:var(--ink3);font-size:12px;overflow-wrap:anywhere}
.tx small.inl{display:inline;font-weight:400}
.am{font-weight:700;text-align:right;white-space:nowrap}.am small{display:block;font-weight:400;font-size:11.5px;color:var(--ink3)}
.op{display:inline-block;padding:0 7px;border-radius:6px;font-size:11.5px;font-weight:600;margin-right:4px}
.op.compra{background:var(--ok-bg);color:var(--ok)}.op.venta{background:var(--crit-bg);color:var(--crit)}
.mas{margin:10px 18px 0}
.hist .vacio,.box .vacio{margin:6px 14px}
.rve-box{padding:6px 8px}
footer{margin:28px 32px 40px;color:var(--ink3);font-size:12px;line-height:1.6}
/* ---- gráficos ---- */
.chart,.graf{position:relative}
.chart svg,.graf svg{display:block;width:100%;height:auto;overflow:visible;touch-action:pan-y}
.grid line{stroke:var(--line);stroke-width:1}.cero{stroke:var(--ink4);stroke-width:1;stroke-dasharray:3 4}
.eje{fill:var(--ink3);font-size:11px}
.ln{fill:none;stroke-width:2;stroke-linejoin:round;stroke-linecap:round}
.ln.tot{stroke:var(--tot);stroke-width:3}
.ln.s1{stroke:var(--s1)}.ln.s2{stroke:var(--s2)}.ln.s3{stroke:var(--s3)}.ln.s4{stroke:var(--s4)}.ln.s5{stroke:var(--s5)}.ln.s6{stroke:var(--s6)}.ln.s7{stroke:var(--s7)}.ln.s8{stroke:var(--s8)}.ln.s9{stroke:var(--s9)}.ln.s10{stroke:var(--s10)}.ln.s11{stroke:var(--s11)}
.ln.pos{stroke:var(--pos)}.ln.neg{stroke:var(--neg)}.ln.blanco{stroke:#fff}
.ar{opacity:.14}.ar.tot{fill:url(#grad-tot);opacity:1}.ar.s1{fill:var(--s1)}.ar.s2{fill:var(--s2)}.ar.s3{fill:var(--s3)}.ar.s4{fill:var(--s4)}.ar.s5{fill:var(--s5)}.ar.s6{fill:var(--s6)}.ar.s7{fill:var(--s7)}.ar.s8{fill:var(--s8)}.ar.s9{fill:var(--s9)}.ar.s10{fill:var(--s10)}.ar.s11{fill:var(--s11)}
.ar.blanco{fill:#fff;opacity:.2}
.dot{stroke:var(--card);stroke-width:2}
.dot.tot{fill:var(--tot)}.dot.s1{fill:var(--s1)}.dot.s2{fill:var(--s2)}.dot.s3{fill:var(--s3)}.dot.s4{fill:var(--s4)}.dot.s5{fill:var(--s5)}.dot.s6{fill:var(--s6)}.dot.s7{fill:var(--s7)}.dot.s8{fill:var(--s8)}.dot.s9{fill:var(--s9)}.dot.s10{fill:var(--s10)}.dot.s11{fill:var(--s11)}
.cruz{stroke:var(--ink4);stroke-width:1;stroke-dasharray:3 3}
.tip{position:absolute;pointer-events:none;display:none;background:var(--card2);color:var(--ink);border:1px solid var(--line3);
  box-shadow:0 10px 30px rgba(0,0,0,.35);padding:8px 10px;border-radius:10px;font-size:12px;min-width:150px;max-width:calc(100% - 8px);z-index:2}
.tip .f{color:var(--ink3);margin-bottom:4px}.tip .r{white-space:nowrap;display:flex;justify-content:space-between;gap:12px;font-variant-numeric:tabular-nums}
.tip .r span{display:inline-flex;align-items:center;gap:6px;color:var(--ink2)}
.vacio-graf{color:var(--ink3);font-size:13px;padding:30px 12px;text-align:center;border:1px dashed var(--line3);border-radius:10px}
/* ---- buscador Ctrl+K (Linear) ---- */
.ov{position:fixed;inset:0;background:rgba(0,0,0,.6);display:flex;justify-content:center;align-items:flex-start;padding:12vh 16px 16px;z-index:20}
.ov[hidden]{display:none}
.cmd{width:min(620px,100%);background:var(--card2);border:1px solid var(--line3);border-radius:12px;box-shadow:0 30px 80px rgba(0,0,0,.6);overflow:hidden}
.cmd input{width:100%;border:0;border-bottom:1px solid var(--line2);background:transparent;color:var(--ink);font:inherit;font-size:16px;padding:15px 18px;outline:none}
.cmd-l{max-height:min(380px,55vh);overflow:auto}
.ci{display:flex;gap:12px;align-items:center;padding:10px 18px;color:var(--ink2);cursor:pointer}
.ci.on{background:var(--card3);color:var(--ink)}.ci .ico{width:22px;text-align:center;color:var(--accent);flex:none}
.ci .k{margin-left:auto}.ci small{color:var(--ink3)}
.cmd-v{padding:14px 18px;color:var(--ink3)}
.cmd-p{padding:8px 18px;border-top:1px solid var(--line2);color:var(--ink4);font-size:12px;display:flex;gap:16px}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
/* ---- móvil ---- */
@media (max-width:1100px){.grid2{grid-template-columns:minmax(0,1fr)}.det-grid{grid-template-columns:minmax(0,1fr)}}
@media (max-width:900px){.app{grid-template-columns:1fr}.sb{display:none}.chip.solo-movil{display:inline-flex}
  .hero{grid-template-columns:minmax(0,1fr)}.top,.sec,.grid2{padding-left:16px;padding-right:16px}.hero{padding-left:16px;padding-right:16px}
  .det{margin-left:16px;margin-right:16px;padding:14px}.aviso,footer{margin-left:16px;margin-right:16px}
  .grande{font-size:64px;letter-spacing:-3px}.kpis{grid-template-columns:1fr 1fr}
  .is{grid-template-columns:14px minmax(0,1fr) auto 64px}.is .id,.is .lb,.is .spark{display:none}}
@media (max-width:640px){
  .top{padding-top:10px;padding-bottom:10px}.top .miga{display:none}.top .r{margin-left:0;width:100%}.chip{padding:6px 11px}
  .hero{padding-top:18px;gap:16px}.grande{font-size:56px;letter-spacing:-2.5px}.grande span{font-size:28px}
  .mini b{font-size:16px}
  .graf-cab{display:grid;grid-template-columns:minmax(0,1fr);gap:8px}
  .leyenda{flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;padding-bottom:2px;-webkit-mask:linear-gradient(90deg,#000 85%,transparent);mask:linear-gradient(90deg,#000 85%,transparent)}
  .leyenda::-webkit-scrollbar{display:none}.leyenda button{white-space:nowrap}
  .per{justify-content:flex-start}
  h2{font-size:21px}.card{width:190px;height:140px}.cv{font-size:23px}
  .det{padding:14px 12px}.det-cab{gap:8px}.det-val{font-size:28px}.det-nav{width:100%}.det-nav .badge{margin-right:auto}
  .det-r .an-lista{max-height:none;overflow:visible}
  .tx{padding:8px 14px}.bh{padding:12px 14px 0}.gh button{padding:3px 7px}
  /* tablas -> tarjetas: cada fila es un bloque y cada dato lleva su nombre encima */
  .tabla{overflow:visible}.tabla table,.tabla tbody,.tabla tr,.tabla td{display:block}.tabla thead{display:none}
  .tabla tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px 10px;padding:11px 4px;border-bottom:1px solid var(--line)}
  .tabla tbody tr:last-child{border-bottom:0}
  .tabla td{border:0;padding:0;text-align:left!important;white-space:normal!important;overflow-wrap:anywhere;min-width:0}
  .tabla td::before{content:attr(data-l);display:block;color:var(--ink3);font-size:10.5px;font-weight:600;text-transform:uppercase;letter-spacing:.04em;margin-bottom:1px}
  .tabla td:first-child{grid-column:1/-1;font-size:14px}.tabla td:first-child::before{display:none}
  .tabla td:first-child small{display:inline;margin-left:6px}
  .tabla td:nth-child(5):last-child{grid-column:1/-1}
  .tabla .barra{margin-left:0}
  .rve td:first-child{grid-column:1/3}.rve td:last-child{grid-column:3;grid-row:1;text-align:right!important;align-self:center}
  .rve td:last-child::before{display:none}
  .rve-box{padding:2px 12px}
}
@media (max-width:380px){.grande{font-size:50px}.kpi b{font-size:15px}.chip{font-size:12px}}
"""

JS = r"""
(function(){
var NS='http://www.w3.org/2000/svg';
function $(s,r){return (r||document).querySelector(s);}
function $$(s,r){return [].slice.call((r||document).querySelectorAll(s));}
function el(t,a,p){var e=document.createElementNS(NS,t);for(var k in a)e.setAttribute(k,a[k]);if(p)p.appendChild(e);return e;}
function fmtP(v){return (v>=0?'+':'−')+Math.abs(v).toFixed(2).replace('.',',')+' %';}
function fmtE(v){return v.toFixed(2).replace('.',',');}
function fecha(s){return new Date(s.replace(' ','T'));}
function fechaCorta(d){return d.toLocaleDateString('es-ES',{day:'2-digit',month:'short'});}
function norm(s){return (s||'').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'');}
var D=JSON.parse($('#datos').textContent);
var V={sel:0,off:[],per:0,dper:0,tab:'mov',lf:'todos',y:0};
try{var g0=JSON.parse(sessionStorage.getItem('panel-vista2')||'null');if(g0)for(var k0 in g0)V[k0]=g0[k0];}catch(e){}
function guardar(){V.y=window.scrollY;V.log=!!$('.det:not([hidden]) details.log[open]');
  try{sessionStorage.setItem('panel-vista2',JSON.stringify(V));}catch(e){}}
/* ---- gráfico multiserie en % (una sola escala) ---- */
function recorta(pts,dias){if(!dias||!pts.length)return pts;var lim=pts[pts.length-1].t-dias*864e5,out=[],prev=null;
  pts.forEach(function(p){if(p.t>=lim)out.push(p);else prev=p;});if(prev)out.unshift({t:lim,v:prev.v,e:prev.e});return out;}
function multi(box,series,opt){
  box.innerHTML='';
  var vis=series.filter(function(s){return !s.off&&s.pts.length>0;}).map(function(s){return {name:s.name,cls:s.cls,pts:recorta(s.pts,opt.dias)};});
  var all=[];vis.forEach(function(s){s.pts.forEach(function(p){all.push(p);});});
  if(all.length<2){box.innerHTML='<div class="vacio-graf">El gráfico aparecerá cuando los bots lleven unas horas funcionando.</div>';return;}
  var W=box.clientWidth||700,H=opt.h||260,L=46,R=12,T=12,B=26;
  var t0=Math.min.apply(null,all.map(function(p){return p.t;})),t1=Math.max.apply(null,all.map(function(p){return p.t;}));
  if(t1===t0)t1=t0+3600e3;
  var vals=all.map(function(p){return opt.eur?p.e:p.v;});
  var lo=Math.min.apply(null,vals),hi=Math.max.apply(null,vals);
  if(!opt.eur){lo=Math.min(0,lo);hi=Math.max(0,hi);}
  var pad=Math.max((hi-lo)*.12,opt.eur?.5:.5);lo-=pad;hi+=pad;
  var val=function(p){return opt.eur?p.e:p.v;};
  var X=function(t){return L+(W-L-R)*(t-t0)/(t1-t0);},Y=function(v){return T+(H-T-B)*(1-(v-lo)/(hi-lo));};
  var svg=el('svg',{viewBox:'0 0 '+W+' '+H,width:W,height:H},box);
  var defs=el('defs',{},svg),lg=el('linearGradient',{id:'grad-tot',x1:0,y1:0,x2:0,y2:1},defs);
  el('stop',{offset:0,style:'stop-color:var(--tot);stop-opacity:.45'},lg);el('stop',{offset:1,style:'stop-color:var(--tot);stop-opacity:0'},lg);
  var g=el('g',{'class':'grid'},svg);
  for(var k=0;k<=4;k++){var v=lo+(hi-lo)*k/4;el('line',{x1:L,x2:W-R,y1:Y(v),y2:Y(v)},g);
    var tx=el('text',{x:L-8,y:Y(v)+4,'class':'eje','text-anchor':'end'},svg);
    if(opt.eur){tx.textContent=v.toFixed(Math.abs(hi-lo)<20?1:0).replace('.',',');}
    else{var dd=Math.abs(hi-lo)<4?1:0,av=Math.abs(v).toFixed(dd);tx.textContent=parseFloat(av)===0?'0%':(v>=0?'+':'−')+av.replace('.',',')+'%';}}
  if(!opt.eur)el('line',{x1:L,x2:W-R,y1:Y(0),y2:Y(0),'class':'cero'},svg);
  var nt=Math.min(5,Math.max(2,Math.floor((W-L-R)/120)));
  for(k=0;k<nt;k++){var tt=t0+(t1-t0)*k/(nt-1);var e2=el('text',{x:X(tt),y:H-6,'class':'eje','text-anchor':k===0?'start':(k===nt-1?'end':'middle')},svg);e2.textContent=fechaCorta(new Date(tt));}
  vis.forEach(function(s){
    var d=s.pts.map(function(p,i){return (i?'L':'M')+X(p.t).toFixed(1)+','+Y(val(p)).toFixed(1);}).join('');
    if(opt.area||(s.cls==='tot'&&opt.areaTot)){el('path',{d:d+'L'+X(s.pts[s.pts.length-1].t)+','+Y(lo)+'L'+X(s.pts[0].t)+','+Y(lo)+'Z','class':'ar '+s.cls},svg);}
    el('path',{d:d,'class':'ln '+s.cls},svg);
    var lp=s.pts[s.pts.length-1];el('circle',{cx:X(lp.t),cy:Y(val(lp)),r:4,'class':'dot '+s.cls},svg);
  });
  var cruz=el('line',{x1:-10,x2:-10,y1:T,y2:H-B,'class':'cruz',visibility:'hidden'},svg);
  var marks=vis.map(function(s){return el('circle',{r:4,cx:-20,cy:-20,'class':'dot '+s.cls,visibility:'hidden'},svg);});
  var tip=document.createElement('div');tip.className='tip';box.appendChild(tip);
  function near(s,t){var b=null;for(var i=0;i<s.pts.length;i++){if(s.pts[i].t<=t)b=s.pts[i];else break;}return b;}
  svg.addEventListener('pointermove',function(ev){
    var r=svg.getBoundingClientRect(),x=(ev.clientX-r.left)*W/r.width;x=Math.max(L,Math.min(W-R,x));
    var t=t0+(x-L)/(W-L-R)*(t1-t0);cruz.setAttribute('x1',x);cruz.setAttribute('x2',x);cruz.setAttribute('visibility','visible');
    var h='<div class="f">'+new Date(t).toLocaleString('es-ES',{day:'2-digit',month:'short',hour:'2-digit',minute:'2-digit'})+'</div>';
    vis.forEach(function(s,i){var p=near(s,t);if(!p){marks[i].setAttribute('visibility','hidden');return;}marks[i].setAttribute('visibility','visible');
      marks[i].setAttribute('cx',X(p.t));marks[i].setAttribute('cy',Y(val(p)));
      h+='<div class="r"><span><i class="sw '+s.cls+'" style="margin:0"></i>'+s.name+'</span><b>'+(opt.eur?fmtE(p.e)+' '+opt.m:fmtP(p.v))+'</b></div>';});
    tip.innerHTML=h;tip.style.display='block';
    var px=x*r.width/W,tw=tip.offsetWidth;tip.style.left=Math.max(0,Math.min(px+14>r.width-tw?px-tw-14:px+14,r.width-tw))+'px';tip.style.top='8px';
  });
  svg.addEventListener('pointerleave',function(){tip.style.display='none';cruz.setAttribute('visibility','hidden');marks.forEach(function(m){m.setAttribute('visibility','hidden');});});
}
function conv(pts){return pts.map(function(p){return {t:fecha(p[0]).getTime(),v:(p[1]/100-1)*100,e:p[1]};});}
/* ---- gráfico principal: leyenda clicable y periodo ---- */
var main=$('#graf-main');
var series=[{name:'Cartera combinada',cls:'tot',pts:D.total.map(function(p){return {t:fecha(p[0]).getTime(),v:(p[1]/D.inicial-1)*100,e:p[1]};})}]
  .concat(D.bots.map(function(b,i){return {name:b.n,cls:'s'+(i+1),pts:conv(b.p)};}));
var leyBtns=$$('.leyenda button');
(V.off||[]).forEach(function(o,i){if(o&&series[i]){series[i].off=true;if(leyBtns[i])leyBtns[i].setAttribute('aria-pressed','false');}});
function draw(){multi(main,series,{h:window.innerWidth<640?190:250,dias:V.per,areaTot:true});}
leyBtns.forEach(function(btn,i){btn.addEventListener('click',function(){
  series[i].off=!series[i].off;btn.setAttribute('aria-pressed',series[i].off?'false':'true');V.off=series.map(function(s){return !!s.off;});draw();guardar();});});
function marcaPer(grupo,d){$$('button',grupo).forEach(function(b){b.setAttribute('aria-pressed',+b.dataset.d===+d?'true':'false');});}
var pm=$('#per-main');marcaPer(pm,V.per);
$$('button',pm).forEach(function(b){b.addEventListener('click',function(){V.per=+b.dataset.d;marcaPer(pm,V.per);draw();guardar();});});
/* ---- mini gráficos (tarjetas y lista) ---- */
function spark(box){var pts=conv(JSON.parse(box.dataset.pts));if(pts.length<2)pts=[{t:0,v:0},{t:1,v:0}];var W=220,H=36;
  var lo=Math.min.apply(null,pts.map(function(p){return p.v;})),hi=Math.max.apply(null,pts.map(function(p){return p.v;}));if(hi-lo<.2){hi+=.1;lo-=.1;}
  var t0=pts[0].t,t1=pts[pts.length-1].t||t0+1;var svg=el('svg',{viewBox:'0 0 '+W+' '+H,preserveAspectRatio:'none'},box);
  var d=pts.map(function(p,i){return (i?'L':'M')+(2+(W-4)*(p.t-t0)/Math.max(1,t1-t0)).toFixed(1)+','+(3+(H-6)*(1-(p.v-lo)/(hi-lo))).toFixed(1);}).join('');
  var c=box.dataset.blanco?'blanco':box.dataset.c?box.dataset.c:'s'+box.dataset.s;
  if(box.dataset.blanco)el('path',{d:d+'L'+(W-2)+','+H+'L2,'+H+'Z','class':'ar blanco'},svg);
  el('path',{d:d,'class':'ln '+c,'vector-effect':'non-scaling-stroke'},svg);}
$$('.spark').forEach(spark);
/* nombre de columna en cada celda: en el móvil las tablas se ven como tarjetas */
$$('table').forEach(function(t){var h=$$('thead th',t).map(function(th){return th.textContent;});
  $$('tbody tr',t).forEach(function(tr){$$('td',tr).forEach(function(td,i){if(h[i])td.setAttribute('data-l',h[i]);});});});
/* ---- bot seleccionado: tarjetas, lista, menú, cinta y detalle ---- */
var dets=$$('.det'),N=dets.length;
function dibujaDet(){var d=dets[V.sel];if(!d)return;var g=$('.graf',d);
  multi(g,[{name:'Capital',cls:'s'+g.dataset.s,pts:conv(JSON.parse(g.dataset.pts))}],{h:210,area:true,eur:true,m:g.dataset.m,dias:V.dper});
  marcaPer($('.per',d),V.dper);}
function elige(i,scroll){if(!(i>=0&&i<N))i=0;V.sel=i;
  dets.forEach(function(d,j){d.hidden=j!==i;});
  $$('[data-i]').forEach(function(x){if(!x.classList.contains('det'))x.classList.toggle('on',+x.dataset.i===i);});
  var c=$('.card[data-i="'+i+'"]');if(c&&c.scrollIntoView&&scroll!==false){var p=c.parentNode;p.scrollTo({left:c.offsetLeft-p.offsetLeft-40,behavior:'smooth'});}
  dibujaDet();if(scroll==='det')dets[i].scrollIntoView({behavior:'smooth',block:'start'});guardar();}
var movil=function(){return window.matchMedia('(max-width:900px)').matches;};
function abreDet(i){if(movil()){V.ab=1;V.yl=window.scrollY;document.body.classList.add('abierto');elige(i,false);dets[V.sel].scrollTop=0;}else elige(i,'det');}
function cierraDet(){V.ab=0;document.body.classList.remove('abierto');if(V.yl!=null)window.scrollTo(0,V.yl);guardar();}
$$('.card,.is,.ni[data-i],.cinta button').forEach(function(b){b.addEventListener('click',function(){abreDet(+b.dataset.i);});});
$$('.volver').forEach(function(b){b.addEventListener('click',cierraDet);});
window.addEventListener('keydown',function(e){if(e.key==='Escape'&&document.body.classList.contains('abierto'))cierraDet();});
dets.forEach(function(d){$('.prev',d).addEventListener('click',function(){elige((V.sel-1+N)%N);});
  $('.next',d).addEventListener('click',function(){elige((V.sel+1)%N);});
  $$('.per button',d).forEach(function(b){b.addEventListener('click',function(){V.dper=+b.dataset.d;dibujaDet();guardar();});});
  var lg=$('details.log',d);if(lg)lg.addEventListener('toggle',guardar);});
/* ---- pestañas dentro del bot y filas abiertas (se recuerdan al recargar) ---- */
V.dt=V.dt||'tiene';V.pz=V.pz||[];
function pintaDt(){dets.forEach(function(d){$$('.dtabs button',d).forEach(function(b){b.setAttribute('aria-selected',b.dataset.dt===V.dt?'true':'false');});
  $$('.dtp',d).forEach(function(p){p.hidden=p.dataset.dt!==V.dt;});});}
$$('.dtabs button').forEach(function(b){b.addEventListener('click',function(){V.dt=b.dataset.dt;pintaDt();guardar();});});
pintaDt();
$$('details.pz').forEach(function(z){var k=z.closest('.det').id+'/'+z.dataset.s;if(V.pz.indexOf(k)>=0)z.open=true;
  z.addEventListener('toggle',function(){var i=V.pz.indexOf(k);if(z.open&&i<0)V.pz.push(k);if(!z.open&&i>=0)V.pz.splice(i,1);guardar();});});
/* ---- filtros de la lista de bots ---- */
function pintaLista(){$$('.gh button[data-lf]').forEach(function(b){b.setAttribute('aria-pressed',b.dataset.lf===V.lf?'true':'false');});
  $$('.is').forEach(function(r){var ok=V.lf==='todos'||(V.lf==='verde'?r.dataset.verde==='1':r.dataset.cat===V.lf);r.hidden=!ok;});
  $$('.blist').forEach(function(l){var v=$$('.is',l).some(function(r){return !r.hidden;});l.hidden=!v;var gh=$('.grp[data-g="'+l.dataset.g+'"]');if(gh)gh.hidden=!v;});}
$$('.gh button[data-lf]').forEach(function(b){b.addEventListener('click',function(){V.lf=b.dataset.lf;pintaLista();guardar();});});
pintaLista();
/* ---- pestañas de operaciones ---- */
function pintaTab(){$$('.bh button').forEach(function(b){b.setAttribute('aria-selected',b.dataset.tab===V.tab?'true':'false');});
  $$('.tabp').forEach(function(p){p.hidden=p.dataset.tab!==V.tab;});}
$$('.bh button').forEach(function(b){b.addEventListener('click',function(){V.tab=b.dataset.tab;pintaTab();guardar();});});
pintaTab();
/* ---- historial: filtro por bot y "ver más" ---- */
var H=$('.tabp[data-tab="mov"]');
var hf={f:'todos',n:12};
try{var hv=JSON.parse(sessionStorage.getItem('panel-hist2')||'null');if(hv){hf.f=hv.f||'todos';hf.n=hv.n||12;}}catch(e){}
function gH(){try{sessionStorage.setItem('panel-hist2',JSON.stringify(hf));}catch(e){}}
function pintaH(){var vis=0,tot=0;
  $$('.feed .tx[data-bot]',H).forEach(function(tr){var ok=hf.f==='todos'||tr.dataset.bot===hf.f;if(ok)tot++;var m=ok&&vis<hf.n;if(m)vis++;tr.style.display=m?'':'none';});
  $$('.fil',H).forEach(function(bt){bt.setAttribute('aria-pressed',bt.dataset.f===hf.f?'true':'false');});
  var vm=$('#ver-mas');vm.style.display=tot>vis?'':'none';vm.textContent='Ver más ('+(tot-vis)+' más)';}
$$('.fil',H).forEach(function(bt){bt.addEventListener('click',function(){hf.f=bt.dataset.f;hf.n=12;pintaH();gH();});});
$('#ver-mas').addEventListener('click',function(){hf.n+=25;pintaH();gH();});
pintaH();
/* ---- tema ---- */
var tb=$('#tema');var cur='auto';try{cur=localStorage.getItem('tema')||'auto';}catch(e){}
function setT(t){cur=t;try{localStorage.setItem('tema',t);}catch(e){}if(t==='auto')document.documentElement.removeAttribute('data-theme');else document.documentElement.setAttribute('data-theme',t);
  tb.textContent=t==='dark'?'Tema: oscuro':t==='light'?'Tema: claro':'Tema: automático';}
function ciclaT(){setT(cur==='auto'?'dark':cur==='dark'?'light':'auto');}
setT(cur);tb.addEventListener('click',ciclaT);
/* ---- ir a una sección ---- */
function ir(id){var e=document.getElementById(id);if(e)e.scrollIntoView({behavior:'smooth',block:'start'});
  $$('.ni[data-ir]').forEach(function(n){n.classList.toggle('on',n.dataset.ir===id);});}
$$('[data-ir]').forEach(function(n){n.addEventListener('click',function(ev){ev.preventDefault();ir(n.dataset.ir);});});
/* ---- buscador Ctrl+K ---- */
var ov=$('#cmd'),inp=$('#cmd-in'),lista=$('#cmd-l'),items=[],pos=0;
function base(){var a=[{ico:'▤',t:'Ir al resumen',k:'G R',f:function(){ir('inicio');}},
  {ico:'⇅',t:'Ver historial de operaciones',k:'G O',f:function(){V.tab='mov';pintaTab();ir('historial');}},
  {ico:'◎',t:'Ver real vs esperado',k:'G E',f:function(){ir('rve');}},
  {ico:'◆',t:'Ver lista de bots',k:'G B',f:function(){ir('bots');}},
  {ico:'◐',t:'Cambiar tema (automático / oscuro / claro)',k:'T',f:ciclaT},
  {ico:'●',t:'Ver posiciones abiertas de todos los bots',k:'',f:function(){V.tab='abi';pintaTab();ir('historial');}},
  {ico:'↻',t:'Ver qué ha cambiado en 24 horas',k:'',f:function(){V.tab='cam';pintaTab();ir('historial');}}];
  D.bots.forEach(function(b,i){a.push({ico:'◆',t:'Ir a '+b.n,k:'Bot',f:function(){elige(i,'det');}});});
  $$('.tabp[data-tab="mov"] .tx[data-q]').forEach(function(r){var tit=$('b',r).textContent,sub=$('small',r).textContent;
    a.push({ico:'↗',t:tit,s:sub,k:'Operación',f:function(){V.tab='mov';pintaTab();hf.f=r.dataset.bot;hf.n=60;pintaH();gH();
      ir('historial');r.style.outline='2px solid var(--accent)';setTimeout(function(){r.style.outline='';},2500);}});});
  return a;}
var TODOS=null;
function pinta(){var q=norm(inp.value).split(/\s+/).filter(Boolean);
  items=TODOS.filter(function(it){var h=norm(it.t+' '+(it.s||''));return q.every(function(w){return h.indexOf(w)>=0;});});
  if(!q.length)items=items.filter(function(it){return it.k!=='Operación';});
  items=items.slice(0,40);pos=Math.min(pos,Math.max(0,items.length-1));
  lista.innerHTML=items.length?'':'<div class="cmd-v">Nada encontrado. Prueba con el nombre de un bot o de un activo (BTC, ORO, ASML…).</div>';
  items.forEach(function(it,i){var d=document.createElement('div');d.className='ci'+(i===pos?' on':'');d.setAttribute('role','option');
    d.innerHTML='<span class="ico"></span><span><span class="t"></span> <small></small></span>'+(it.k?'<span class="k"></span>':'');
    $('.ico',d).textContent=it.ico;$('.t',d).textContent=it.t;$('small',d).textContent=it.s||'';if(it.k)$('.k',d).textContent=it.k;
    d.addEventListener('mousemove',function(){if(pos!==i){pos=i;marca();}});d.addEventListener('click',function(){ejecuta(i);});lista.appendChild(d);});}
function marca(){$$('.ci',lista).forEach(function(d,i){d.classList.toggle('on',i===pos);if(i===pos)d.scrollIntoView({block:'nearest'});});}
function abre(){TODOS=base();ov.hidden=false;inp.value='';pos=0;pinta();inp.focus();}
function cierra(){ov.hidden=true;}
function ejecuta(i){var it=items[i];cierra();if(it)it.f();}
$$('.abre-cmd').forEach(function(b){b.addEventListener('click',abre);});
ov.addEventListener('click',function(e){if(e.target===ov)cierra();});
inp.addEventListener('input',function(){pos=0;pinta();});
inp.addEventListener('keydown',function(e){if(e.key==='ArrowDown'){pos=Math.min(pos+1,items.length-1);marca();e.preventDefault();}
  else if(e.key==='ArrowUp'){pos=Math.max(pos-1,0);marca();e.preventDefault();}
  else if(e.key==='Enter'){ejecuta(pos);e.preventDefault();}else if(e.key==='Escape'){cierra();}});
/* ---- atajos de teclado ---- */
var gPend=0;
document.addEventListener('keydown',function(e){
  if((e.ctrlKey||e.metaKey)&&(e.key==='k'||e.key==='K')){e.preventDefault();ov.hidden?abre():cierra();return;}
  if(!ov.hidden||e.ctrlKey||e.metaKey||e.altKey)return;
  var tg=e.target.tagName;if(tg==='INPUT'||tg==='TEXTAREA'||tg==='SELECT')return;
  if(e.key==='/'){e.preventDefault();abre();return;}
  if(gPend&&Date.now()-gPend<1200){gPend=0;var m={r:'inicio',o:'historial',e:'rve',b:'bots'}[e.key.toLowerCase()];if(m){e.preventDefault();ir(m);}return;}
  if(e.key==='g'||e.key==='G'){gPend=Date.now();return;}
  if(e.key==='ArrowRight'){e.preventDefault();elige((V.sel+1)%N);}
  else if(e.key==='ArrowLeft'){e.preventDefault();elige((V.sel-1+N)%N);}
  else if(e.key==='t'||e.key==='T'){ciclaT();}
});
/* ---- arranque, recordar la vista y recarga automática cada 2 minutos ---- */
draw();elige(V.sel,false);if(V.ab&&movil())document.body.classList.add('abierto');
if(V.log){var lg0=$('.det:not([hidden]) details.log');if(lg0)lg0.open=true;}
if(V.y)requestAnimationFrame(function(){window.scrollTo(0,V.y);});
window.addEventListener('scroll',function(){clearTimeout(window._sg);window._sg=setTimeout(guardar,200);});
setInterval(function(){if(!ov.hidden||$('.tip[style*="block"]'))return;guardar();location.reload();},120000);
var rt;window.addEventListener('resize',function(){clearTimeout(rt);rt=setTimeout(function(){draw();dibujaDet();},150);});
})();
"""

LOGO = ('<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4" stroke-linecap="round" '
        'stroke-linejoin="round" aria-hidden="true"><path d="M3 17l5-5 4 3 8-9"/><path d="M15 6h5v5"/></svg>')


def main():
    ahora = datetime.now(MADRID)
    todos = [resumen(b, ahora) for b in BOTS]
    rs = [r for r in todos if not r["bot"].get("experimento")]
    avisos = []
    for r in todos:
        if r["actualizado"]:
            horas = (ahora - r["actualizado"]).total_seconds() / 3600
            if horas > 8:
                avisos.append(f"{nombre(r)[0]} no se actualiza desde hace "
                              f"{horas:.0f} horas. Puede ser un fallo puntual al descargar precios; si dura más de un día, avisa a Claude.")
    total = sum(r["actual"] for r in rs)
    inicial = INICIAL * len(rs)
    rent = total / inicial - 1
    comb = combinada(rs)
    esperado_tot = sum(INICIAL * (1 + r["esperado"]) for r in rs) / inicial - 1
    n_pos = sum(len(r["posiciones"]) for r in rs)
    n_ops = sum(r["n_ops"] for r in rs)
    ganadas = sum(1 for r in rs for o in r["ops"] if fnum(o.get("beneficio")) > 0)
    en_verde = sum(1 for r in todos if r["rent"] > 0.0005)
    pico, dd_tot = inicial, 0.0
    for _, v in comb:
        pico = max(pico, v)
        dd_tot = min(dd_tot, v / pico - 1)
    datos = dict(inicial=inicial, total=serie_json(comb),
                 bots=[dict(n=nombre(r)[0], p=serie_json([(d, v * 100.0 / r["bot"].get("inicial", 100.0)) for d, v in r["puntos"]])) for r in todos])
    leyenda = '<button type="button" aria-pressed="true"><span class="sw tot"></span>Cartera combinada</button>' + "".join(
        f'<button type="button" aria-pressed="true"><span class="sw s{i + 1}"></span>{esc(nombre(r)[0])}</button>'
        for i, r in enumerate(todos))
    color = clase_rent(rent)
    flecha = "▲" if rent > 0.0005 else ("▼" if rent < -0.0005 else "■")
    aviso = "".join(f'<div class="aviso" role="status">⚠ {esc(a)}</div>' for a in avisos)
    ult = max((r["actualizado"] for r in todos if r["actualizado"]), default=None)
    ult_txt = ult.astimezone(MADRID).strftime("%d/%m %H:%M") if ult else "—"
    entero, dec = eur(total).split(",")
    cinta = "".join(
        f'<button type="button" data-i="{i}"><span class="sw s{i + 1}" style="margin:0"></span><b>{esc(nombre(r)[0])}</b> '
        f'{eur(r["actual"])} <em class="{clase_rent(r["rent"])}">{"▲" if r["rent"] > 0.0005 else "▼" if r["rent"] < -0.0005 else "■"} '
        f'{pct(r["rent"], True, 2)}</em></button>' for i, r in enumerate(todos))
    menu_bots = "".join(
        f'<button type="button" class="ni" data-i="{i}"><span class="sw s{i + 1}" style="margin:0"></span>{esc(nombre(r)[0])}'
        f'<span class="v {clase_rent(r["rent"])}">{pct(r["rent"], True, 2)}</span></button>' for i, r in enumerate(todos))
    doc = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Panel de trading</title><meta name="description" content="Bots de paper trading: cartera combinada, real frente a esperado y detalle por bot.">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Crect width='24' height='24' rx='6' fill='%23494fdf'/%3E%3Cpath d='M4 16l4-4 3 2 7-7' stroke='white' stroke-width='2' fill='none' stroke-linecap='round'/%3E%3C/svg%3E">
<script>try{{var t=localStorage.getItem('tema');if(t&&t!=='auto')document.documentElement.setAttribute('data-theme',t);}}catch(e){{}}</script>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=DM+Sans:wght@500;700&display=swap" rel="stylesheet">
<style>{CSS}</style></head><body><div class="app">
<nav class="sb" aria-label="Menú"><div class="sb-in">
  <div class="ws"><span class="logo">{LOGO}</span>Mis bots</div>
  <button type="button" class="srch abre-cmd">Buscar… <kbd>Ctrl K</kbd></button>
  <div class="lab">Vista</div>
  <a class="ni on" href="#inicio" data-ir="inicio">▤ Resumen<span class="k">G R</span></a>
  <a class="ni" href="#historial" data-ir="historial">⇅ Operaciones<span class="k">G O</span></a>
  <a class="ni" href="#rve" data-ir="rve">◎ Real vs esperado<span class="k">G E</span></a>
  <a class="ni" href="#bots" data-ir="bots">◆ Lista de bots<span class="k">G B</span></a>
  <div class="lab">Bots</div>{menu_bots}
  <div class="lab">Atajos</div>
  <div class="ni atajo">← → cambiar de bot</div><div class="ni atajo">T tema claro / oscuro</div><div class="ni atajo">/ o Ctrl K buscar</div>
</div></nav>
<main id="inicio">
<div class="top"><span class="miga">Resumen › <b>Cartera combinada</b></span>
  <div class="r"><span class="chip"><span class="vivo"></span>Actualizado {esc(ult_txt)}</span>
    <span class="chip">{len(todos)} bots</span><button type="button" class="chip solo-movil abre-cmd">Buscar</button>
    <button class="chip w" id="tema" type="button">Tema</button></div></div>
<div class="cinta" aria-label="Valor de cada bot"><div class="cinta-in">{cinta}{cinta}</div></div>
{aviso}
<section class="hero" aria-label="Cartera combinada">
  <div>
    <div class="lab2">Cartera combinada · {len(rs)} bots · dinero simulado</div>
    <div class="grande">{entero}<span>,{dec} €</span></div>
    <span class="delta {color}"><span aria-hidden="true">{flecha}</span> {pct(rent, True, 2)} desde el inicio</span>
    <div class="mini">
      <div><span>Esperado a hoy</span><b>{pct(esperado_tot, True, 2)}</b></div>
      <div><span>Peor caída</span><b>{pct(dd_tot) if dd_tot < -0.0005 else "0,0 %"}</b></div>
      <div><span>Posiciones abiertas</span><b>{n_pos}</b></div>
      <div><span>Operaciones cerradas</span><b>{n_ops}{f' · {ganadas / n_ops * 100:.0f} % ✓' if n_ops else ''}</b></div>
    </div>
  </div>
  <div>
    <div class="graf-cab"><div class="leyenda" role="group" aria-label="Mostrar u ocultar series">{leyenda}</div>
      <div class="per" id="per-main" role="group" aria-label="Periodo"><button type="button" data-d="7">1S</button>
        <button type="button" data-d="30">1M</button><button type="button" data-d="90">3M</button><button type="button" data-d="0">Todo</button></div></div>
    <div class="chart" id="graf-main" role="img" aria-label="Rentabilidad acumulada de la cartera y de cada bot"></div>
  </div>
</section>
<section class="sec" id="bots" aria-label="Tus bots"><h2>Tus bots <small>{en_verde} de {len(todos)} en verde · toca uno para ver qué tiene</small></h2>
  <div class="gh" role="group" aria-label="Filtrar bots"><button type="button" data-lf="todos">Todos {len(todos)}</button>
    <button type="button" data-lf="verde">En verde {en_verde}</button><button type="button" data-lf="cripto">Cripto</button>
    <button type="button" data-lf="bolsa">Bolsa y oro</button><button type="button" data-lf="exp">Experimentos</button></div>
  <div class="grp" data-g="cuenta">Cuentan en tu cartera <em>{len(rs)} bots · {eur(total)} €</em></div>
  <div class="blist" data-g="cuenta">{''.join(fila_bot(i, r) for i, r in enumerate(todos) if not r["bot"].get("experimento"))}</div>
  <div class="grp" data-g="exp">Experimentos <em>no cuentan en la cartera</em></div>
  <div class="blist" data-g="exp">{''.join(fila_bot(i, r) for i, r in enumerate(todos) if r["bot"].get("experimento"))}</div>
</section>
{''.join(ficha(i, r) for i, r in enumerate(todos))}
<div class="grid2 solo">
  {historial(todos, ahora)}
</div>
<section class="sec" id="rve"><h2>Real vs esperado <small>comparación con el backtest de cada bot</small></h2>
  <div class="box rve-box">{tabla_real_vs(todos)}</div></section>
<footer>Los bots funcionan solos en la nube (GitHub): cada hora, y cada ~10 minutos con la bolsa europea abierta. Esta página se recarga sola cada 2 minutos
y recuerda lo que estabas mirando. Todo es dinero simulado (100 por bot; cripto en USDT y el resto en euros, sumados como si fueran lo mismo).
Revisión prevista hacia febrero de 2027: si los resultados se parecen al backtest, hablamos de dinero real.</footer>
</main></div>
<div class="ov" id="cmd" hidden role="dialog" aria-modal="true" aria-label="Buscador"><div class="cmd">
  <input id="cmd-in" type="text" autocomplete="off" placeholder="Busca un bot, una operación (BTC, ORO, ASML…) o una acción" aria-label="Buscar">
  <div class="cmd-l" id="cmd-l" role="listbox"></div>
  <div class="cmd-p"><span>↑↓ moverse</span><span>↵ abrir</span><span>Esc cerrar</span></div></div></div>
<script type="application/json" id="datos">{json.dumps(datos).replace("</", "<\\/")}</script>
<script>{JS}</script></body></html>"""
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(doc)
    print(f"Panel actualizado: {OUT}")


if __name__ == "__main__":
    main()
