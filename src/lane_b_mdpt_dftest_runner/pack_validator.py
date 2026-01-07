"""Pack validation for curated MDPT packs.

Validates pack structure using AST parsing (no code execution).
"""

from __future__ import annotations

import ast
import hashlib
from pathlib import Path
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict, Field


if TYPE_CHECKING:
    pass


class PackManifest(BaseModel):
    """Strict manifest schema for curated packs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    pack_id: str = Field(..., min_length=1, description="Pack identifier")
    diagnosis: str = Field(..., min_length=1, description="Diagnosis name")
    region: str = Field(..., min_length=1, description="Region")
    coding: str = Field(..., min_length=1, description="Coding system (e.g., SNOMED-CT)")
    pack_version: str = Field(..., description="SHA256 hash of pack payload files")
    entrypoint: str = Field(..., min_length=1, description="Filename of data_eval script")
    expected_outputs: list[str] = Field(
        ..., min_length=1, description="Glob patterns for expected output files"
    )


class PackValidationError(Exception):
    """Error validating a curated pack."""

    pass


class PackValidator:
    """Validates curated pack structure without executing code.

    Validation checks:
    1. pack_manifest.json exists and validates against strict schema
    2. entrypoint file exists
    3. entrypoint defines data_eval(data_df, measurement_df, drug_df) function
    4. pack_version matches computed hash of payload files
    5. pack_path is under packs_root (no traversal)
    """

    def validate(self, pack_path: Path, packs_root: Path) -> PackManifest:
        """Validate a curated pack.

        Args:
            pack_path: Path to the pack directory
            packs_root: Root directory for all packs (for traversal check)

        Returns:
            Validated PackManifest

        Raises:
            PackValidationError: If validation fails
        """
        # 1. Check path traversal
        self._check_path_traversal(pack_path, packs_root)

        # 2. Check pack directory exists
        if not pack_path.is_dir():
            raise PackValidationError(f"Pack directory not found: {pack_path}")

        # 3. Load and validate manifest
        manifest = self._load_manifest(pack_path)

        # 4. Check entrypoint exists
        entrypoint_path = pack_path / manifest.entrypoint
        if not entrypoint_path.is_file():
            raise PackValidationError(
                f"Entrypoint file not found: {manifest.entrypoint}"
            )

        # 5. Validate entrypoint defines data_eval function with AST
        self._validate_entrypoint_ast(entrypoint_path)

        # 6. Verify pack_version matches computed hash
        computed_version = self.compute_pack_version(pack_path, manifest)
        if manifest.pack_version != computed_version:
            raise PackValidationError(
                f"pack_version mismatch: manifest={manifest.pack_version}, "
                f"computed={computed_version}"
            )

        return manifest

    def _check_path_traversal(self, pack_path: Path, packs_root: Path) -> None:
        """Ensure pack_path is under packs_root."""
        try:
            resolved_pack = pack_path.resolve()
            resolved_root = packs_root.resolve()
            resolved_pack.relative_to(resolved_root)
        except ValueError as e:
            raise PackValidationError(
                f"Path traversal detected: {pack_path} is not under {packs_root}"
            ) from e

    def _load_manifest(self, pack_path: Path) -> PackManifest:
        """Load and validate pack_manifest.json."""
        import json

        manifest_path = pack_path / "pack_manifest.json"
        if not manifest_path.is_file():
            raise PackValidationError(
                f"pack_manifest.json not found in {pack_path}"
            )

        try:
            with open(manifest_path) as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise PackValidationError(f"Invalid JSON in manifest: {e}") from e

        try:
            return PackManifest.model_validate(data)
        except Exception as e:
            raise PackValidationError(f"Invalid manifest schema: {e}") from e

    def _validate_entrypoint_ast(self, entrypoint_path: Path) -> None:
        """Validate entrypoint defines data_eval function using AST parsing."""
        try:
            source = entrypoint_path.read_text(encoding="utf-8")
        except Exception as e:
            raise PackValidationError(f"Cannot read entrypoint: {e}") from e

        try:
            tree = ast.parse(source, filename=str(entrypoint_path))
        except SyntaxError as e:
            raise PackValidationError(f"Syntax error in entrypoint: {e}") from e

        # Find data_eval function definition
        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef) and node.name == "data_eval":
                # Check it has exactly 3 parameters (excluding self if method)
                args = node.args
                # Count positional args
                num_args = len(args.args)
                if num_args != 3:
                    raise PackValidationError(
                        f"data_eval must have 3 parameters, found {num_args}"
                    )
                return

        raise PackValidationError(
            f"Entrypoint must define data_eval(data_df, measurement_df, drug_df) function"
        )

    def compute_pack_version(self, pack_path: Path, manifest: PackManifest) -> str:
        """Compute pack version hash from payload files.

        EXCLUDES pack_manifest.json to avoid circular hash.
        Includes entrypoint and any .py files referenced.

        Args:
            pack_path: Path to pack directory
            manifest: Pack manifest (for entrypoint name)

        Returns:
            SHA256 hash string prefixed with "sha256:"
        """
        hasher = hashlib.sha256()

        # Get all payload files (all .py files), sorted for determinism
        payload_files: list[Path] = []
        for f in sorted(pack_path.iterdir()):
            if f.is_file() and f.suffix == ".py":
                payload_files.append(f)

        if not payload_files:
            raise PackValidationError("No payload files (.py) found in pack")

        # Hash file contents in sorted order by filename
        for file_path in sorted(payload_files, key=lambda p: p.name):
            content = file_path.read_bytes()
            hasher.update(file_path.name.encode("utf-8"))
            hasher.update(content)

        return f"sha256:{hasher.hexdigest()[:32]}"

