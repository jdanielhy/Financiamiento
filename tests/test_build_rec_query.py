"""Tests for build_rec_query parameterization (security fix)"""
import pytest
from db.queries import build_rec_query


def test_build_rec_query_basic():
    """Test basic query without filters"""
    query, params = build_rec_query(estado=None, municipio=None, conppa=None, q=None)
    assert "SELECT" in query.upper()
    assert "FROM" in query.upper()
    assert isinstance(params, list)


def test_build_rec_query_with_estado():
    """Test query with estado filter"""
    query, params = build_rec_query(estado='MIRANDA', municipio=None, conppa=None, q=None)
    assert 'f.estado=%s' in query
    assert 'MIRANDA' in params


def test_build_rec_query_with_estado_cuota():
    """Test query with estado_cuota filter (was vulnerable)"""
    query, params = build_rec_query(estado=None, municipio=None, conppa=None, q=None, estado_cuota='Pendiente')
    assert 'ec = %s' in query
    assert 'Pendiente' in params


def test_build_rec_query_sql_injection_prevention():
    """Test that SQL injection attempts are parameterized (not in raw SQL)"""
    malicious = "'; DROP TABLE cuotas; --"
    query, params = build_rec_query(estado=None, municipio=None, conppa=None, q=None, estado_cuota=malicious)
    # The malicious string never appears in the raw SQL itself
    assert 'DROP TABLE' not in query
    # Invalid estado_cuota falls through to else (no filter appended to params)
    assert isinstance(params, list)


def test_build_rec_query_multiple_filters():
    """Test query with multiple filters"""
    query, params = build_rec_query(
        estado='MIRANDA', municipio='Sucre', conppa=None, q=None,
        estado_cuota='Pendiente'
    )
    assert 'MIRANDA' in params
    assert '%Sucre%' in params
    assert 'Pendiente' in params


def test_build_rec_query_order_by():
    """Test that order by is always present"""
    query, params = build_rec_query(estado=None, municipio=None, conppa=None, q=None)
    assert 'ORDER BY' in query.upper()


def test_build_rec_query_with_q_search():
    """Test search query uses parameterized LIKE with wildcards"""
    query, params = build_rec_query(estado=None, municipio=None, conppa=None, q='Juan')
    assert '%Juan%' in params
    assert query.count('%s') >= 3  # 3 LIKE params for q


def test_build_rec_query_motores_filter():
    """Test motores filter applies ILIKE"""
    query, params = build_rec_query(estado=None, municipio=None, conppa=None, q=None, motores=True)
    assert 'MOTOR' in query.upper()
