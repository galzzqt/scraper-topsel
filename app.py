import os
import sys
import subprocess
import threading
import queue
from flask import Flask, request, jsonify, render_template

app = Flask(__name__)

class ProcessManager:
    def __init__(self):
        self.process = None
        self.logs = []
        self.thread = None

    def start(self, cmd):
        if self.process and self.process.poll() is None:
            return False, "Process is already running."
        
        self.logs = []
        try:
            # Set PYTHONIOENCODING to utf-8 to prevent UnicodeEncodeError on Windows
            # Set PYTHONUNBUFFERED to 1 to stream logs instantly
            env = os.environ.copy()
            env["PYTHONIOENCODING"] = "utf-8"
            env["PYTHONUNBUFFERED"] = "1"
            
            self.process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                universal_newlines=True,
                encoding="utf-8",
                errors="replace",
                env=env
            )
            self.thread = threading.Thread(target=self._read_logs)
            self.thread.daemon = True
            self.thread.start()
            return True, "Process started."
        except Exception as e:
            return False, str(e)

    def _read_logs(self):
        if self.process and self.process.stdout:
            # iter with readline handles both lines and partial lines reasonably if properly flushed
            for line in iter(self.process.stdout.readline, ''):
                if line:
                    self.logs.append(line)
            self.process.stdout.close()

    def send_input(self, text):
        if self.process and self.process.poll() is None and self.process.stdin:
            try:
                self.process.stdin.write(text + "\n")
                self.process.stdin.flush()
                return True
            except Exception:
                return False
        return False

    def get_logs(self):
        return "".join(self.logs)

    def is_running(self):
        return self.process is not None and self.process.poll() is None

    def stop(self):
        if self.is_running():
            self.process.terminate()
            return True
        return False

pm = ProcessManager()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/status', methods=['GET'])
def get_status():
    return jsonify({
        "running": pm.is_running(),
        "logs": pm.get_logs()
    })

@app.route('/api/login/start', methods=['POST'])
def start_login():
    if pm.is_running():
        return jsonify({"success": False, "message": "A process is already running."}), 400
    
    data = request.json or {}
    platform = data.get('platform', 'shopee')
    script_name = f"{platform}_review_scraper.py"
    
    cmd = [sys.executable, script_name, "--save-login"]
    success, msg = pm.start(cmd)
    if success:
        return jsonify({"success": True, "message": f"Login browser started for {platform}."})
    else:
        return jsonify({"success": False, "message": msg}), 500

@app.route('/api/login/confirm', methods=['POST'])
def confirm_login():
    if not pm.is_running():
        return jsonify({"success": False, "message": "No login process is running."}), 400
    
    # Send Enter key to the process
    success = pm.send_input("")
    if success:
        return jsonify({"success": True, "message": "Confirmation sent. Browser should close shortly."})
    else:
        return jsonify({"success": False, "message": "Failed to send confirmation."}), 500

@app.route('/api/scrape/start', methods=['POST'])
def start_scrape():
    if pm.is_running():
        return jsonify({"success": False, "message": "A process is already running."}), 400
    
    data = request.json or {}
    url = data.get('url')
    if not url:
        return jsonify({"success": False, "message": "URL is required."}), 400
    
    platform = data.get('platform', 'shopee')
    script_name = f"{platform}_review_scraper.py"
    
    cmd = [sys.executable, script_name, "--url", url]
    
    if data.get('max_reviews'):
        cmd.extend(["--max-reviews", str(data['max_reviews'])])
    
    if data.get('headed'):
        cmd.append("--headed")
        
    if data.get('debug'):
        cmd.append("--debug")
        
    success, msg = pm.start(cmd)
    if success:
        return jsonify({"success": True, "message": f"Scraper started for {platform}."})
    else:
        return jsonify({"success": False, "message": msg}), 500

@app.route('/api/process/stop', methods=['POST'])
def stop_process():
    if pm.stop():
        return jsonify({"success": True, "message": "Process terminated."})
    return jsonify({"success": False, "message": "No process running."}), 400

if __name__ == '__main__':
    # Ensure templates and static directories exist
    os.makedirs('templates', exist_ok=True)
    os.makedirs('static/css', exist_ok=True)
    os.makedirs('static/js', exist_ok=True)
    
    print("Starting Web UI Dashboard on http://localhost:5000")
    app.run(debug=True, port=5000)
