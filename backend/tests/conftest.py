import os


def pytest_configure() -> None:
    """Keep backend tests isolated from developer .env files."""
    os.environ["DEMO_MODE"] = "true"
    os.environ["AI_PROVIDER"] = "none"
    os.environ["AI_PROVIDER_API_KEY"] = ""
    # Hermetic tests: ambient proxy variables (some CI/sandbox values are
    # not valid httpx URL patterns) must not break Supabase client creation.
    for name in (
        "http_proxy", "https_proxy", "all_proxy", "no_proxy",
        "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY",
    ):
        os.environ.pop(name, None)
