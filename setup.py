from setuptools import setup, find_packages
from pathlib import Path

# 1. Read the README.md file
this_directory = Path(__file__).parent
long_description = (this_directory / "README.md").read_text(encoding="utf-8")

# 2. Setup the package
setup(
    name="antilogix",
    version="0.2.2",
    packages=find_packages(exclude=["tests", "tests.*", "examples", "examples.*"]),
    include_package_data=True,
    install_requires=[
        "typer",
        "rich",
        "fastapi",
        "uvicorn",
        "openai",
        "httpx",
        "pyyaml",
        "PyJWT[crypto]",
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
    long_description=long_description,
    long_description_content_type="text/markdown",
    entry_points={
        'console_scripts': [
            'antilogix=antilogix.cli:app',
        ],
    },
)