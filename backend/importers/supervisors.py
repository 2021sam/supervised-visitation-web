"""Legacy acquisition publication entry point.

Acquired provider records are private verification resources.
They must never be automatically published.
"""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]

SOURCE = ROOT.parent / "supervised-visitation" / "registry.db"

DESTINATION = ROOT / "data" / "directory.db"


def import_supervisors(
    source_path=SOURCE,
    destination_path=DESTINATION,
):
    """Reject legacy direct acquisition publication."""

    raise RuntimeError(
        "Direct acquisition publication is disabled. "
        "Only eligible, consenting registered providers "
        "may be published through the directory rebuild service."
    )


if __name__ == "__main__":
    from backend.publication.rebuild import rebuild_directory

    print(
        f"Authorized public providers: {rebuild_directory()}"
    )
