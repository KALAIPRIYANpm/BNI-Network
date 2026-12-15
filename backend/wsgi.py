"""Production entry point: gunicorn wsgi:app"""
from netapp import create_app

app = create_app()
