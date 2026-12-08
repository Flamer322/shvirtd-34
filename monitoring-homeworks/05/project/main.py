import sentry_sdk

sentry_sdk.init(
    dsn="<dsn>",
)

try:
    1 / 0
except Exception as e:
    sentry_sdk.capture_exception(e)

try:
    data: dict = {}
    print(data["random-key"])
except Exception as e:
    sentry_sdk.capture_exception(e)

try:
    int("random-string")
except Exception as e:
    sentry_sdk.capture_exception(e)

sentry_sdk.flush(timeout=5)
