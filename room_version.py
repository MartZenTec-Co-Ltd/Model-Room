"""The public version used by the application, Windows metadata and release tooling."""
VERSION = "1.8.0-beta.1"
WINDOWS_VERSION = "1.8.0.1"
RELEASE_CHANNEL = "beta"

if __name__ == "__main__":
    import sys
    print(WINDOWS_VERSION if '--windows' in sys.argv else VERSION)
