# Contributing to Owl

Thank you for your interest in contributing to Owl! This document provides guidelines for contributing.

## Code of Conduct

- Be respectful and inclusive
- Focus on what is best for the community
- Show empathy towards other community members

## How to Contribute

### Reporting Bugs

Before creating bug reports, please check the existing issues to avoid duplicates. When creating a bug report:

- Use a clear and descriptive title
- Provide as much detail as possible
- Include steps to reproduce
- Describe the expected behavior
- Describe the actual behavior
- Include your OS, Python version, and Owl version

### Suggesting Enhancements

Enhancement suggestions are welcome! Please:

- Use a clear and descriptive title
- Provide a detailed description of the suggested enhancement
- Explain why this enhancement would be useful
- Provide examples of how the enhancement would be used

### Pull Requests

1. Fork the repository
2. Create a branch for your feature or bugfix
3. Make your changes
4. Add tests if applicable
5. Ensure the code follows the existing style
6. Update documentation if needed
7. Submit a pull request with a clear description

## Development Setup

1. Clone the repository
2. Create a virtual environment: `python3 -m venv venv`
3. Activate the virtual environment:
   - Linux/Mac: `source venv/bin/activate`
   - Windows: `venv\Scripts\activate`
4. Install dependencies: `pip install -r requirements.txt`
5. Run the installer: `python3 install.py`
6. Test your changes

## Coding Standards

- Follow PEP 8 style guidelines
- Write clear, concise comments
- Keep functions focused and small
- Handle errors gracefully
- Respect user privacy and security

## Privacy and Security

Owl is designed with privacy as a core principle. When contributing:

- Never add code that sends data to remote servers without explicit user consent
- Never add telemetry or analytics
- Ensure all data stays local unless explicitly approved by the user
- Be transparent about what data is collected and how it's used
- Test that HTTP proxies are bypassed for local Ollama traffic

## Testing

- Test on both Linux and Windows when possible
- Test with different Python versions (3.9+)
- Test with and without shell integration
- Test with Ollama installed and not installed
- Test permission refusals

## Documentation

- Keep README.md up to date
- Document new features
- Update installation instructions if the process changes
- Add examples for new features

## License

By contributing, you agree that your contributions will be licensed under the MIT License.
