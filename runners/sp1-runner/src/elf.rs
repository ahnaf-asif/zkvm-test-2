//! Runtime selection and loading of SP1 guest ELF binaries.
//!
//! Resolves either `guest-unpatched` (pure RISC-V ALU) or `guest-precompiled`
//! (`[patch.crates-io]` syscall-accelerated hashing) based on `--precompiles`.

use std::env;
use std::fs;
use std::path::{Path, PathBuf};

use sp1_sdk::Elf;

use crate::constants::{
    CARGO_TARGET_DIR_NAME, ELF_PROFILE_SUBDIR, ELF_TARGET_SUBDIR, ELF_TARGET_TRIPLE,
    ENV_ELF_PRECOMPILED, ENV_ELF_UNPATCHED, GUEST_PRECOMPILED_BIN, GUEST_PRECOMPILED_DIR,
    GUEST_UNPATCHED_BIN, GUEST_UNPATCHED_DIR,
};

/// Selects between the two isolated SP1 guest builds.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum GuestVariant {
    /// Pure RISC-V ALU guest (`runners/sp1-runner/guest-unpatched`).
    Unpatched,
    /// Precompile-accelerated guest (`runners/sp1-runner/guest-precompiled`).
    Precompiled,
}

impl GuestVariant {
    /// Maps the `--precompiles` CLI boolean to a [`GuestVariant`].
    #[must_use]
    pub const fn from_precompiles(precompiles_enabled: bool) -> Self {
        if precompiles_enabled {
            Self::Precompiled
        } else {
            Self::Unpatched
        }
    }

    /// Returns the environment variable that overrides this variant's ELF path.
    #[must_use]
    pub const fn env_var_name(self) -> &'static str {
        match self {
            Self::Unpatched => ENV_ELF_UNPATCHED,
            Self::Precompiled => ENV_ELF_PRECOMPILED,
        }
    }

    /// Returns the isolated guest directory name under `runners/sp1-runner/`.
    #[must_use]
    pub const fn guest_dir_name(self) -> &'static str {
        match self {
            Self::Unpatched => GUEST_UNPATCHED_DIR,
            Self::Precompiled => GUEST_PRECOMPILED_DIR,
        }
    }

    /// Returns the compiled guest binary filename.
    #[must_use]
    pub const fn binary_name(self) -> &'static str {
        match self {
            Self::Unpatched => GUEST_UNPATCHED_BIN,
            Self::Precompiled => GUEST_PRECOMPILED_BIN,
        }
    }
}

/// Computes the canonical compiled ELF path inside `runner_manifest_dir` for `variant`.
#[must_use]
pub fn default_elf_path(runner_manifest_dir: &Path, variant: GuestVariant) -> PathBuf {
    runner_manifest_dir
        .join(variant.guest_dir_name())
        .join(CARGO_TARGET_DIR_NAME)
        .join(ELF_TARGET_SUBDIR)
        .join(ELF_TARGET_TRIPLE)
        .join(ELF_PROFILE_SUBDIR)
        .join(variant.binary_name())
}

/// Resolves the guest ELF path, honoring `SP1_ELF_UNPATCHED` / `SP1_ELF_PRECOMPILED`
/// environment overrides before falling back to [`default_elf_path`].
#[must_use]
pub fn resolve_elf_path(variant: GuestVariant) -> PathBuf {
    if let Some(override_path) = env::var_os(variant.env_var_name()) {
        if !override_path.is_empty() {
            return PathBuf::from(override_path);
        }
    }
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    default_elf_path(manifest_dir, variant)
}

/// Loads the compiled SP1 guest ELF from `path` into an [`Elf`] handle.
///
/// # Errors
///
/// Returns an error if the ELF file is missing, unreadable, or empty.
pub fn load_elf_from_path(path: &Path, variant: GuestVariant) -> Result<Elf, String> {
    let bytes = fs::read(path).map_err(|err| {
        format!(
            "Failed to read SP1 {:?} guest ELF at '{}': {err}. \
             Build it with `cargo prove build --release` inside `runners/sp1-runner/{}` \
             or set `{}` to the compiled ELF path.",
            variant,
            path.display(),
            variant.guest_dir_name(),
            variant.env_var_name(),
        )
    })?;

    if bytes.is_empty() {
        return Err(format!(
            "SP1 {:?} guest ELF at '{}' is empty",
            variant,
            path.display()
        ));
    }

    Ok(Elf::from(bytes))
}

/// Selects and loads the appropriate SP1 guest ELF for `precompiles_enabled`.
///
/// # Errors
///
/// Returns an error if the resolved ELF file cannot be read or is empty.
pub fn load_guest_elf(precompiles_enabled: bool) -> Result<Elf, String> {
    let variant = GuestVariant::from_precompiles(precompiles_enabled);
    let path = resolve_elf_path(variant);
    load_elf_from_path(&path, variant)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn selects_expected_guest_variant_and_default_path() {
        let root = Path::new("/repo/runners/sp1-runner");

        let unpatched = GuestVariant::from_precompiles(false);
        assert_eq!(unpatched, GuestVariant::Unpatched);
        assert_eq!(
            default_elf_path(root, unpatched),
            PathBuf::from(
                "/repo/runners/sp1-runner/guest-unpatched/target/elf-compilation/riscv64im-succinct-zkvm-elf/release/sp1-guest-unpatched"
            )
        );

        let precompiled = GuestVariant::from_precompiles(true);
        assert_eq!(precompiled, GuestVariant::Precompiled);
        assert_eq!(
            default_elf_path(root, precompiled),
            PathBuf::from(
                "/repo/runners/sp1-runner/guest-precompiled/target/elf-compilation/riscv64im-succinct-zkvm-elf/release/sp1-guest-precompiled"
            )
        );
    }

    #[test]
    fn missing_elf_returns_actionable_error() {
        let missing = Path::new("/nonexistent/path/sp1-guest-unpatched");
        let err = load_elf_from_path(missing, GuestVariant::Unpatched)
            .expect_err("missing ELF path must return an error");
        assert!(err.contains(ENV_ELF_UNPATCHED));
        assert!(err.contains(GUEST_UNPATCHED_DIR));
    }
}
