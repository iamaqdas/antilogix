from setuptools import setup, find_packages

setup(
    name="sentinel_core",
    version="0.1.0",
    packages=find_packages(),
    include_package_data=True,
    install_requires=[
        "typer",
        "rich",
        "fastapi",
        "uvicorn",
        "openai",
        "pyyaml",
        "python-dotenv",
        "mem0ai",
        "qdrant-client", # Needed for local vector store
        "google-genai",   # Gemini API client
        "jinja2",
        "aiosqlite",
        "mkdocs",
        "mkdocs-material",
        "mkdocstrings[python]"
    ],
)