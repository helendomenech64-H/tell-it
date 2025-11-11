import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from app import app
import pytest

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client
def test_index(client):
    response = client.get('/')
    assert response.status_code == 200

def test_public_clubs(client):
    response = client.get('/public_clubs')
    assert response.status_code == 200

def test_search_users_empty(client):
    response = client.get('/search_users')
    assert response.status_code == 200

def test_search_users_query(client):
    response = client.get('/search_users?q=test')
    assert response.status_code == 200

def test_create_club_route_get(client):
    # Asumiendo que requiere sesión, simula inicio o maneja adecuadamente
    response = client.get('/create_club')
    # Si no está autenticado se redirige
    assert response.status_code in [200, 302]

def test_follow_redirect(client):
    # Asumiendo que sigue a otro usuario, sin sesión debe redirigir
    response = client.get('/follow/1')
    assert response.status_code == 302
