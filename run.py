from app import create_app

app = create_app()

if __name__ == '__main__':
    # Run local development server
    print("==================================================")
    print("  AI-Based Smart Restaurant Management System   ")
    print("  Phase 1 - Local Development Server Running      ")
    print("  URL: http://127.0.0.1:5000/                    ")
    print("==================================================")
    app.run(host='127.0.0.1', port=5000, debug=True)

