"""
WSGI Entry Point for AI-Based Smart Restaurant Management System.
Production-ready server execution using Waitress (cross-platform, production-grade WSGI).
"""
import os
import sys
from app import create_app
from app.config import Config

application = create_app(Config)

if __name__ == '__main__':
    from waitress import serve
    host = os.environ.get('HOST', '0.0.0.0')
    port = int(os.environ.get('PORT', 5000))
    print(f"============================================================")
    print(f" AI-Based Smart Restaurant Management System (Production WSGI)")
    print(f" Server running on: http://{host}:{port}")
    print(f" Press Ctrl+C to terminate the server.")
    print(f"============================================================")
    serve(application, host=host, port=port, threads=8)

