"""
Bot de PAPER TRADING "Agente IA · Santander" (experimento), en euros.

Es el mismo equipo de IAs que el "Agente IA" (paper_bot_ia.py, TradingAgents con Gemini), pero
con sus propios 100 € simulados y una sola acción: Banco Santander (SAN.MC, Bolsa de Madrid).

Reglas:
  - Cada día de bolsa española la IA analiza Santander con el cierre del día anterior
    (unas 25 llamadas a Gemini de 500 gratis).
  - Buy u Overweight -> todo el capital en Santander.  Underweight o Sell -> vender todo.
    Hold -> no tocar.  Si la IA falla, se reintenta en la siguiente pasada.
  - Coste simulado 0,2 % por lado (horquilla + impuesto español sobre transacciones financieras
    del 0,2 % al comprar; ya cotiza en euros, sin cambio de divisa).
  - Cada hora solo se valora la cartera con el precio actual (no gasta IA).
SIN BACKTEST: la IA "recuerda" el pasado, así que solo vale probarla de hoy en adelante.

Archivos: estado_bot_ia_santander.json, operaciones_ia_santander.csv, capital_ia_santander.csv,
          decisiones_ia_santander.csv
Uso:  python paper_bot_ia_santander.py             (valorar)
      python paper_bot_ia_santander.py --decidir   (decisión diaria con IA; --forzar para repetir)
"""
import os
from datetime import datetime
import pandas as pd
import paper_bot_ia as bot

SAN = "SAN.MC"
bot.STATE = os.path.join(bot.HERE, "estado_bot_ia_santander.json")
bot.TRADES = os.path.join(bot.HERE, "operaciones_ia_santander.csv")
bot.EQUITY = os.path.join(bot.HERE, "capital_ia_santander.csv")
bot.DECISIONES = os.path.join(bot.HERE, "decisiones_ia_santander.csv")
bot.COST = 0.002
bot.TICKERS = [SAN]
bot.NOMBRE[SAN] = "Santander"
bot.TIPO[SAN] = "stock"
bot.ETIQUETA = "agente IA Santander"
bot.RESUMEN = "Último análisis del equipo de IAs sobre Banco Santander (se renueva cada día de bolsa)."


def precios():
    """Precio actual en euros (ya cotiza en euros) y fecha de su último cierre diario terminado."""
    import yfinance as yf
    d = yf.download(SAN, period="1mo", interval="1d", auto_adjust=True, progress=False, threads=False)
    c = d["Close"]
    if isinstance(c, pd.DataFrame):
        c = c[SAN] if SAN in c.columns else c.iloc[:, 0]
    c = c.dropna()
    hoy = datetime.now(bot.MADRID).date()
    cerradas = c[c.index.date < hoy]
    return pd.Series({SAN: float(c.iloc[-1])}), {SAN: str(cerradas.index[-1].date())}


bot.precios = precios

if __name__ == "__main__":
    bot.main()
