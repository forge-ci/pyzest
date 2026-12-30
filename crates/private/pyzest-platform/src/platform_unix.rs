use std::os::unix::process::CommandExt;

pub const DEFAULT_PYTHON: &str = "python3";

/// Replace this process so the caller receives Python's signals and status.
pub fn launch(mut command: std::process::Command) -> std::io::Error {
    command.exec()
}

use std::{
    path::{Path, PathBuf},
    process::Child,
};
/// A stand-in on every other platform, so the call sites need no `cfg`.
///
/// Not an oversight and not a TODO: rustest's process-tree problem is a Windows one.
/// `Child::kill` is a `SIGKILL` to a process group leader nowhere, but the harness and the
/// conformance corpus that exposed both leaks run on Windows, and inventing a
/// `PR_SET_PDEATHSIG`/`setsid` design with no failing case to test it against would be
/// speculative plumbing.
pub struct JobObject;

impl JobObject {
    pub fn adopt(_child: &Child) -> Option<Self> {
        None
    }

    pub fn close(&mut self) {}
}

pub fn terminate_workers() {}
pub const VENV_PYTHON: &str = ".venv/bin/python";
pub const TEST_ROOT: &str = "/repo";
pub const EXIT_LABEL: &str = "exit status";
pub fn env_marker(c: char) -> bool {
    c == '$'
}
pub fn sort_dirs(paths: &mut [PathBuf]) {
    paths.sort();
}
pub fn worker_python(
    python: &str,
    _: &mut Vec<(String, String)>,
    _: impl FnOnce() -> Option<String>,
) -> String {
    python.into()
}
pub fn to_posix(path: &Path) -> String {
    path.to_string_lossy().into_owned()
}
pub fn normcase(s: &str) -> std::borrow::Cow<'_, str> {
    std::borrow::Cow::Borrowed(s)
}

#[macro_export]
macro_rules! win_test {
    ($item:item) => {
        #[ignore = "requires win"]
        $item
    };
}

#[macro_export]
macro_rules! unix_test {
    ($item:item) => {
        $item
    };
}
pub const TEST_ROOT_POSIX: &str = "/repo";
