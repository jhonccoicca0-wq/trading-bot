"""
Lógica principal del Bot de Trading EURUSD con SMA
"""

import logging
from datetime import datetime
import MetaTrader5 as mt5

from config import (
    SYMBOL, TIMEFRAME, SMA_FAST, SMA_SLOW,
    LOT_SIZE, STOP_LOSS, TAKE_PROFIT, MAX_POSITIONS,
    TRADING_START_HOUR, TRADING_END_HOUR, ENABLED_DAYS
)
from indicators import SimpleMovingAverage, TradingSignals, RiskManagement
from mt5_connector import MT5Connector

logger = logging.getLogger(__name__)


class TradingBot:
    """Bot de trading con estrategia SMA"""
    
    def __init__(self):
        self.mt5 = MT5Connector()
        self.is_running = False
        self.last_signal = "HOLD"
        self.position_open = False
        self.entry_price = 0
        self.trade_count = 0
        
        # Histórico de precios
        self.close_prices = []
        self.sma_fast_values = []
        self.sma_slow_values = []
    
    def initialize(self):
        """Inicializa el bot"""
        logger.info("=" * 50)
        logger.info("INICIALIZANDO BOT DE TRADING EURUSD")
        logger.info("=" * 50)
        
        # Conectar a MT5
        if not self.mt5.connect():
            logger.error("No se pudo conectar a MetaTrader 5")
            return False
        
        # Verificar que el símbolo existe
        symbol_info = mt5.symbol_info(SYMBOL)
        if symbol_info is None:
            logger.error(f"Símbolo {SYMBOL} no encontrado")
            return False
        
        logger.info(f"Símbolo: {SYMBOL}")
        logger.info(f"Estrategia: SMA {SMA_FAST} / {SMA_SLOW}")
        logger.info(f"Marco de tiempo: {TIMEFRAME}")
        logger.info(f"Tamaño de lote: {LOT_SIZE}")
        logger.info(f"Stop Loss: {STOP_LOSS} pips")
        logger.info(f"Take Profit: {TAKE_PROFIT} pips")
        
        self.is_running = True
        return True
    
    def check_trading_hours(self):
        """
        Verifica si está dentro del horario permitido
        
        Returns:
            True si se puede operar, False en caso contrario
        """
        now = datetime.now()
        hour = now.hour
        day = now.weekday()
        
        # Verificar día de la semana
        if day not in ENABLED_DAYS:
            return False
        
        # Verificar horario
        if hour < TRADING_START_HOUR or hour >= TRADING_END_HOUR:
            return False
        
        return True
    
    def update_data(self):
        """Actualiza datos de mercado"""
        try:
            # Obtener últimas velas
            close_prices = self.mt5.get_close_prices(SYMBOL, TIMEFRAME, count=100)
            
            if close_prices is None or len(close_prices) == 0:
                logger.error("No se pudieron obtener los precios")
                return False
            
            self.close_prices = close_prices
            
            # Calcular SMAs
            sma_fast = SimpleMovingAverage.calculate(close_prices, SMA_FAST)
            sma_slow = SimpleMovingAverage.calculate(close_prices, SMA_SLOW)
            
            if sma_fast is None or sma_slow is None:
                logger.warning("No hay suficientes datos para calcular SMAs")
                return False
            
            self.sma_fast_values = sma_fast
            self.sma_slow_values = sma_slow
            
            return True
            
        except Exception as e:
            logger.error(f"Error al actualizar datos: {e}")
            return False
    
    def analyze_market(self):
        """
        Analiza el mercado y genera señales
        
        Returns:
            "BUY", "SELL" o "HOLD"
        """
        try:
            if not self.close_prices or not self.sma_fast_values or not self.sma_slow_values:
                return "HOLD"
            
            # Últimos valores
            current_price = self.close_prices[-1]
            current_sma_fast = self.sma_fast_values[-1]
            current_sma_slow = self.sma_slow_values[-1]
            
            # Valores anteriores
            previous_sma_fast = self.sma_fast_values[-2] if len(self.sma_fast_values) > 1 else current_sma_fast
            previous_sma_slow = self.sma_slow_values[-2] if len(self.sma_slow_values) > 1 else current_sma_slow
            
            # Generar señal
            signal = TradingSignals.generate_signal(
                current_price,
                current_sma_fast,
                current_sma_slow,
                previous_sma_fast,
                previous_sma_slow
            )
            
            # Obtener tendencia
            trend = TradingSignals.get_trend(current_sma_fast, current_sma_slow)
            
            logger.debug(f"Precio: {current_price:.5f}")
            logger.debug(f"SMA {SMA_FAST}: {current_sma_fast:.5f}")
            logger.debug(f"SMA {SMA_SLOW}: {current_sma_slow:.5f}")
            logger.debug(f"Tendencia: {trend}")
            logger.debug(f"Señal: {signal}")
            
            return signal
            
        except Exception as e:
            logger.error(f"Error al analizar mercado: {e}")
            return "HOLD"
    
    def execute_trade(self, signal):
        """
        Ejecuta la operación basada en la señal
        
        Args:
            signal: "BUY", "SELL" o "HOLD"
        """
        try:
            # Obtener posiciones abiertas
            positions = self.mt5.get_open_positions(SYMBOL)
            
            # Si ya hay posición abierta, no abrir otra
            if len(positions) >= MAX_POSITIONS:
                logger.debug(f"Máximo de posiciones alcanzado ({MAX_POSITIONS})")
                return
            
            # Si hay posición abierta y la señal es opuesta, cerrar
            if len(positions) > 0:
                position = positions[0]
                
                if signal == "SELL" and position.type == mt5.POSITION_TYPE_BUY:
                    logger.info("Cerrando posición BUY - Nueva señal SELL")
                    self.mt5.close_position(position.ticket)
                    return
                
                elif signal == "BUY" and position.type == mt5.POSITION_TYPE_SELL:
                    logger.info("Cerrando posición SELL - Nueva señal BUY")
                    self.mt5.close_position(position.ticket)
                    return
            
            # Abrir nueva posición
            if signal == "BUY":
                logger.info("📈 Señal BUY - Abriendo posición")
                result = self.mt5.open_position(
                    SYMBOL,
                    mt5.ORDER_TYPE_BUY,
                    LOT_SIZE,
                    STOP_LOSS,
                    TAKE_PROFIT,
                    comment="Bot BUY SMA"
                )
                if result:
                    self.trade_count += 1
            
            elif signal == "SELL":
                logger.info("📉 Señal SELL - Abriendo posición")
                result = self.mt5.open_position(
                    SYMBOL,
                    mt5.ORDER_TYPE_SELL,
                    LOT_SIZE,
                    STOP_LOSS,
                    TAKE_PROFIT,
                    comment="Bot SELL SMA"
                )
                if result:
                    self.trade_count += 1
            
            self.last_signal = signal
            
        except Exception as e:
            logger.error(f"Error al ejecutar operación: {e}")
    
    def monitor_positions(self):
        """Monitorea las posiciones abiertas"""
        try:
            positions = self.mt5.get_open_positions(SYMBOL)
            
            if positions:
                for position in positions:
                    current_price = self.mt5.get_current_price(SYMBOL)
                    
                    if current_price:
                        pips_direction = 1 if position.type == mt5.POSITION_TYPE_BUY else -1
                        pnl = RiskManagement.calculate_profit_loss(
                            position.price_open,
                            current_price,
                            position.volume,
                            pips_direction
                        )
                        
                        logger.debug(f"Posición {position.ticket}: P&L = ${pnl}")
            
        except Exception as e:
            logger.error(f"Error al monitorear posiciones: {e}")
    
    def run_cycle(self):
        """Ejecuta un ciclo completo del bot"""
        try:
            # Verificar horario de operación
            if not self.check_trading_hours():
                logger.debug("Fuera del horario de operación")
                return
            
            # Actualizar datos
            if not self.update_data():
                return
            
            # Analizar mercado
            signal = self.analyze_market()
            
            # Ejecutar operaciones
            if signal != "HOLD":
                self.execute_trade(signal)
            
            # Monitorear posiciones
            self.monitor_positions()
            
        except Exception as e:
            logger.error(f"Error en ciclo: {e}")
    
    def stop(self):
        """Detiene el bot"""
        logger.info("Deteniendo bot...")
        
        # Cerrar posiciones abiertas (opcional)
        # positions = self.mt5.get_open_positions(SYMBOL)
        # for position in positions:
        #     self.mt5.close_position(position.ticket)
        
        # Desconectar
        self.mt5.disconnect()
        self.is_running = False
        
        logger.info(f"Bot detenido. Operaciones realizadas: {self.trade_count}")
    
    def get_status(self):
        """Retorna el estado actual del bot"""
        status = {
            "running": self.is_running,
            "symbol": SYMBOL,
            "timeframe": TIMEFRAME,
            "last_signal": self.last_signal,
            "trades": self.trade_count,
            "account_balance": self.mt5.account_info.balance if self.mt5.account_info else 0,
            "account_equity": self.mt5.account_info.equity if self.mt5.account_info else 0,
        }
        return status
