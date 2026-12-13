import concurrent.futures
import logging
import math
import os
import socket
import time

import requests
from flask import Flask, jsonify, request

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

APP_VERSION = os.getenv("APP_VERSION", "2.0")
MAX_COMPUTE_SECONDS = 15.0


def is_prime(n: int) -> bool:
    if n < 2:
        return False
    if n == 2:
        return True
    if n % 2 == 0:
        return False
    limit = math.isqrt(n)
    for i in range(3, limit + 1, 2):
        if n % i == 0:
            return False
    return True


def compute_primes_for_duration(duration_seconds: float) -> tuple[int, float]:
    start = time.monotonic()
    count = 0
    candidate = 2
    while (time.monotonic() - start) < duration_seconds:
        if is_prime(candidate):
            count += 1
        candidate += 1
    elapsed = round(time.monotonic() - start, 2)
    return count, elapsed


@app.route("/api/message", methods=["GET"])
def api_message():
    return jsonify(
        {
            "message": "Hello from Python v2.0!",
            "application": "Kubernetes homework",
        }
    )


@app.route("/api/info", methods=["GET"])
def api_info():
    return jsonify(
        {
            "hostname": socket.gethostname(),
            "version": APP_VERSION,
        }
    )


@app.route("/api/compute", methods=["GET"])
def api_compute():
    raw_seconds = request.args.get("seconds", default="5")
    try:
        seconds = float(raw_seconds)
    except ValueError:
        seconds = 5.0

    seconds = max(0.1, min(seconds, MAX_COMPUTE_SECONDS))
    prime_count, elapsed = compute_primes_for_duration(seconds)

    return jsonify(
        {
            "hostname": socket.gethostname(),
            "execution_time": elapsed,
            "calculation": "prime numbers",
            "result": prime_count,
        }
    )


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "healthy"}), 200


def send_compute_request(url: str, duration: float, req_id: int) -> None:
    timeout = max(duration + 15.0, 20.0)
    try:
        resp = requests.get(
            f"{url.rstrip('/')}/api/compute",
            params={"seconds": duration},
            timeout=timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        logger.info(
            "Request #%d OK | status=%d | backend=%s | exec_time=%ss | primes=%s",
            req_id,
            resp.status_code,
            data.get("hostname"),
            data.get("execution_time"),
            data.get("result"),
        )
    except requests.RequestException as exc:
        logger.error("Request #%d FAILED | error=%s", req_id, exc)


def run_load_generator() -> None:
    backend_url = os.environ["BACKEND_URL"]
    request_interval = float(os.environ["REQUEST_INTERVAL"])
    compute_duration = float(os.environ["COMPUTE_DURATION"])
    concurrent_requests = int(os.environ["CONCURRENT_REQUESTS"])

    logger.info(
        "Starting load-generator | BACKEND_URL=%s | REQUEST_INTERVAL=%ss | "
        "COMPUTE_DURATION=%ss | CONCURRENT_REQUESTS=%d",
        backend_url,
        request_interval,
        compute_duration,
        concurrent_requests,
    )

    batch = 0
    while True:
        batch += 1
        logger.info("Starting batch #%d (%d concurrent requests)", batch, concurrent_requests)
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrent_requests) as executor:
            futures = [
                executor.submit(send_compute_request, backend_url, compute_duration, i + 1)
                for i in range(concurrent_requests)
            ]
            concurrent.futures.wait(futures)
        logger.info("Batch #%d finished. Sleeping %ss...", batch, request_interval)
        time.sleep(request_interval)


if __name__ == "__main__":
    mode = os.getenv("APP_MODE", "server").strip().lower()
    if mode == "load-generator":
        run_load_generator()
    elif mode == "server":
        app.run(host="0.0.0.0", port=5000, threaded=True)
    else:
        raise ValueError(f"Unsupported APP_MODE: {mode}")
