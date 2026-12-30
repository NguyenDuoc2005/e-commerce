"""Finite, content-free Prometheus exposition without dynamic identity labels."""

from threading import Lock


class Metrics:
    TYPES = {
        "chatbot_accepted_total": "counter",
        "chatbot_limit_rejections_total": "counter",
        "chatbot_input_tokens_total": "counter",
        "chatbot_output_tokens_total": "counter",
        "chatbot_usage_unknown_total": "counter",
        "chatbot_turns_recovered_total": "counter",
        "chatbot_cleanup_deleted_total": "counter",
        "chatbot_cleanup_errors_total": "counter",
        "chatbot_expired_backlog": "gauge",
        "chatbot_cleanup_last_success_timestamp_seconds": "gauge",
        "chatbot_model_requests_total": "counter",
        "chatbot_tool_calls_total": "counter",
        "chatbot_reply_errors_total": "counter",
        "chatbot_reply_duration_seconds_sum": "counter",
        "chatbot_reply_duration_seconds_count": "counter",
        "chatbot_privacy_rejections_total": "counter",
    }

    def __init__(self):
        self.lock = Lock()
        self.values = {name: 0 for name in self.TYPES}

    def add(self, name, value=1):
        with self.lock:
            self.values[name] += value

    def set(self, name, value):
        with self.lock:
            self.values[name] = value

    def render(self):
        with self.lock:
            return "".join(f"# TYPE {name} {kind}\n{name} {self.values[name]}\n"
                           for name, kind in self.TYPES.items())
