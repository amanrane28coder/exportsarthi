import os


def pytest_configure() -> None:
    """Keep backend tests isolated from developer .env files."""
    os.environ["DEMO_MODE"] = "true"
    os.environ["AI_PROVIDER"] = "none"
    os.environ["AI_PROVIDER_API_KEY"] = ""
