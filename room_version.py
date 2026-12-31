"""The public version used by the application, Windows metadata and release tooling."""
VERSION = "2.0.0-beta.6"
WINDOWS_VERSION = "2.0.0.6"
RELEASE_CHANNEL = "beta"

if __name__ == "__main__":
    import sys
    print(WINDOWS_VERSION if '--windows' in sys.argv else VERSION)
