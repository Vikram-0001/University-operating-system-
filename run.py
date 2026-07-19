import os
import sys
import time
import subprocess
import threading
import argparse
import urllib.request
import urllib.error

def stream_logs(process, prefix):
    """Streams stdout/stderr of a subprocess with a custom prefix."""
    try:
        # Read line by line from the subprocess output stream
        for line in iter(process.stdout.readline, b""):
            try:
                decoded = line.decode("utf-8", errors="replace").rstrip()
                print(f"{prefix} {decoded}")
                sys.stdout.flush()
            except Exception:
                pass
    except Exception:
        pass

def check_backend_health(url, timeout_secs=180):
    """Polls the backend health check endpoint until it is online."""
    print(f"[launcher] Waiting for backend to respond at {url}...")
    start_time = time.time()
    while time.time() - start_time < timeout_secs:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    print("[launcher] Backend is online and healthy!")
                    return True
        except (urllib.error.URLError, ConnectionResetError):
            pass
        time.sleep(1)
    return False

def main():
    parser = argparse.ArgumentParser(description="Campus Intelligence AI System Unified Launcher")
    parser.add_argument("--backend-port", type=int, default=8000, help="Port to run backend API on")
    parser.add_argument("--frontend-port", type=int, default=8501, help="Port to run Streamlit frontend on")
    args = parser.parse_args()

    backend_port = args.backend_port
    frontend_port = args.frontend_port

    print("[launcher] Starting Campus Intelligence AI System...")

    # Define commands
    # Use python executable currently running this launcher script
    python_exe = sys.executable

    backend_cmd = [
        python_exe, "-u", "-m", "uvicorn", "backend.main:app",
        "--host", "127.0.0.1",
        "--port", str(backend_port)
    ]

    frontend_cmd = [
        python_exe, "-u", "-m", "streamlit", "run", "frontend/app.py",
        "--server.port", str(frontend_port),
        "--server.address", "127.0.0.1"
    ]

    # Set up environment variables for the frontend and disable Python buffering
    env = os.environ.copy()
    env["BACKEND_URL"] = f"http://127.0.0.1:{backend_port}"
    env["PYTHONUNBUFFERED"] = "1"

    backend_proc = None
    frontend_proc = None

    try:
        # 1. Start backend process
        print(f"[launcher] Launching backend on port {backend_port}...")
        backend_proc = subprocess.Popen(
            backend_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env
        )

        # 2. Start thread to stream backend logs
        backend_logger = threading.Thread(target=stream_logs, args=(backend_proc, "[backend]"))
        backend_logger.daemon = True
        backend_logger.start()

        # 3. Poll backend health
        backend_url = f"http://127.0.0.1:{backend_port}/"
        if not check_backend_health(backend_url, timeout_secs=180):
            print("[launcher] Error: Backend failed to start or did not become healthy within timeout.")
            sys.exit(1)

        # 4. Start frontend process
        print(f"[launcher] Launching Streamlit frontend on port {frontend_port}...")
        frontend_proc = subprocess.Popen(
            frontend_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env
        )

        # 5. Start thread to stream frontend logs
        frontend_logger = threading.Thread(target=stream_logs, args=(frontend_proc, "[frontend]"))
        frontend_logger.daemon = True
        frontend_logger.start()

        # Keep main thread alive and monitor both processes
        while True:
            if backend_proc.poll() is not None:
                print("[launcher] Backend process terminated unexpectedly.")
                break
            if frontend_proc.poll() is not None:
                print("[launcher] Streamlit frontend process terminated unexpectedly.")
                break
            time.sleep(0.5)

    except KeyboardInterrupt:
        print("\n[launcher] Ctrl+C detected. Initiating graceful shutdown...")
    finally:
        # Clean shutdown of processes
        for proc, label in [(backend_proc, "Backend"), (frontend_proc, "Streamlit Frontend")]:
            if proc and proc.poll() is None:
                print(f"[launcher] Terminating {label}...")
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    print(f"[launcher] Force killing {label}...")
                    proc.kill()
        print("[launcher] Shutdown complete.")

if __name__ == "__main__":
    main()
