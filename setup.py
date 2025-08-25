"""
Setup script for RAGKit - Comprehensive RAG System
"""

from setuptools import setup, find_packages
from pathlib import Path

# Read the README file
this_directory = Path(__file__).parent
long_description = (this_directory / "README.md").read_text()

# Read requirements
requirements = []
with open("requirements.txt") as f:
    for line in f:
        line = line.strip()
        if line and not line.startswith("#"):
            requirements.append(line)

setup(
    name="ragkit",
    version="1.0.0",
    author="Your Name",
    author_email="your.email@example.com",
    description="A comprehensive RAG system with message history, web components, and file watching",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/ragkit",
    packages=find_packages(),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Topic :: Scientific/Engineering :: Artificial Intelligence",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "Topic :: Text Processing :: Linguistic",
    ],
    python_requires=">=3.8",
    install_requires=requirements,
    extras_require={
        "dev": [
            "pytest>=6.0",
            "pytest-cov>=2.0",
            "black>=21.0",
            "flake8>=3.8",
            "mypy>=0.800",
            "pre-commit>=2.0",
        ],
        "full": [
            "torch>=1.9.0",
            "transformers>=4.20.0",
            "sentence-transformers>=2.2.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "ragkit=main:main",
        ],
    },
    include_package_data=True,
    package_data={
        "ragkit": ["*.json", "*.yaml", "*.yml"],
    },
    keywords=[
        "rag",
        "retrieval-augmented-generation",
        "ai",
        "chatbot",
        "nlp",
        "embeddings",
        "vector-search",
        "chromadb",
        "fastapi",
        "react",
        "django",
    ],
    project_urls={
        "Bug Reports": "https://github.com/yourusername/ragkit/issues",
        "Source": "https://github.com/yourusername/ragkit",
        "Documentation": "https://docs.ragkit.dev",
    },
) 