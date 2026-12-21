import os
from flask import Flask

app = Flask(__name__)

@app.route('/health')
def health():
    return "ok", 200

def serve():
    port = int(os.getenv("PORT", 8000))
    app.run(host='0.0.0.0', port=port)

if __name__ == "__main__":
    serve()
