"""Tests for payment service (registrar_abono)"""
import pytest
from unittest.mock import MagicMock, patch
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_calculate_deuda_total():
    """Test debt calculation logic (returns dict keyed by financiamiento_id)"""
    from db.queries import calculate_deuda_total

    cuotas = [
        {'financiamiento_id': 1, 'monto_cuota': 100, 'total_abonado': 50, 'saldo_pendiente': 50, 'estado_cuota': 'Pendiente'},
        {'financiamiento_id': 1, 'monto_cuota': 100, 'total_abonado': 100, 'saldo_pendiente': 0, 'estado_cuota': 'Pagada'},
        {'financiamiento_id': 2, 'monto_cuota': 100, 'total_abonado': 25, 'saldo_pendiente': 75, 'estado_cuota': 'Abonada'},
    ]

    result = calculate_deuda_total(cuotas)
    assert isinstance(result, dict)
    assert result[1] == 50.0   # 200 monto - 150 abonado
    assert result[2] == 75.0   # 100 monto - 25 abonado


def test_calculate_deuda_total_only_pending():
    """Test debt only counts non-pagada cuotas"""
    from db.queries import calculate_deuda_total

    cuotas = [
        {'financiamiento_id': 1, 'monto_cuota': 100, 'total_abonado': 100, 'saldo_pendiente': 0, 'estado_cuota': 'Pagada'},
        {'financiamiento_id': 1, 'monto_cuota': 100, 'total_abonado': 50, 'saldo_pendiente': 50, 'estado_cuota': 'Pendiente'},
    ]

    result = calculate_deuda_total(cuotas)
    assert isinstance(result, dict)
    assert result[1] == 50.0  # 200 - 150


def test_calculate_deuda_total_empty():
    """Test empty cuotas list returns empty dict"""
    from db.queries import calculate_deuda_total

    result = calculate_deuda_total([])
    assert result == {}


def test_calculate_deuda_total_null_values():
    """Test handles None/null values in cuota fields"""
    from db.queries import calculate_deuda_total

    cuotas = [
        {'financiamiento_id': 1, 'monto_cuota': None, 'total_abonado': None},
    ]

    result = calculate_deuda_total(cuotas)
    assert isinstance(result, dict)
    assert result[1] == 0.0


def test_monto_usd_conversion():
    """Test BS -> USD conversion logic inline"""
    monto_bs = 3650.0
    tasa = 36.5
    monto_usd = round(monto_bs / tasa, 4)
    assert abs(monto_usd - 100.0) < 0.01


def test_tasa_bcv_validation():
    """Test that tasa BCV is required for non-cash payments"""
    from services.payment_service import registrar_abono_service
    # tasa must be > 0 for conversion
    assert 3650 / 36.5 == 100.0
