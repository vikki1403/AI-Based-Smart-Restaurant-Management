import logging
from flask import Flask, render_template, jsonify, request
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from werkzeug.middleware.proxy_fix import ProxyFix
from app.config import Config
from app.models import db
from app.seeder import seed_database

def create_app(config_class=Config):
    """Application factory for AI-Based Smart Restaurant Management System."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Trust reverse proxy headers when deployed behind Render / Nginx HTTPS termination
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    # Configure logging
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
    )

    # Initialize extensions
    db.init_app(app)

    # Register blueprints
    from app.routes.main import main_bp
    from app.routes.api import api_bp
    from app.routes.vision import vision_bp
    from app.routes.queue import queue_bp
    from app.routes.pricing import pricing_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(vision_bp)
    app.register_blueprint(queue_bp)
    app.register_blueprint(pricing_bp)

    # Production health check endpoint for Render
    @app.route('/health')
    def health_check():
        try:
            db.session.execute(text('SELECT 1'))
            return jsonify({
                'status': 'healthy',
                'database': db.engine.dialect.name
            }), 200
        except Exception as e:
            app.logger.error(f"Health check failed: {e}")
            return jsonify({'status': 'unhealthy', 'error': 'Database connection failed'}), 500

    # Register luxury custom error handlers
    @app.errorhandler(404)
    def handle_404(e):
        if request.path.startswith('/api/'):
            return jsonify({'success': False, 'error': 'Endpoint not found', 'code': 404}), 404
        return render_template('errors/404.html', page_title='Page Not Found', active_page=''), 404

    @app.errorhandler(500)
    def handle_500(e):
        app.logger.error(f"Internal server error: {e}", exc_info=True)
        if request.path.startswith('/api/'):
            return jsonify({'success': False, 'error': 'Internal server error', 'code': 500}), 500
        return render_template('errors/500.html', page_title='Internal Server Error', active_page=''), 500

    # Create tables and seed initial database within context
    with app.app_context():
        db.create_all()
        try:
            seed_database()
        except IntegrityError:
            # Handle concurrent startup race safely across workers
            db.session.rollback()

    return app
