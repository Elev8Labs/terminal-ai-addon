#!/usr/bin/env python3
"""Setup script for Owl Terminal Copilot.

Owl is installed via the custom install.py script for proper permission handling.
This setup.py is provided for reference and optional pip installation.
"""

from setuptools import setup, find_packages
import os

# Read README for long description
def read_file(filename):
    with open(os.path.join(os.path.dirname(__file__), filename), encoding="utf-8") as f:
        return f.read()

setup(
    name="owl-terminal-copilot",
    version="1.0.0",
    author="Owl Contributors",
    author_email="",
    description="Local terminal copilot with offline-first design",
    long_description=read_file("README.md"),
    long_description_content_type="text/markdown",
    url="https://github.com/yourusername/owl",
    license="MIT",
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    python_requires=">=3.9",
    install_requires=[
        "Pillow>=10.0.0",
    ],
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "Intended Audience :: System Administrators",
        "Topic :: System :: Shells",
        "Topic :: Utilities",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: OS Independent",
    ],
    keywords="terminal copilot ai assistant ollama offline local",
    project_urls={
        "Bug Reports": "https://github.com/yourusername/owl/issues",
        "Source": "https://github.com/yourusername/owl",
    },
)
