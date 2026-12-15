"""Executable examples used to generate the public Error Codes reference."""

from textwrap import dedent


def example_sources(en: bool = False) -> dict[str, str]:
    """Return exactly the code displayed in each language's code block."""
    base = "https://adp-global.laiye.com" if en else "https://adp.laiye.com"
    bash = r'''
        # Requires Bash, curl, and jq. Sends one GET; no automatic retries.
        base="${ADP_BASE_URL:-__BASE__}"
        base="${base%/}"
        key="${ADP_API_KEY:-}"
        if [[ -z "${key//[[:space:]]/}" ]]; then
          echo "Set ADP_API_KEY first: ${base}?from=getkey (same region)" >&2
          exit 1
        fi
        if [[ "$key" == *$'\r'* || "$key" == *$'\n'* ]]; then
          echo 'Invalid ADP_API_KEY; remove line breaks' >&2; exit 1
        fi
        command -v jq >/dev/null || { echo 'Install jq first' >&2; exit 1; }
        umask 077
        response_file=$(mktemp) || exit 1
        trap 'rm -f -- "$response_file"' EXIT
        # No --location: do not forward the Key through a redirect.
        if ! status=$(curl --silent --show-error --max-time 30 \
          --output "$response_file" --write-out '%{http_code}' \
          --header "X-API-KEY: $key" \
          "$base/open/agentic_doc_processor/laiye/v1/webhook/events"); then
          echo 'Network/timeout; stopped without retry' >&2; exit 1
        fi
        if [[ ! "$status" =~ ^2[0-9][0-9]$ ]]; then
          # Inspect response_file privately in your handler; do not dump it.
          echo "HTTP $status; inspect detail securely" >&2; exit 1
        fi
        jq -e 'type == "object"' "$response_file" >/dev/null 2>&1 || {
          echo 'Expected a JSON object' >&2; exit 1;
        }
        jq -e 'has("code") and (.code == "success" or .code == 200) and (.error == null)' \
          "$response_file" >/dev/null 2>&1 || {
          echo 'Business failure; inspect code/message/tips/error securely' >&2; exit 1;
        }
        jq -e '.data | if type == "object" then .events | type == "array" else false end' \
          "$response_file" >/dev/null 2>&1 || {
          echo 'Unexpected event response' >&2; exit 1;
        }
        echo 'Connection and authentication succeeded'
    '''
    python = r'''
        # Python 3 standard library. Sends one GET; no automatic retries.
        import json
        import os
        from http.client import HTTPException
        from urllib.error import HTTPError, URLError
        from urllib.request import HTTPRedirectHandler, Request, build_opener

        class APIError(Exception):
            def __init__(self, message, details=None):
                super().__init__(message)
                self.details = details  # Inspect privately; never dump credentials/documents.

        def check_response(status, text):
            if not 200 <= status < 300:
                raise APIError(f"HTTP {status}; inspect detail securely", text)
            try:
                result = json.loads(text)
            except (ValueError, UnicodeError):
                raise APIError("Expected a JSON object", text) from None
            if not isinstance(result, dict):
                raise APIError("Expected a JSON object", result)
            if "code" not in result or result["code"] not in ("success", 200) or result.get("error") is not None:
                raise APIError("Business failure; inspect code/message/tips/error securely", result)
            return result

        def check_task(result, kind):
            # Use only with an existing processing response; performs no request.
            states = {
                "document": (4, (0, 1, 2)),
                "workflow": ("succeeded", ("pending", "running")),
                "classification": ("success", ("pending", "running")),
                "routing": ("success", ("pending", "running")),
            }
            if not isinstance(kind, str) or kind not in states:
                raise APIError("Choose the endpoint's task kind; conversion is excluded")
            if (not isinstance(result, dict) or result.get("code") not in ("success", 200)
                    or result.get("error") is not None):
                raise APIError("Business failure; inspect response securely", result)
            data = result.get("data")
            if not isinstance(data, dict):
                raise APIError("Expected task data object", result)
            status = data.get("status")
            if (kind == "document" and type(status) is not int) or (
                kind != "document" and not isinstance(status, str)
            ):
                raise APIError("Unexpected task status type", data)
            success, pending = states[kind]
            if status == success:
                return True
            if status in pending:
                return False  # Keep the existing ID; query later with a deadline.
            if kind == "routing" and status == "partial_success":
                raise APIError("Partial success; inspect extraction_result[].object_values[].error", data)
            raise APIError("Task not successful; inspect status/message/error securely", data)

        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None  # Do not forward the Key to another location.

        def main():
            base = os.getenv("ADP_BASE_URL", "__BASE__").strip().rstrip("/")
            key = os.getenv("ADP_API_KEY", "").strip()
            if not key:
                raise APIError(f"Set ADP_API_KEY first: {base}?from=getkey (same region)")
            if "\r" in key or "\n" in key:
                raise APIError("Invalid ADP_API_KEY; remove line breaks")
            if not base:
                raise APIError("Set ADP_BASE_URL to the Key's region")
            request = Request(
                base + "/open/agentic_doc_processor/laiye/v1/webhook/events",
                headers={"X-API-KEY": key},
            )
            try:
                with build_opener(NoRedirect()).open(request, timeout=30) as response:
                    status, text = response.status, response.read()
            except HTTPError as error:
                try:
                    status, text = error.code, error.read()
                except (OSError, HTTPException, ValueError):
                    raise APIError("Could not read HTTP response; stopped without retry") from None
            except (URLError, OSError, HTTPException):
                raise APIError("Network/timeout; stopped without retry") from None
            result = check_response(status, text)
            data = result.get("data")
            if not isinstance(data, dict) or not isinstance(data.get("events"), list):
                raise APIError("Unexpected event response", result)
            print("Connection and authentication succeeded")

        if __name__ == "__main__":
            try:
                main()
            except APIError as error:
                raise SystemExit(str(error)) from None
            except ValueError:
                raise SystemExit("Invalid local configuration; check ADP_BASE_URL and ADP_API_KEY") from None
    '''
    javascript = r'''
        // Node.js 20+. Sends one GET; no automatic retries.
        class APIError extends Error {
          constructor(message, details) {
            super(message);
            this.details = details; // Inspect privately; never dump credentials/documents.
          }
        }

        function checkResponse(status, text) {
          if (status < 200 || status >= 300) {
            throw new APIError(`HTTP ${status}; inspect detail securely`, text);
          }
          let result;
          try { result = JSON.parse(text); }
          catch { throw new APIError("Expected a JSON object", text); }
          if (!result || typeof result !== "object" || Array.isArray(result)) {
            throw new APIError("Expected a JSON object", result);
          }
          if (!Object.hasOwn(result, "code") || !["success", 200].includes(result.code) || result.error != null) {
            throw new APIError("Business failure; inspect code/message/tips/error securely", result);
          }
          return result;
        }

        async function main() {
          const base = (process.env.ADP_BASE_URL ?? "__BASE__").trim().replace(/\/+$/, "");
          const key = (process.env.ADP_API_KEY ?? "").trim();
          if (!key) throw new APIError(`Set ADP_API_KEY first: ${base}?from=getkey (same region)`);
          if (/[\r\n]/.test(key)) throw new APIError("Invalid ADP_API_KEY; remove line breaks");
          if (!base) throw new APIError("Set ADP_BASE_URL to the Key's region");
          let response, text;
          try {
            response = await fetch(
              `${base}/open/agentic_doc_processor/laiye/v1/webhook/events`,
              { headers: { "X-API-KEY": key }, redirect: "manual", signal: AbortSignal.timeout(30000) }
            );
            text = await response.text();
          } catch { throw new APIError("Network/timeout; stopped without retry"); }
          const result = checkResponse(response.status, text);
          if (!result.data || typeof result.data !== "object" || Array.isArray(result.data)
              || !Array.isArray(result.data.events)) {
            throw new APIError("Unexpected event response", result);
          }
          console.log("Connection and authentication succeeded");
        }

        try { await main(); }
        catch (error) {
          console.error(error.message); // Do not print error.details or the request headers.
          process.exitCode = 1;
        }
    '''
    return {
        name: dedent(source).strip().replace("__BASE__", base)
        for name, source in (("bash", bash), ("python", python), ("javascript", javascript))
    }


def examples(en: bool) -> list[str]:
    """Render localized prose and the shared executable examples as MDX lines."""
    if en:
        lines = [
            "These examples send one read-only `webhook/events` request for initial setup or troubleshooting, not before every business call. They do not query credits or submit a processing task. Set `ADP_BASE_URL` and obtain the API Key from the same region; no example automatically tries another region or follows a redirect.",
            "",
            "Bash requires `curl` and `jq`; Python uses only its standard library; JavaScript requires Node.js 20+. Each example stops on an error without retrying, including a non-null top-level `error`. The read-only event endpoint is not included in the new detail scope. To reuse a helper for supported document responses, inspect `error.code/retryable/fix` privately in your handler before exit; the examples do not print them. `APIError` and its `details` property are local helpers, not additional server response fields.",
            "",
        ]
    else:
        lines = [
            "以下示例仅在首次接入或排障时发送一次只读 `webhook/events` 请求，不是每次业务调用的前置步骤。不会查询积分或提交处理任务。`ADP_BASE_URL` 与 API Key 必须来自同一区域；示例不会自动切换区域试探，也不会跟随重定向。",
            "",
            "Bash 需安装 `curl` 和 `jq`；Python 仅使用标准库；JavaScript 需 Node.js 20+。遇到错误均停止本次请求，不自动重试，包括非空的顶层 `error`。只读事件接口不属于新增明细范围；将辅助函数复用于已支持的文档响应时，可在退出前私下检查 `error.code/retryable/fix`，示例不直接打印。`APIError` 和 `details` 是本地辅助定义，不是服务端新增字段。",
            "",
        ]
    lines.extend(["<CodeGroup>"])
    for language, source in example_sources(en).items():
        label = {"bash": "cURL", "python": "Python", "javascript": "JavaScript"}[language]
        lines.extend([f"```{language} {label}", *source.splitlines(), "```", ""])
    lines.extend(["</CodeGroup>", ""])
    if en:
        lines.append("The Python `check_task(result, kind)` helper is optional and uses an existing processing response, not the event catalog: choose `document`, `workflow`, `classification`, or `routing` from the endpoint you called. `True` means the documented success state, `False` means query the existing ID later with a deadline; exceptions require inspecting the saved details, including failed routing instances, and never automatically resubmitting.")
    else:
        lines.append("Python 的 `check_task(result, kind)` 可用于已有处理响应，不用于事件目录；按所调用接口选择 `document`、`workflow`、`classification` 或 `routing`。返回 `True` 表示达到该能力的成功状态，`False` 表示保留原 ID 并在截止期限内稍后查询；异常时检查保留的详情（包括路由失败实例），不自动重新提交。")
    return lines
