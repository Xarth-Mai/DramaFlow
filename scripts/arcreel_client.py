"""ArcReel v0.38.0 MCP and native project endpoints."""

import json
import uuid
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ArcReelError(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


class ArcReel:
    def __init__(self, url, api_key, timeout=35):
        endpoint = urlsplit(url)
        if not endpoint.netloc or endpoint.username or endpoint.password or endpoint.query or endpoint.fragment:
            raise ValueError("ARCREEL_MCP_URL must be a complete MCP URL without credentials or query")
        if endpoint.scheme != "https" and not (
            endpoint.scheme == "http" and endpoint.hostname in {"127.0.0.1", "::1", "localhost"}
        ):
            raise ValueError("ARCREEL_MCP_URL must use HTTPS or loopback HTTP")
        if not api_key:
            raise ValueError("ARCREEL_API_KEY is required")
        self.url = url
        self.origin = f"{endpoint.scheme}://{endpoint.netloc}"
        self.key = api_key
        self.timeout = timeout

    def request(self, url, document=None):
        body = None if document is None else json.dumps(document, ensure_ascii=False).encode()
        request = Request(url, data=body, headers={
            "Authorization": f"Bearer {self.key}",
            "Accept": "application/json, text/event-stream",
            "Content-Type": "application/json",
        })
        try:
            with build_opener(NoRedirect()).open(request, timeout=self.timeout) as response:
                if response.headers.get_content_type() != "text/event-stream":
                    return json.load(response)
                event = []
                for line_bytes in response:
                    line = line_bytes.decode().rstrip("\r\n")
                    if line.startswith("data:"):
                        event.append(line[5:].lstrip())
                    if not line and event:
                        message = json.loads("\n".join(event))
                        if message.get("id") == document["id"]:
                            return message
                        event.clear()
                raise ArcReelError("mcp_response_missing")
        except HTTPError as exc:
            raise ArcReelError(f"http_{exc.code}") from None
        except (URLError, OSError, ValueError) as exc:
            raise ArcReelError(type(exc).__name__) from None

    def tool(self, name, args):
        request_id = uuid.uuid4().hex
        response = self.request(self.url, {
            "jsonrpc": "2.0", "id": request_id, "method": "tools/call",
            "params": {"name": name, "arguments": args},
        })
        if response.get("id") != request_id or "error" in response:
            raise ArcReelError(f"mcp_rpc_{response.get('error', {}).get('code', 'invalid_result')}")
        result = response.get("result", {})
        value = result.get("structuredContent") or {}
        if result.get("isError"):
            problem = value.get("problem") or {}
            raise ArcReelError(problem.get("code", "mcp_tool_error"))
        if not isinstance(value, dict) or not value:
            raise ArcReelError("mcp_structured_result_missing")
        return value

    def get(self, relative, **query):
        suffix = "?" + urlencode(query) if query else ""
        return self.request(self.origin + "/api/v1/" + relative + suffix)

    def preview_asset_sheets(self, project, episode):
        url = self.origin + f"/api/v1/projects/{quote(project, safe='')}/asset-sheets/batch/preview"
        return self.request(url, {"episode_id": episode})

    def create_styled_project(self, args):
        return self.request(self.origin + "/api/v1/projects", args)

    def usage(self, project):
        # Provider calls with an absent price remain explicitly unpriced
        costs = {}
        seen = set()
        filters = {"project_name": project, "view": "generation", "limit": 200}
        while True:
            page = self.get("usage/records", **filters)
            for item in page["items"]:
                if item["id"] in seen:
                    continue
                seen.add(item["id"])
                key = (item["provider"], item["model"], item["media_type"], item["currency"])
                summary = costs.setdefault(key, {"amount": None, "priced_calls": 0, "unpriced_calls": 0, "calls": 0})
                summary["calls"] += 1
                if item["cost_amount"] is None:
                    summary["unpriced_calls"] += 1
                else:
                    summary["priced_calls"] += 1
                    summary["amount"] = round((summary["amount"] or 0) + item["cost_amount"], 8)
            cursor = page.get("next_cursor")
            if not cursor:
                return [dict(zip(("provider", "model", "media_type", "currency"), key), **cost)
                        for key, cost in sorted(costs.items())]
            if cursor == filters.get("cursor"):
                raise ArcReelError("usage_pagination_stalled")
            filters["cursor"] = cursor
