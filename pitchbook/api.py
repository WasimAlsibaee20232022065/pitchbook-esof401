"""PitchBook - a small REST API for booking 5-a-side football pitches by the hour.

Business endpoints
  GET    /pitches                 list pitches and their free hours for a day  (?day=YYYY-MM-DD)
  POST   /bookings                book a pitch: {"pitch": "P1", "day": "2026-12-20", "hour": 18, "team": "Lions"}
  GET    /bookings/<id>           show one booking
  DELETE /bookings/<id>           cancel a booking

Operations endpoints
  GET    /health                  health check (Docker HEALTHCHECK and CI smoke test)
  GET    /metrics                 Prometheus metrics

Demo switches (only to generate evidence for the observability tools)
  GET /pitches?slow=2             wait 2 seconds (slow request)
  GET /pitches?crash=1            raise an exception (HTTP 500 + ERROR log)
"""
import os
import threading
import time
from datetime import date

from flask import Flask, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

from pitchbook.logging_setup import build_logger

STUDENT = f'{os.getenv("STUDENT_NAME", "Waseem Alsibaee")} ({os.getenv("STUDENT_ID", "20232022065")})'
VERSION = os.getenv("APP_VERSION", "1.0.0")

PITCHES = {
    "P1": {"name": "North Pitch", "surface": "artificial grass", "price_per_hour": 30},
    "P2": {"name": "South Pitch", "surface": "artificial grass", "price_per_hour": 30},
    "P3": {"name": "Indoor Hall", "surface": "parquet", "price_per_hour": 45},
}
OPEN_HOURS = range(16, 24)   # bookable from 16:00 to 23:00

log = build_logger(STUDENT)

# ---------------- Prometheus metrics ----------------
HTTP_REQUESTS = Counter("pitchbook_http_requests_total",
                        "HTTP requests handled", ["method", "route", "status"])
HTTP_LATENCY = Histogram("pitchbook_http_request_seconds",
                         "Time spent handling a request", ["method", "route"],
                         buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1, 2, 4))
BOOKINGS_MADE = Counter("pitchbook_bookings_created_total", "Bookings created", ["pitch"])
BOOKING_CONFLICTS = Counter("pitchbook_booking_conflicts_total",
                            "Booking attempts rejected because the slot was taken", ["pitch"])
ACTIVE_BOOKINGS = Gauge("pitchbook_active_bookings", "Bookings currently stored")
BUILD_INFO = Gauge("pitchbook_build_info", "Version and owner of this deployment", ["student", "version"])
BUILD_INFO.labels(student=STUDENT, version=VERSION).set(1)


def ctx(**fields):
    """Shortcut to attach extra JSON fields to a log line."""
    return {"ctx": fields}


def create_app() -> Flask:
    app = Flask(__name__)
    bookings: dict[int, dict] = {}
    taken: set[tuple[str, str, int]] = set()      # (pitch, day, hour) already booked
    lock = threading.Lock()
    counter = {"next_id": 1}

    @app.before_request
    def start_clock():
        g.t0 = time.perf_counter()

    @app.after_request
    def observe(response):
        if request.path == "/metrics":
            return response
        seconds = time.perf_counter() - g.get("t0", time.perf_counter())
        route = request.url_rule.rule if request.url_rule else "unmatched"
        HTTP_REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        HTTP_LATENCY.labels(request.method, route).observe(seconds)
        if request.path != "/health":   # keep health checks out of the logs (too noisy)
            log.info("request done", extra=ctx(method=request.method, path=request.path,
                                               status=response.status_code,
                                               ms=round(seconds * 1000, 1)))
        return response

    # ---------------- business endpoints ----------------
    @app.get("/pitches")
    def list_pitches():
        slow = request.args.get("slow", type=float)
        if slow:
            slow = min(slow, 5.0)
            log.warning("slow request requested", extra=ctx(seconds=slow))
            time.sleep(slow)
        if request.args.get("crash"):
            raise RuntimeError("pitch schedule store unavailable (simulated)")
        day = request.args.get("day", date.today().isoformat())
        with lock:
            result = [
                {"id": pid, **info,
                 "free_hours": [h for h in OPEN_HOURS if (pid, day, h) not in taken]}
                for pid, info in PITCHES.items()
            ]
        return jsonify(day=day, pitches=result)

    @app.post("/bookings")
    def create_booking():
        body = request.get_json(silent=True) or {}
        pitch, day, hour, team = body.get("pitch"), body.get("day"), body.get("hour"), body.get("team")

        problem = None
        if pitch not in PITCHES:
            problem = f"unknown pitch {pitch!r}"
        elif not isinstance(hour, int) or hour not in OPEN_HOURS:
            problem = "hour must be an integer between 16 and 23"
        elif not team:
            problem = "team is required"
        else:
            try:
                date.fromisoformat(str(day))
            except ValueError:
                problem = "day must be YYYY-MM-DD"
        if problem:
            log.warning("booking rejected", extra=ctx(reason=problem, body=body))
            return jsonify(error=problem), 400

        slot = (pitch, day, hour)
        with lock:
            if slot in taken:
                BOOKING_CONFLICTS.labels(pitch).inc()
                log.warning("booking conflict: slot already taken",
                            extra=ctx(pitch=pitch, day=day, hour=hour, team=team))
                return jsonify(error="this pitch is already booked at that hour"), 409
            booking = {"id": counter["next_id"], "pitch": pitch, "day": day, "hour": hour,
                       "team": team, "price": PITCHES[pitch]["price_per_hour"]}
            bookings[booking["id"]] = booking
            taken.add(slot)
            counter["next_id"] += 1
            ACTIVE_BOOKINGS.set(len(bookings))
        BOOKINGS_MADE.labels(pitch).inc()
        log.info("booking created", extra=ctx(booking_id=booking["id"], pitch=pitch, hour=hour, team=team))
        return jsonify(booking), 201

    @app.get("/bookings/<int:booking_id>")
    def get_booking(booking_id: int):
        with lock:
            booking = bookings.get(booking_id)
        if booking is None:
            log.warning("booking not found", extra=ctx(booking_id=booking_id))
            return jsonify(error="booking not found"), 404
        return jsonify(booking)

    @app.delete("/bookings/<int:booking_id>")
    def cancel_booking(booking_id: int):
        with lock:
            booking = bookings.pop(booking_id, None)
            if booking:
                taken.discard((booking["pitch"], booking["day"], booking["hour"]))
            ACTIVE_BOOKINGS.set(len(bookings))
        if booking is None:
            log.warning("cancel failed: booking not found", extra=ctx(booking_id=booking_id))
            return jsonify(error="booking not found"), 404
        log.info("booking cancelled", extra=ctx(booking_id=booking_id, pitch=booking["pitch"]))
        return "", 204

    # ---------------- operations endpoints ----------------
    @app.get("/health")
    def health():
        return jsonify(status="ok", service="pitchbook", version=VERSION, owner=STUDENT)

    @app.get("/metrics")
    def metrics():
        return generate_latest(), 200, {"Content-Type": CONTENT_TYPE_LATEST}

    @app.errorhandler(Exception)
    def on_error(exc):
        log.error("unhandled exception", exc_info=exc, extra=ctx(path=request.path, error=str(exc)))
        return jsonify(error="internal server error"), 500

    log.info("PitchBook started", extra=ctx(version=VERSION))
    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
