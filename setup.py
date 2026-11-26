from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="entrolytics-flask",
    version="2.2.0",
    author="Entrolytics",
    author_email="hey@entrolytics.dev",
    description="Flask middleware for Entrolytics - First-party growth analytics for the edge",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/entrolytics/flask-middleware",
    project_urls={
        "Bug Tracker": "https://github.com/entrolytics/flask-middleware/issues",
        "Documentation": "https://entrolytics.dev",
    },
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Programming Language :: Python :: 3.14",
        "Framework :: Flask",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    packages=find_packages(),
    python_requires=">=3.11",
    install_requires=[
        "Flask>=2.0.0",
        "requests>=2.28.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "black>=23.0.0",
            "mypy>=1.0.0",
            "ruff>=0.1.0",
        ],
    },
)
