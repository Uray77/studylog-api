"""
ESOF401 Final Assignment - StudyLog API
Author: Abdullah Alerksousi (20222022033)

A small Flask web API where a student logs study sessions (course + minutes)
and sees how much time went into each course.

Endpoints:
  GET    /                 -> service info
  GET    /health           -> health status of the application
  GET    /metrics          -> Prometheus metrics
  GET    /sessions         -> list study sessions (optional ?course=ESOF401)
  POST   /sessions         -> log a session  JSON: {"course": "ESOF401", "minutes": 45, "topic": "Docker"}
  GET    /sessions/<id>    -> one session
  DELETE /sessions/<id>    -> delete one session
  GET    /stats            -> total minutes and session count per course
  GET    /simulate-error   -> always fails with HTTP 500 (to demo error logs and alerts)
"""

import json
import logging
import os
import sys
import threading
import time
from datetime import datetime, timezone

from flask import Flask, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

STUDENT_NAME = "Abdullah Alerksousi"
STUDENT_ID = "20222022033"
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
START_TIME = time.time()
MAX_MINUTES = 600  # one session cannot be longer than 10 hours


# --------------------------------------------------------------------------
# Structured JSON logging
# --------------------------------------------------------------------------
class JsonFormatter(logging.Formatter):
    """Turns every log record into one line of JSON."""

    def format(self, record):
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "student": f"{STUDENT_NAME} ({STUDENT_ID})",
        }
        # Extra fields passed with log.info(..., extra={"fields": {...}})
        if hasattr(record, "fields"):
            entry.update(record.fields)
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry)


def build_logger():
    logger = logging.getLogger("studylog")
    logger.setLevel(os.getenv("LOG_LEVEL", "INFO"))
    logger.handlers.clear()
    formatter = JsonFormatter()

    console = logging.StreamHandler(sys.stdout)          # visible with "docker logs"
    console.setFormatter(formatter)
    logger.addHandler(console)

    log_file = os.getenv("LOG_FILE")                      # file that Promtail ships to Loki
    if log_file:
        os.makedirs(os.path.dirname(log_file), exist_ok=True)
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    logger.propagate = False
    return logger


log = build_logger()


# --------------------------------------------------------------------------
# Prometheus metrics
# --------------------------------------------------------------------------
REQUEST_COUNT = Counter(
    "http_requests_total", "Total number of HTTP requests", ["method", "endpoint", "status"]
)
REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Time spent handling a request, in seconds",
    ["method", "endpoint"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)
SESSIONS_STORED = Gauge("study_sessions_stored", "Number of study sessions currently stored")
MINUTES_LOGGED = Counter("study_minutes_logged_total", "Study minutes logged", ["course"])


# --------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------
def create_app():
    app = Flask(__name__)
    sessions = {}
    lock = threading.Lock()
    state = {"next_id": 1}

    @app.before_request
    def start_timer():
        g.start = time.perf_counter()

    @app.after_request
    def record_request(response):
        duration = time.perf_counter() - g.get("start", time.perf_counter())
        # Route pattern (e.g. /sessions/<int:session_id>) keeps the number of metric series small
        endpoint = request.url_rule.rule if request.url_rule else "unknown"
        if endpoint != "/metrics":
            REQUEST_COUNT.labels(request.method, endpoint, str(response.status_code)).inc()
            REQUEST_LATENCY.labels(request.method, endpoint).observe(duration)
            fields = {
                "method": request.method,
                "path": request.path,
                "status": response.status_code,
                "duration_ms": round(duration * 1000, 2),
            }
            if response.status_code >= 500:
                log.error("request failed", extra={"fields": fields})
            elif response.status_code >= 400:
                log.warning("client error", extra={"fields": fields})
            else:
                log.info("request handled", extra={"fields": fields})
        return response

    @app.get("/")
    def index():
        return jsonify(
            service="studylog-api",
            version=APP_VERSION,
            author=f"{STUDENT_NAME} ({STUDENT_ID})",
            endpoints=["/health", "/metrics", "/sessions", "/sessions/<id>", "/stats", "/simulate-error"],
        )

    @app.get("/health")
    def health():
        return jsonify(
            status="UP",
            version=APP_VERSION,
            uptime_seconds=round(time.time() - START_TIME, 1),
            sessions_stored=len(sessions),
        )

    @app.get("/metrics")
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    @app.get("/sessions")
    def list_sessions():
        course = request.args.get("course", "").strip().upper()
        with lock:
            result = [s for s in sessions.values() if not course or s["course"] == course]
        return jsonify(result)

    @app.post("/sessions")
    def create_session():
        data = request.get_json(silent=True) or {}
        course = str(data.get("course", "")).strip().upper()
        topic = str(data.get("topic", "")).strip()
        minutes = data.get("minutes")

        if not course:
            return jsonify(error="field 'course' is required"), 400
        if not isinstance(minutes, int) or isinstance(minutes, bool) or not 1 <= minutes <= MAX_MINUTES:
            return jsonify(error=f"field 'minutes' must be a whole number between 1 and {MAX_MINUTES}"), 400

        with lock:
            session_id = state["next_id"]
            state["next_id"] += 1
            session = {
                "id": session_id,
                "course": course,
                "topic": topic,
                "minutes": minutes,
                "logged_at": datetime.now(timezone.utc).isoformat(),
            }
            sessions[session_id] = session
            SESSIONS_STORED.set(len(sessions))
        MINUTES_LOGGED.labels(course).inc(minutes)
        log.info("study session logged", extra={"fields": {"session_id": session_id, "course": course, "minutes": minutes}})
        return jsonify(session), 201

    @app.get("/sessions/<int:session_id>")
    def get_session(session_id):
        session = sessions.get(session_id)
        if session is None:
            return jsonify(error=f"session {session_id} not found"), 404
        return jsonify(session)

    @app.delete("/sessions/<int:session_id>")
    def delete_session(session_id):
        with lock:
            session = sessions.pop(session_id, None)
            SESSIONS_STORED.set(len(sessions))
        if session is None:
            return jsonify(error=f"session {session_id} not found"), 404
        log.info("study session deleted", extra={"fields": {"session_id": session_id}})
        return "", 204

    @app.get("/stats")
    def stats():
        per_course = {}
        with lock:
            for s in sessions.values():
                c = per_course.setdefault(s["course"], {"course": s["course"], "sessions": 0, "total_minutes": 0})
                c["sessions"] += 1
                c["total_minutes"] += s["minutes"]
        courses = sorted(per_course.values(), key=lambda c: c["total_minutes"], reverse=True)
        total = sum(c["total_minutes"] for c in courses)
        if total >= 600:
            log.warning("more than 10 hours logged - remember to take breaks", extra={"fields": {"total_minutes": total}})
        return jsonify(
            total_minutes=total,
            total_hours=round(total / 60, 2),
            most_studied=courses[0]["course"] if courses else None,
            courses=courses,
        )

    @app.get("/simulate-error")
    def simulate_error():
        try:
            raise RuntimeError("simulated failure for the observability demo")
        except RuntimeError:
            log.exception("unexpected error while processing request")
            return jsonify(error="internal server error"), 500

    log.info("application started", extra={"fields": {"version": APP_VERSION}})
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
