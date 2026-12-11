"""Start NavComs:  python run.py  then open http://127.0.0.1:5000"""
from navcoms import create_app

app = create_app()

if __name__ == "__main__":
    # Listens on this computer only. Browsers allow GPS on 127.0.0.1 without HTTPS.
    app.run(host="127.0.0.1", port=5000, threaded=True)
