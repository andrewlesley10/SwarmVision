"""Run a project script in the background and keep its output."""
import re
import subprocess
import sys
import threading
import time

from swarmvision import settings

ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
CHAIN_LINE = re.compile(r"Transaction sent|Max fee|Gas used|Gas price|confirmed\s+Block")
ERROR_LINE = re.compile(r"Traceback|Error|Exception|reverted", re.IGNORECASE)
METRIC_LINE = re.compile(r"loss: |Accuracy: |AUC: |Loss: ")


def classify(line):
    if CHAIN_LINE.search(line):
        return "chain"
    if ERROR_LINE.search(line):
        return "error"
    if METRIC_LINE.search(line):
        return "metric"
    return "info"


class ScriptRunner:
    """One `python -m scripts.<module> [args]` process with its log and status.

    Status is one of: idle, running, completed, failed, stopped.
    """

    def __init__(self, name, on_line=None, on_exit=None, module=None, args=()):
        self.name = name
        self.command = [sys.executable, "-u", "-m", f"scripts.{module or name}", *args]
        self._on_line = on_line
        self._on_exit = on_exit
        self._lock = threading.Lock()
        self.reset()

    def reset(self):
        self.process = None
        self.logs = []
        self.status = "idle"
        self.started_at = None
        self.finished_at = None
        self.exit_code = None

    @property
    def running(self):
        return self.status == "running"

    def start(self):
        with self._lock:
            if self.running:
                return False
            self.reset()
            self.status = "running"
            self.started_at = time.time()
            self.process = subprocess.Popen(
                self.command,
                cwd=settings.PROJECT_ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            threading.Thread(target=self._read_output, args=(self.process,), daemon=True).start()
            return True

    def stop(self):
        with self._lock:
            if not self.running:
                return False
            self.status = "stopped"
            self.process.terminate()
            return True

    def _read_output(self, process):
        logs = self.logs
        for raw in process.stdout:
            text = ANSI_ESCAPE.sub("", raw).rstrip()
            if not text.strip():
                continue
            logs.append({"index": len(logs), "time": time.time(), "text": text, "kind": classify(text)})
            if self._on_line:
                self._on_line(text)
        exit_code = process.wait()
        if process is not self.process:
            return  # a newer run has replaced this one
        self.exit_code = exit_code
        self.finished_at = time.time()
        if self.status == "running":
            self.status = "completed" if exit_code == 0 else "failed"
        if self._on_exit:
            self._on_exit()

    def summary(self):
        return {
            "status": self.status,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "exit_code": self.exit_code,
            "lines": len(self.logs),
        }
