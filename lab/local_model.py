"""Use an explicitly selected loopback model server for text interpretation."""
import json
import urllib.error
import urllib.parse
import urllib.request


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class LocalModel:
    def __init__(self, name, api, origin=None):
        self.name = name
        self.api = api
        self.successes = 0
        self.fallbacks = 0
        self.last_error = None
        origin = origin or ("http://127.0.0.1:11434" if api == "ollama" else "http://127.0.0.1:1234")
        url = urllib.parse.urlsplit(origin)
        if (url.scheme not in ("http", "https") or url.hostname not in ("localhost", "127.0.0.1", "::1")
                or url.username or url.password or url.query or url.fragment or url.path not in ("", "/", "/v1", "/v1/")):
            raise ValueError("Use a loopback server URL such as http://127.0.0.1:11434.")
        url.port  # validate malformed ports before making any calls
        endpoint = "/api/chat" if api == "ollama" else "/v1/chat/completions"
        self.url = urllib.parse.urlunsplit((url.scheme, url.netloc, endpoint, "", ""))
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())

    def __call__(self, prompt, max_tokens=400):
        body = {"model": self.name, "messages": [{"role": "user", "content": prompt}], "stream": False}
        if self.api == "ollama":
            body.update(format="json", think=False, options={"temperature": 0, "num_predict": max_tokens})
        else:
            body.update(temperature=0, max_tokens=max_tokens)
        req = urllib.request.Request(self.url, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with self.opener.open(req, timeout=60) as response:
                result = json.loads(response.read(1_000_000))
            text = (result["message"]["content"] if self.api == "ollama"
                    else result["choices"][0]["message"]["content"])
            payload = self.parse(text)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
            self.fallbacks += 1
            self.last_error = (f"HTTP {error.code}" if isinstance(error, urllib.error.HTTPError)
                               else type(error).__name__)
            return None
        self.successes += 1
        return payload

    @staticmethod
    def parse(text):
        if not isinstance(text, str):
            raise ValueError("Expected a text completion")
        text = text.strip()
        if text.startswith("```") and text.endswith("```"):
            text = text.split("\n", 1)[-1][:-3].strip()
        values = json.loads(text)
        if not isinstance(values, dict):
            raise ValueError("Expected a JSON object")
        shapes = {"rooms": list, "topics": list, "reply": str, "min_type": str,
                  "avoid_floors": list, "prefer_floors": list, "start": str, "end": str}
        parsed = {k: v for k, v in values.items() if k not in shapes or isinstance(v, shapes[k])}
        if "topics" in parsed:
            parsed["topics"] = [topic for topic in parsed["topics"] if isinstance(topic, str)]
        is_notice = "rooms" in parsed
        is_message = bool(parsed.get("topics"))
        is_booking = any(k in parsed for k in ("min_type", "floor", "avoid_floors", "prefer_floors"))
        if not (is_notice or is_message or is_booking):
            raise ValueError("No supported interpretation fields")
        return parsed
