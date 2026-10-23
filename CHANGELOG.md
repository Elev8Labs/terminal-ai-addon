# Changelog

All notable changes to Owl will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Comprehensive prerequisite checks (Python version, Tkinter, Ollama)
- Enhanced installer with better error handling and user feedback
- Detailed installation summary showing all changes made
- Verification step to ensure setup is complete
- Better uninstaller with clear progress feedback
- PowerShell marker support in uninstaller
- Manual usage instructions for users without shell integration
- Contributing guidelines
- MIT License
- Comprehensive .gitignore

### Changed
- Improved installer UX with section headers and progress indicators
- Better error messages with actionable suggestions
- Graceful fallbacks for failed optional steps
- Enhanced README with quick start and detailed installation sections
- Fixed directory name case consistency in paths.py

### Fixed
- Uninstaller now handles both Unix and PowerShell shell config markers
- Better error handling in directory/file operations

## [1.0.0] - Initial Release

### Features
- Local terminal copilot with offline-first design
- Shell integration for bash, zsh, and PowerShell
- GUI window for AI responses using Tkinter
- Local Ollama integration (elev8labshq/owl model)
- Terminal command capture and context awareness
- Permission-based installation with explicit user consent
- Session memory for command history
- Optional command database for suggestions
- Cross-platform support (Linux and Windows)

### Privacy
- No telemetry or analytics
- All data stays local
- HTTP proxy bypass for local Ollama traffic
- Private session directories with mode 700
- No remote API calls except to local Ollama

### Installation
- Interactive installer with permission prompts
- Virtual environment support
- Shell integration with marked blocks
- Uninstaller for clean removal
