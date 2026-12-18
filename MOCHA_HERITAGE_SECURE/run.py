from waitress import serve
from app import create_app
from app.config import Config

app = create_app()

if __name__ == "__main__":
    print(f"[MOCHA HERITAGE - {Config.LAB_MODE}] Running on http://{Config.HOST}:{Config.PORT}")
    serve(app, host=Config.HOST, port=Config.PORT, threads=6)
