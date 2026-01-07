"""Reference Test Pack Manager.

Handles curated and generated pack modes with proper isolation.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING


if TYPE_CHECKING:
    from src.contracts.mdpt_models import ReferencePackRef


@dataclass
class PackConfig:
    """Configuration for a reference pack."""

    pack_id: str
    pack_version: str
    diagnosis: str
    region: str
    definition_file_path: str | None = None
    dictionary_path: str | None = None


class ReferencePackError(Exception):
    """Error with reference pack operations."""

    pass


class ReferencePackManager:
    """Manages reference test packs (curated and generated).

    Rules for generated_pack mode:
    - Never modify files inside mdpt-main/
    - All patches occur only on copies inside temp workdir
    - Store generated suite as artifact for reuse
    """

    def __init__(
        self,
        curated_packs_dir: str | Path | None = None,
        mdpt_repo_path: str | Path | None = None,
    ) -> None:
        """Initialize the manager.

        Args:
            curated_packs_dir: Directory containing curated packs
            mdpt_repo_path: Path to mdpt-main repository
        """
        self._curated_packs_dir = Path(curated_packs_dir) if curated_packs_dir else None
        self._mdpt_repo_path = Path(mdpt_repo_path) if mdpt_repo_path else None

    def check_curated_pack_available(self, pack_id: str) -> bool:
        """Check if a curated pack is available.

        Args:
            pack_id: Pack identifier

        Returns:
            True if pack exists
        """
        if self._curated_packs_dir is None:
            return False

        pack_path = self._curated_packs_dir / pack_id
        return pack_path.is_dir()

    def load_curated_pack(self, pack_id: str, pack_version: str) -> PackConfig:
        """Load a curated pack configuration.

        Args:
            pack_id: Pack identifier
            pack_version: Pack version

        Returns:
            PackConfig for the pack

        Raises:
            ReferencePackError: If pack not found
        """
        if self._curated_packs_dir is None:
            raise ReferencePackError("Curated packs directory not configured")

        pack_path = self._curated_packs_dir / pack_id
        if not pack_path.is_dir():
            raise ReferencePackError(f"Pack not found: {pack_id}")

        # Load pack metadata
        meta_path = pack_path / "pack.json"
        if meta_path.exists():
            with open(meta_path) as f:
                meta = json.load(f)
                return PackConfig(
                    pack_id=pack_id,
                    pack_version=pack_version,
                    diagnosis=meta.get("diagnosis", "Unknown"),
                    region=meta.get("region", "Unknown"),
                    definition_file_path=str(pack_path / "definition.json")
                    if (pack_path / "definition.json").exists()
                    else None,
                    dictionary_path=str(pack_path / "dictionary.csv")
                    if (pack_path / "dictionary.csv").exists()
                    else None,
                )

        # Fall back to minimal config
        return PackConfig(
            pack_id=pack_id,
            pack_version=pack_version,
            diagnosis=pack_id,
            region="Unknown",
        )

    def check_generated_pack_prerequisites(self) -> tuple[bool, str | None]:
        """Check if prerequisites for generated_pack mode are met.

        Returns:
            Tuple of (prerequisites_met, reason_if_not)
        """
        required_vars = [
            "AZURE_API_KEY_4o",
            "AZURE_ENDPOINT_4o",
            "GOOGLE_API_KEY",
            "GOOGLE_SEARCH_ENGINE_ID",
        ]

        missing = [var for var in required_vars if not os.environ.get(var)]

        if missing:
            return False, f"Missing environment variables: {', '.join(missing)}"

        if self._mdpt_repo_path is None or not self._mdpt_repo_path.is_dir():
            return False, "MDPT repository not configured or not found"

        return True, None

    def compute_reference_pack_version(
        self,
        definition_content: str,
        dictionary_content: str,
        diagnosis: str,
        region: str,
    ) -> str:
        """Compute a version hash for a generated pack.

        Used for idempotency and caching.

        Args:
            definition_content: Content of definition file
            dictionary_content: Content of dictionary file
            diagnosis: Diagnosis name
            region: Region

        Returns:
            Version hash (32-char hex)
        """
        hasher = hashlib.sha256()
        hasher.update(definition_content.encode("utf-8"))
        hasher.update(dictionary_content.encode("utf-8"))
        hasher.update(diagnosis.encode("utf-8"))
        hasher.update(region.encode("utf-8"))
        return hasher.hexdigest()[:32]

    def prepare_generated_pack_workdir(
        self,
        definition_file_uri: str,
        dictionary_uri: str,
        diagnosis: str,
        region: str,
    ) -> tuple[Path, str]:
        """Prepare a temporary workdir for generated pack execution.

        Creates isolated copy of necessary files.
        NEVER modifies files inside mdpt-main/.

        Args:
            definition_file_uri: URI to definition file
            dictionary_uri: URI to dictionary file
            diagnosis: Diagnosis name
            region: Region

        Returns:
            Tuple of (workdir_path, reference_pack_version)

        Raises:
            ReferencePackError: On failure
        """
        if self._mdpt_repo_path is None:
            raise ReferencePackError("MDPT repository not configured")

        # Create temp workdir
        workdir = Path(tempfile.mkdtemp(prefix="mdpt_workdir_"))

        try:
            # Copy MDPT scripts to workdir (not modify originals)
            scripts_to_copy = [
                "evaluate_data.py",
                "get_theoretical_vals.py",
                "ask_gpt.py",
                "query_google.py",
            ]

            for script in scripts_to_copy:
                src = self._mdpt_repo_path / script
                if src.exists():
                    shutil.copy(src, workdir / script)

            # Create definitions directory
            defs_dir = workdir / "definitions_and_dictionaries"
            defs_dir.mkdir(exist_ok=True)

            # Copy definition and dictionary files
            def_src = self._resolve_uri(definition_file_uri)
            dict_src = self._resolve_uri(dictionary_uri)

            if def_src.exists():
                shutil.copy(def_src, defs_dir / "definition.json")
            if dict_src.exists():
                shutil.copy(dict_src, defs_dir / "dictionary.csv")

            # Read file contents for version hash
            def_content = def_src.read_text() if def_src.exists() else ""
            dict_content = dict_src.read_text() if dict_src.exists() else ""

            version = self.compute_reference_pack_version(
                def_content, dict_content, diagnosis, region
            )

            return workdir, version

        except Exception as e:
            # Clean up on failure
            shutil.rmtree(workdir, ignore_errors=True)
            raise ReferencePackError(f"Failed to prepare workdir: {e}") from e

    def _resolve_uri(self, uri: str) -> Path:
        """Resolve a URI to a local path."""
        if uri.startswith("file://"):
            path_str = uri[7:]
            if path_str.startswith("/") and len(path_str) > 2 and path_str[2] == ":":
                path_str = path_str[1:]
            return Path(path_str)
        return Path(uri)

