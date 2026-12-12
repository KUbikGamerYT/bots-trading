"""
Bot de PAPER TRADING "Agente IA · acciones" (experimento), valorado en euros.

Es el mismo equipo de IAs que el "Agente IA" (paper_bot_ia.py, TradingAgents con Gemini), pero
con sus propios 100 € simulados y solo 5 empresas grandes de EE. UU.:
Apple (AAPL), Microsoft (MSFT), Nvidia (NVDA), Amazon (AMZN) y Google (GOOGL).

Reglas:
  - Cada día de bolsa la IA analiza las 5 empresas con el cierre del día anterior
    (unas 120 llamadas a Gemini, de 500 gratis; junto al Agente IA, unas 190 al día).
  - Buy u Overweight -> tener 1/5 del capital (20 €) en esa empresa.  Underweight o Sell -> vender.
    Hold -> no tocar.  Si la IA falla, se reintenta en la siguiente pasada.
  - Coste simulado 0,2 % por lado (Trading 212: sin comisión, 0,15 % de cambio de divisa + horquilla).
  - Cada hora solo se valora la cartera con los precios actuales (no gasta IA).
SIN BACKTEST: la IA "recuerda" el pasado, así que solo vale probarla de hoy en adelante.

Archivos: estado_bot_ia_acciones.json, operaciones_ia_acciones.csv, capital_ia_acciones.csv,
          decisiones_ia_acciones.csv
Uso:  python paper_bot_ia_acciones.py             (valorar)
      python paper_bot_ia_acciones.py --decidir   (decisión diaria con IA; --forzar para repetir)
"""
import os
import paper_bot_ia as bot

bot.STATE = os.path.join(bot.HERE, "estado_bot_ia_acciones.json")
bot.TRADES = os.path.join(bot.HERE, "operaciones_ia_acciones.csv")
bot.EQUITY = os.path.join(bot.HERE, "capital_ia_acciones.csv")
bot.DECISIONES = os.path.join(bot.HERE, "decisiones_ia_acciones.csv")
bot.COST = 0.002
bot.TICKERS = ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL"]
bot.ETIQUETA = "agente IA acciones"
bot.RESUMEN = "Último análisis del equipo de IAs para cada empresa (se renueva cada día de bolsa)."

if __name__ == "__main__":
    bot.main()
