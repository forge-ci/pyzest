#![feature(default_field_values, rustc_private)]

extern crate rustc_ast;
extern crate rustc_errors;
extern crate rustc_span;
extern crate rustc_structures;

mod baseline;
mod scan;

use std::path::{Path, PathBuf};

use rustc_errors::DiagDecorator;
use rustc_lint::{EarlyContext, EarlyLintPass, LintContext};
use rustc_span::{BytePos, FileName, RemapPathScopeComponents, Span};

dylint_linting::declare_pre_expansion_lint! {
    /// Rejects host selection and native OS APIs outside the one structured
    /// host selector and the private concrete platform trees it selects.
    ///
    /// Inspection parses every module's source before macro or `cfg`
    /// expansion and follows out-of-line modules whatever `cfg` guards them,
    /// so Windows- and macOS-only source is checked on a Linux host. The
    /// facade owner is not exempt: only the modules declared by the exactly
    /// shaped `cfg_select!` at the root of its library are native locations.
    pub PLATFORM_BOUNDARY,
    Deny,
    "keep host-platform selection inside pyzest-platform's private platform trees"
}

/// The package whose library root may hold the one host selector.
const FACADE_OWNER: &str = "pyzest-platform";

impl EarlyLintPass for PlatformBoundary {
    fn check_crate(&mut self, cx: &EarlyContext<'_>, krate: &rustc_ast::ast::Crate) {
        let Some(root) = real_path(cx, krate.spans.inner_span) else {
            return;
        };
        let root = absolute(&root);
        let package = std::env::var("CARGO_PKG_NAME").ok();
        let manifest_dir = std::env::var("CARGO_MANIFEST_DIR")
            .ok()
            .map(|dir| absolute(Path::new(&dir)));
        // An early pass has no `TyCtxt`, so `TyCtxt::crate_types` is not
        // available; the session's requested crate types are the only source.
        #[allow(rustc::bad_opt_access)]
        let owner_library = is_owner_library(
            package.as_deref(),
            manifest_dir.as_deref(),
            &root,
            cx.sess().opts.crate_types.iter().any(|ty| {
                matches!(
                    ty,
                    rustc_structures::CrateType::Rlib
                        | rustc_structures::CrateType::Dylib
                        | rustc_structures::CrateType::Cdylib
                        | rustc_structures::CrateType::StaticLib
                )
            }) || cx.sess().is_test_crate(),
        );
        // Guest source compiled natively by one of the owner's tests keeps its
        // guest classification, which only the owner library's selector gives it.
        let known_guest = match (package.as_deref(), &manifest_dir) {
            (Some(FACADE_OWNER), Some(dir)) if !owner_library => {
                scan::scan_crate_with(
                    &dir.join("src/lib.rs"),
                    true,
                    &Default::default(),
                    &scan::read_file,
                )
                .1
            }
            _ => Default::default(),
        };
        let (violations, _) =
            scan::scan_crate_with(&root, owner_library, &known_guest, &scan::read_file);
        // Existing debt recorded in the migration baseline is reported by the
        // repository gate, which also rejects stale entries; only hits beyond
        // it fail here. Outside this repository nothing is baselined.
        let baselined = baseline::parse(baseline::BASELINE).expect("valid baseline");
        let keyed = match baseline::repository_root_of(&root) {
            Some(repository) => baseline::keyed(&violations, &repository),
            None => violations.iter().map(|v| (v, Default::default())).collect(),
        };
        for (violation, key) in keyed {
            if baselined.contains(&key) {
                continue;
            }
            let span = violation_span(cx, &violation).unwrap_or(krate.spans.inner_span);
            let detail = format!("{} `{}`", violation.kind, violation.construct);
            cx.opt_span_lint(
                PLATFORM_BOUNDARY,
                Some(span),
                DiagDecorator(move |diag| {
                    diag.primary_message(format!(
                        "host-platform selection outside the pyzest-platform boundary: {detail}; use a platform-neutral facade operation"
                    ));
                }),
            );
        }
    }
}

/// Only the owner's `src/lib.rs` library root (built as a library or as its
/// unit-test harness) may declare the host selector. Classification is by
/// path relative to the manifest, so the checkout location does not matter.
fn is_owner_library(
    package: Option<&str>,
    manifest_dir: Option<&Path>,
    root: &Path,
    library: bool,
) -> bool {
    let (Some(package), Some(manifest_dir)) = (package, manifest_dir) else {
        return false;
    };
    // Compare as spelled, then with both sides canonical: canonicalizing
    // only the side that exists would split a symlinked prefix (macOS
    // `/var` is `/private/var`).
    let is_root = |root: &Path, dir: &Path| {
        root.strip_prefix(dir)
            .is_ok_and(|rel| rel == Path::new("src/lib.rs"))
    };
    let canonical = || Some((root.canonicalize().ok()?, manifest_dir.canonicalize().ok()?));
    package == FACADE_OWNER
        && library
        && (is_root(root, manifest_dir)
            || canonical().is_some_and(|(root, dir)| is_root(&root, &dir)))
}

fn absolute(path: &Path) -> PathBuf {
    std::path::absolute(path).unwrap_or_else(|_| path.to_path_buf())
}

fn real_path(cx: &EarlyContext<'_>, span: Span) -> Option<PathBuf> {
    match cx.sess().source_map().span_to_filename(span) {
        FileName::Real(real) => real.local_path().map(Path::to_path_buf).or_else(|| {
            Some(
                real.path(RemapPathScopeComponents::DIAGNOSTICS)
                    .to_path_buf(),
            )
        }),
        _ => None,
    }
}

/// Map a scanner hit to a span, loading cfg-elided files into the source map
/// so the diagnostic points at the offending construct.
fn violation_span(cx: &EarlyContext<'_>, violation: &scan::Violation) -> Option<Span> {
    let source_map = cx.sess().source_map();
    // Reuse the compiler's copy of a file it already loaded, whatever path
    // spelling it was loaded under; a second copy under the absolute path
    // would make the diagnostic name a different file than the compiler does.
    let wanted = violation
        .file
        .canonicalize()
        .unwrap_or_else(|_| violation.file.clone());
    let loaded = source_map
        .files()
        .iter()
        .find(|file| match &file.name {
            FileName::Real(real) => real
                .local_path()
                .and_then(|path| path.canonicalize().ok())
                .is_some_and(|path| path == wanted),
            _ => false,
        })
        .cloned();
    let file = match loaded {
        Some(file) => file,
        // A cfg-elided file: spell it relative to the working directory, as
        // the compiler spells the files it was handed.
        None => {
            let relative = std::env::current_dir()
                .ok()
                .and_then(|cwd| cwd.canonicalize().ok())
                .and_then(|cwd| wanted.strip_prefix(cwd).ok().map(Path::to_path_buf));
            source_map
                .load_file(relative.as_deref().unwrap_or(&violation.file))
                .ok()?
        }
    };
    let len = (file.end_position() - file.start_pos).0 as usize;
    let start = violation.start.min(len);
    let end = violation.end.clamp(start, len);
    Some(Span::with_root_ctxt(
        file.start_pos + BytePos(start as u32),
        file.start_pos + BytePos(end as u32),
    ))
}

#[test]
fn migration_inventory() {
    let root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join("../..")
        .canonicalize()
        .unwrap();
    let mut actual = Vec::new();
    for file in ["src/lib.rs", "launcher/src/main.rs"] {
        let violations = scan::scan_crate(&root.join(file), false, &scan::read_file);
        for (_, key) in baseline::keyed(&violations, &root) {
            actual.push(key);
        }
    }
    baseline::check(&actual, baseline::BASELINE).unwrap();
}
